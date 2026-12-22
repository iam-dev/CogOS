"""Durable, single-flight session ledger. Only the controller process opens this DB.

Call recover only after the previous dispatcher has stopped. A reserved request
is never dispatched twice. Persist an available backend receipt with stage_receipt
if the caller cannot checkpoint its result immediately.
"""

from contextlib import contextmanager
import hashlib
import json
import math
import re
import sqlite3
import time

from .allocation import seal


class ControllerError(ValueError):
    """The controller refused an operation."""


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def _identifier(value):
    if not isinstance(value, str) or not value:
        raise ControllerError('nonempty identifier required')


def _budgets(value):
    if not isinstance(value, dict) or set(value) != {'calls', 'tokens', 'probes', 'seconds'}:
        raise ControllerError('calls, tokens, probes and seconds limits are required')
    seconds = value['seconds']
    if (type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0
            or not _integer(value['calls'], 1) or not _integer(value['tokens'], 1)
            or not _integer(value['probes'])):
        raise ControllerError('invalid session budget')


def _limits(value):
    if not isinstance(value, dict) or set(value) - {'tokens', 'probe', 'final'}:
        raise ControllerError('invalid reservation limits')
    if not _integer(value.get('tokens'), 1):
        raise ControllerError('positive maximum token usage required')
    result = dict({'probe': False, 'final': False}, **value)
    if any(type(result[key]) is not bool for key in ('probe', 'final')):
        raise ControllerError('reservation flags must be booleans')
    return result


@contextmanager
def _transaction(db):
    owns_connection = not isinstance(db, sqlite3.Connection)
    connection = sqlite3.connect(db, timeout=30) if owns_connection else db
    try:
        if connection.in_transaction:
            raise ControllerError('controller requires its own transaction')
        connection.execute('BEGIN IMMEDIATE')
        try:
            connection.execute('''CREATE TABLE IF NOT EXISTS runs (
                run TEXT PRIMARY KEY, manifest TEXT NOT NULL, data TEXT NOT NULL,
                digest TEXT NOT NULL, quarantine TEXT)''')
            connection.execute('''CREATE TABLE IF NOT EXISTS requests (
                run TEXT NOT NULL, request TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (run, request))''')
            yield connection
        except ControllerError:
            # Refusals may have persisted a watchdog or quarantine event. Every
            # command validates its arguments before modifying normal balances.
            connection.commit()
            raise
        except BaseException:
            connection.rollback()
            raise
        else:
            connection.commit()
    finally:
        if owns_connection:
            connection.close()


class _Ledger:
    def __init__(self, conn, run, state, turns):
        self.conn = conn
        self.run = run
        self.state = state
        self.turns = turns

    def save(self, request=None):
        if request is not None:
            turn = self.turns[request]
            data = _json(turn)
            self.conn.execute('INSERT OR REPLACE INTO requests VALUES (?, ?, ?)',
                              (self.run, request, data))
            self.state['turn_digests'][request] = _digest(data)
        data = _json(self.state)
        self.conn.execute('UPDATE runs SET data=?, digest=? WHERE run=?',
                          (data, _digest(data), self.run))

    def view(self):
        return {key: value for key, value in self.state.items() if key != 'turn_digests'} | {
            'turns': self.turns}

    def require_integrity(self):
        if self.state['status'] == 'quarantined':
            raise ControllerError(self.state['reason'])

    def require_active(self):
        self.require_integrity()
        if self.state['status'] != 'active':
            raise ControllerError(f"session is {self.state['status']}")

    def pending(self):
        return next((key for key, turn in self.turns.items() if turn['state'] == 'reserved'), None)

    def finish(self, status, reason, now):
        self.state.update(status=status, reason=reason, ended=now)

    def miss(self, request, now, reason):
        turn = self.turns[request]
        turn.update(state='missing', ended=now, reason=reason,
                    remaining=self.state['remaining'].copy())
        if turn['limits']['final']:
            self.finish('completed', 'final answer missing', now)
        self.save(request)

    def apply(self, receipt, now):
        turn = self.turns[receipt['request']]
        limits = turn['limits']
        status = receipt.get('status', 'completed')
        remaining = self.state['remaining']
        remaining['tokens'] += limits['tokens'] - receipt['tokens']
        if limits['probe'] and not receipt.get('probe_used', status == 'completed'):
            remaining['probes'] += 1
        turn.update(state=status, receipt=receipt, ended=now, remaining=remaining.copy())
        turn.pop('staged', None)
        if limits['final'] or receipt.get('final', False):
            self.finish('completed', 'final response', now)
        self.save(receipt['request'])


def _quarantine(conn, run, reason):
    conn.execute('UPDATE runs SET quarantine=? WHERE run=?', (reason, run))
    return _Ledger(conn, run, dict(status='quarantined', run=run, reason=reason), {})


def _load(conn, run, now, *, recovering=False):
    _identifier(run)
    row = conn.execute('SELECT manifest,data,digest,quarantine FROM runs WHERE run=?', (run,)).fetchone()
    if row is None:
        raise ControllerError('unknown session')
    manifest, data, digest, quarantine = row
    if quarantine is not None:
        return _Ledger(conn, run, dict(status='quarantined', run=run, reason=quarantine), {})
    if _digest(data) != digest:
        return _quarantine(conn, run, 'session checkpoint digest mismatch')
    state = json.loads(data)
    if state['run'] != run or _digest(manifest) != state['manifest_bytes_digest']:
        return _quarantine(conn, run, 'allocation manifest mismatch')
    records = dict(conn.execute('SELECT request,data FROM requests WHERE run=?', (run,)))
    if state['turn_digests'] != {key: _digest(value) for key, value in records.items()}:
        return _quarantine(conn, run, 'request checkpoint digest mismatch')
    ledger = _Ledger(conn, run, state, {key: json.loads(value) for key, value in records.items()})
    pending = ledger.pending()
    if pending is not None and 'staged' in ledger.turns[pending]:
        stage = ledger.turns[pending]['staged']
        ledger.apply(stage['receipt'], stage['received'])
        pending = None
    if state['status'] == 'active' and now >= state['deadline']:
        interruption = state.get('interruption_pending')
        if recovering and not interruption:
            # No live dispatcher recorded a watchdog event. Elapsed downtime is
            # not evidence that the model itself timed out.
            interruption = 'uncheckpointed interruption during session'
        reason = (f'original deadline elapsed during interruption: {interruption}' if interruption
                  else 'watchdog expired')
        if pending is not None:
            ledger.miss(pending, now, reason)
        ledger.finish('failed' if interruption else 'expired', reason, now)
        ledger.save()
    return ledger


def start_run(db, run, manifest, manifest_digest, budgets, snapshot_digest=None):
    """Open an allocation-bound run. Reopening never renews its deadline."""
    _identifier(run)
    _budgets(budgets)
    if snapshot_digest is not None and (not isinstance(snapshot_digest, str)
                                        or not re.fullmatch('[a-f0-9]{64}', snapshot_digest)):
        raise ControllerError('invalid snapshot digest')
    data = _json(manifest)
    with _transaction(db) as conn:
        now = time.time()
        exists = conn.execute('SELECT 1 FROM runs WHERE run=?', (run,)).fetchone()
        if seal(manifest) != manifest_digest:
            if exists:
                _quarantine(conn, run, 'supplied allocation manifest digest mismatch')
            raise ControllerError('supplied allocation manifest digest mismatch')
        if exists:
            ledger = _load(conn, run, now, recovering=True)
            ledger.require_integrity()
            state = ledger.state
            if (state['manifest_digest'] != manifest_digest or state['snapshot_digest'] != snapshot_digest
                    or state['budgets'] != budgets):
                _quarantine(conn, run, 'run identity, allocation or limits changed')
                raise ControllerError('run identity, allocation or limits changed')
            return ledger.view()
        state = dict(run=run, status='active', started=now, deadline=now+budgets['seconds'],
                     budgets=budgets, manifest_digest=manifest_digest, snapshot_digest=snapshot_digest,
                     manifest_bytes_digest=_digest(data), turn_digests={},
                     remaining={key: budgets[key] for key in ('probes', 'calls', 'tokens')})
        payload = _json(state)
        conn.execute('INSERT INTO runs (run,manifest,data,digest) VALUES (?,?,?,?)',
                     (run, data, payload, _digest(payload)))
        return _Ledger(conn, run, state, {}).view()


def reserve(db, run: str, request: str, limits: dict) -> dict:
    """Reserve one inference call and its worst-case usage before dispatch."""
    _identifier(request)
    limits = _limits(limits)
    with _transaction(db) as conn:
        now = time.time()
        ledger = _load(conn, run, now)
        ledger.require_integrity()
        remaining = ledger.state['remaining']
        turn = ledger.turns.get(request)
        dispatch = turn is None
        if dispatch:
            ledger.require_active()
            if ledger.pending() is not None:
                raise ControllerError('another request is outstanding')
            costs = {'calls': 1, 'tokens': limits['tokens'], 'probes': int(limits['probe'])}
            if any(cost > remaining[key] for key, cost in costs.items()):
                raise ControllerError('insufficient session budget')
            for key, cost in costs.items():
                remaining[key] -= cost
            turn = dict(run=run, request=request, state='reserved', receipt=None,
                        started=now, limits=limits, remaining=remaining.copy())
            ledger.turns[request] = turn
            ledger.save(request)
        elif turn['limits'] != limits:
            raise ControllerError('replayed request has different limits')
        return {**turn, 'dispatch': dispatch, 'deadline': ledger.state['deadline'],
                'remaining': remaining.copy()}


def _receive(db, receipt, *, stage):
    if not isinstance(receipt, dict) or 'response' not in receipt:
        raise ControllerError('a response receipt is required')
    run, request = receipt.get('run'), receipt.get('request')
    _identifier(request)
    encoded = _json(receipt)
    with _transaction(db) as conn:
        now = time.time()
        ledger = _load(conn, run, now)
        ledger.require_integrity()
        turn = ledger.turns.get(request)
        if turn is None:
            raise ControllerError('request was never reserved')
        if turn['state'] != 'reserved':
            if turn['receipt'] is not None and _json(turn['receipt']) == encoded:
                return
            raise ControllerError('cannot replace an immutable or missing response')
        ledger.require_active()
        limits = turn['limits']
        status = receipt.get('status', 'completed')
        used = receipt.get('probe_used', limits['probe'] and status == 'completed')
        if (status not in ('completed', 'rejected') or type(used) is not bool
                or type(receipt.get('final', False)) is not bool
                or used and (not limits['probe'] or status == 'rejected')
                or not _integer(receipt.get('tokens')) or receipt['tokens'] > limits['tokens']):
            raise ControllerError('receipt exceeds authorization or contains invalid accounting')
        if stage:
            turn['staged'] = {'received': now, 'receipt': receipt}
            ledger.save(request)
        else:
            ledger.apply(receipt, now)


def commit_turn(db, receipt: dict) -> None:
    """Checkpoint the response, observation, request time and balances together."""
    _receive(db, receipt, stage=False)


def stage_receipt(db, receipt: dict) -> None:
    """Persist a backend receipt for reconciliation after an interruption."""
    _receive(db, receipt, stage=True)


def inspect_run(db, run: str) -> dict:
    """Verify checkpoint integrity, reconcile durable receipts and check the watchdog."""
    with _transaction(db) as conn:
        return _load(conn, run, time.time()).view()


def recover(db, run: str) -> dict:
    """After an interruption, finalize any lost reservation without redispatch."""
    with _transaction(db) as conn:
        now = time.time()
        ledger = _load(conn, run, now, recovering=True)
        pending = ledger.pending()
        if pending is not None:
            ledger.miss(pending, now, 'infrastructure interruption without a durable receipt')
        if ledger.state['status'] == 'active' and ledger.state.pop('interruption_pending', None):
            ledger.save()
        return ledger.view()


def interrupt_run(db, run, reason, *, terminal=False, scoring=False):
    """Journal an observed infrastructure fault without granting another attempt or deadline.

    A lost final dispatch is unscorable and cannot be reissued. A pre-dispatch fault or a
    lost tool turn can resume under its original limits, after the backend is available.
    """
    with _transaction(db) as conn:
        now = time.time()
        ledger = _load(conn, run, now)
        ledger.require_integrity()
        state = ledger.state
        pending = ledger.pending()
        final_lost = pending is not None and ledger.turns[pending]['limits']['final']
        state.setdefault('infrastructure_events', []).append({
            'time': now, 'reason': reason, 'request': pending,
            'remaining': state['remaining'].copy(),
        })
        if pending is not None:
            ledger.miss(pending, now, reason)
        if terminal or final_lost or (state['status'] == 'expired' and not scoring):
            ledger.finish('failed', reason, now)
        elif state['status'] == 'active':
            state['interruption_pending'] = reason
        ledger.save()
        return ledger.view()


def stop_run(db, run, status, reason):
    if status not in ('expired', 'cancelled', 'failed') or not isinstance(reason, str) or not reason:
        raise ControllerError('terminal status and reason required')
    with _transaction(db) as conn:
        now = time.time()
        ledger = _load(conn, run, now)
        if ledger.state['status'] == 'active':
            pending = ledger.pending()
            if pending is not None:
                ledger.miss(pending, now, reason)
            ledger.finish(status, reason, now)
            ledger.save()
        return ledger.view()


def cancel_run(db, run):
    return stop_run(db, run, 'cancelled', 'user cancellation')
