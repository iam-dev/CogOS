import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cogos import controller as c


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()


class ControllerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'run.sqlite'
        self.manifest = {'phase': 'development', 'pair_id': 'a'}
        self.budgets = dict(calls=4, probes=1, tokens=100, seconds=1000)
        self.start()

    def start(self, manifest=None, budgets=None):
        return c.start_run(self.db, 'session', manifest or self.manifest, digest(self.manifest),
                           budgets or self.budgets, 'a' * 64)

    def reserve(self, key='probe', probe=True, final=False):
        return c.reserve(self.db, 'session', key, dict(tokens=35, probe=probe, final=final))

    def receipt(self, key='probe', **overrides):
        return dict({'run': 'session', 'request': key, 'response': {'probe': [1, 0]},
                     'observation': [1, 0, 3], 'tokens': 12}, **overrides)

    def test_recovery(self):
        self.assertTrue(self.reserve()['dispatch'])
        receipt = self.receipt()
        c.commit_turn(self.db, receipt)
        before = c.recover(self.db, 'session')
        self.assertEqual(before['remaining'], dict(calls=3, tokens=88, probes=0))
        self.assertFalse(self.reserve()['dispatch'])
        self.assertEqual(self.reserve()['receipt'], receipt)
        c.commit_turn(self.db, receipt)
        with self.assertRaises(c.ControllerError):
            c.commit_turn(self.db, self.receipt(tokens=0))
        self.assertEqual(c.recover(self.db, 'session'), before)
        with self.assertRaises(c.ControllerError):
            self.reserve('another-probe')
        self.reserve('prediction', probe=False, final=True)
        c.commit_turn(self.db, self.receipt('prediction', response=[3, 1], observation=None))
        self.assertEqual(c.recover(self.db, 'session')['status'], 'completed')
        with self.assertRaises(c.ControllerError):
            self.reserve('new', probe=False)

    def test_interruption_charges_once_and_preserves_deadline(self):
        self.reserve()
        live = c.inspect_run(self.db, 'session')
        self.assertEqual(live['turns']['probe']['state'], 'reserved')
        self.assertFalse(self.reserve()['dispatch'])
        with self.assertRaises(c.ControllerError):
            self.reserve('next', probe=False)
        after = c.recover(self.db, 'session')
        self.assertEqual(after['deadline'], live['deadline'])
        self.assertEqual(after['turns']['probe']['state'], 'missing')
        self.assertEqual(after['remaining'], dict(calls=3, probes=0, tokens=65))
        self.assertEqual(after, c.recover(self.db, 'session'))
        self.assertFalse(self.reserve()['dispatch'])
        self.reserve('prediction', probe=False, final=True)
        self.assertEqual(c.recover(self.db, 'session')['status'], 'completed')

    def test_cancel_and_expiry(self):
        self.reserve()
        cancelled = c.cancel_run(self.db, 'session')
        self.assertEqual(cancelled['status'], 'cancelled')
        self.assertEqual(cancelled['turns']['probe']['state'], 'missing')
        with self.assertRaises(c.ControllerError):
            self.reserve('new', probe=False)

    def test_expiry_blocks_late_response_and_replay_stays_missing(self):
        deadline = self.reserve()['deadline']
        with patch('cogos.controller.time.time', return_value=deadline):
            with self.assertRaises(c.ControllerError):
                c.commit_turn(self.db, self.receipt())
        state = c.inspect_run(self.db, 'session')
        self.assertEqual(state['status'], 'expired')
        self.assertEqual(state['turns']['probe']['state'], 'missing')
        with self.assertRaises(c.ControllerError):
            self.reserve('next', probe=False)

    def test_manifest_and_receipt_integrity(self):
        self.reserve()
        c.commit_turn(self.db, self.receipt())
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE requests SET data = replace(data, '1,0,3', '1,0,4')")
        self.assertEqual(c.recover(self.db, 'session')['status'], 'quarantined')
        with self.assertRaises(c.ControllerError):
            self.reserve('next', probe=False)

    def test_changed_manifest_quarantines_even_after_reopening(self):
        corrupt = dict(self.manifest, phase='formal')
        with self.assertRaises(c.ControllerError):
            self.start(corrupt)
        self.assertEqual(c.recover(self.db, 'session')['status'], 'quarantined')

    def test_concurrent_dispatch_once(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            reservations = list(pool.map(lambda _: self.reserve(), range(2)))
        self.assertEqual(sum(r['dispatch'] for r in reservations), 1)

    def test_rejected_action_debits_inference_and_refunds_probe(self):
        self.reserve()
        c.commit_turn(self.db, self.receipt(status='rejected', observation=None, reason='unknown tool'))
        state = c.inspect_run(self.db, 'session')
        self.assertEqual(state['turns']['probe']['state'], 'rejected')
        self.assertEqual(state['remaining'], dict(calls=3, probes=1, tokens=88))

    def test_limits_fail_closed(self):
        for bad in (True, 1.5, 0, -1, 101):
            with self.subTest(bad=bad), self.assertRaises(c.ControllerError):
                c.reserve(self.db, 'session', 'bad', {'tokens': bad})
        self.assertEqual(c.inspect_run(self.db, 'session')['remaining']['calls'], 4)
        for key in self.budgets:
            budgets = copy.copy(self.budgets)
            del budgets[key]
            with self.assertRaises(c.ControllerError):
                c.start_run(self.db, 'invalid', self.manifest, digest(self.manifest), budgets)

    def test_durable_receipt_reconciled_without_dispatch_after_crash(self):
        deadline = self.reserve('prediction', probe=False, final=True)['deadline']
        receipt = self.receipt('prediction', response=[3, 5], observation=None)
        c.stage_receipt(self.db, receipt)
        with patch('cogos.controller.time.time', return_value=deadline + 1):
            state = c.recover(self.db, 'session')
            self.assertEqual(state['status'], 'completed')
            self.assertEqual(state['turns']['prediction']['receipt'], receipt)
            self.assertEqual(state['remaining'], dict(calls=3, tokens=88, probes=1))
            self.assertFalse(self.reserve('prediction', probe=False, final=True)['dispatch'])

    def test_exact_reservations_cannot_charge_other_allocations(self):
        self.reserve(probe=False)
        with self.assertRaises(c.ControllerError):
            c.commit_turn(self.db, self.receipt(probe_used=True))
        for value in (True, -1, 36):
            with self.assertRaises(c.ControllerError):
                c.commit_turn(self.db, self.receipt(tokens=value))
        self.assertEqual(c.inspect_run(self.db, 'session')['remaining'],
                         dict(calls=3, tokens=65, probes=1))

    def test_original_bindings_and_deadline_survive_reopen(self):
        first = self.start()
        self.assertEqual(self.start()['deadline'], first['deadline'])
        with self.assertRaises(c.ControllerError):
            c.start_run(self.db, 'session', self.manifest, digest(self.manifest),
                        self.budgets, 'b' * 64)
        self.assertEqual(c.inspect_run(self.db, 'session')['status'], 'quarantined')

    def test_detects_removed_request_and_corrupt_stored_manifest(self):
        self.reserve()
        with sqlite3.connect(self.db) as db:
            db.execute('DELETE FROM requests WHERE run=?', ('session',))
        self.assertEqual(c.recover(self.db, 'session')['status'], 'quarantined')
        c.start_run(self.db, 'other', self.manifest, digest(self.manifest), self.budgets)
        with sqlite3.connect(self.db) as db:
            db.execute('UPDATE runs SET manifest=? WHERE run=?', ('{}', 'other'))
        self.assertEqual(c.recover(self.db, 'other')['status'], 'quarantined')
