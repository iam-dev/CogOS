"""Paired pilot analyses. All accuracies and differences are proportions."""
from collections import Counter, defaultdict
from itertools import combinations
import json
import math

import numpy as np


BOOTSTRAPS = 10_000
SEED = 68531
CONTRASTS = (('T2', 'T1'), ('T3', 'T1'), ('T2', 'T0'), ('T0', 'T1'),
             ('T3', 'T2'), ('R2', 'R1'), ('R3', 'R1'))
SCORED = {'T0', 'T1', 'T2', 'T3', 'R1', 'R2', 'R3', 'T1_padded', 'T1_unpadded'}


def criteria(gain, interval):
    positive = interval[0] > 0
    magnitude = gain >= .1 - 1e-12
    return dict(positive=positive, magnitude=magnitude, joint=positive and magnitude)


def _timeout(row):
    return bool(row.get('timeout') or row.get('timed_out') or
                row.get('status') in ('timeout', 'timed_out', 'watchdog', 'expired'))


def _mode(row):
    return row.get('mode', row.get('backend', 'unspecified'))


def _stratum(rows):
    for name in ('phase', 'family'):
        if len({r.get(name) for r in rows}) > 1:
            raise ValueError(f'analyze one {name} at a time')
    if len({_mode(r) for r in rows}) > 1:
        raise ValueError('fixture and model outcomes require separate analyses')


def _number(value, minimum=0, maximum=math.inf):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('expected a numerical measurement')
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f'measurement outside [{minimum}, {maximum}]')
    return value


def _index(rows):
    _stratum(rows)
    arms = defaultdict(dict)
    for r in rows:
        arm = r['arm']
        key = (r['pair_id'], r['seed'])
        if key in arms[arm]:
            raise ValueError(f'duplicate session {arm} {key}')
        arms[arm][key] = r
        if r.get('accuracy') is not None:
            _number(r['accuracy'], maximum=1)
    return arms


def _lost_inference_turn(row):
    # A pending call can be charged when the watchdog itself expires. Earlier
    # infrastructure losses still invalidate a later watchdog outcome.
    if not row.get("missing_turns", 0):
        return False
    if row.get("status") in {"expired", "timeout", "timed_out", "watchdog"}:
        return bool(row.get("infrastructure_missing_turns",
                            row["missing_turns"] > 1 or row.get("infrastructure_interruptions", 0)))
    return True


def _session_complete(row):
    # The watchdog is a protocol outcome. Infrastructure errors are not scored.
    status = row.get("status")
    return status in {"completed", "expired", "timeout", "timed_out", "watchdog"} and not _lost_inference_turn(row)


def _audit(rows, manifest=None):
    """Compare every receipt with the complete preallocated session roster."""
    arms = _index(rows)
    observed = {(pair, seed, arm): row for arm, group in arms.items()
                for (pair, seed), row in group.items()}
    if manifest is None:
        if any(r.get("manifest_digest") for r in rows):
            raise ValueError("the sealed allocation is required for these receipts")
        expected = set(observed)
    else:
        if any("manifest_digest" in r for r in rows):
            from .allocation import seal
            digest = seal(manifest)
            if any(r.get("manifest_digest") != digest for r in rows):
                raise ValueError("receipt and allocation digest differ")
        if any(r['phase'] != manifest['phase'] or r['family'] != manifest['family'] for r in rows):
            raise ValueError('row and allocation phase/family mismatch')
        allocated = {(p['pair_id'], seed) for p in manifest['pairs'] for seed in p['sampling_seeds']}
        if any(len(set(p['sampling_seeds'])) != len(p['sampling_seeds']) or
               len(p['sampling_seeds']) < 3 for p in manifest['pairs']):
            raise ValueError('invalid sampling seeds in allocation')
        if not allocated or len({p['pair_id'] for p in manifest['pairs']}) != len(manifest['pairs']):
            raise ValueError('empty or repeated pair allocation')
        scheduled = {(s['pair_id'], s['seed']) for s in manifest['sessions']}
        if scheduled != allocated or len(scheduled) != len(manifest['sessions']):
            raise ValueError('session roster disagrees with allocated seeds')
        expected = set()
        for session in manifest['sessions']:
            order = session['execution_order']
            if not order or len(order) != len(set(order)):
                raise ValueError('invalid arm roster')
            expected.update((session['pair_id'], session['seed'], arm) for arm in order)
        if observed.keys() - expected:
            raise ValueError('unallocated session in receipts')
    problems = []
    for key in sorted(expected, key=str):
        row = observed.get(key)
        if row is None:
            reason = 'missing receipt'
        elif _lost_inference_turn(row):
            reason = "consumed inference turn has no receipt"
        elif not _session_complete(row):
            reason = row.get('status') or 'status missing'
        elif key[2] in SCORED | {'source'} and row.get('accuracy') is None:
            reason = 'score missing'
        else:
            continue
        problems.append(dict(pair_id=key[0], seed=key[1], arm=key[2], reason=reason))
    return arms, problems


def allocation_issues(rows, manifest):
    """Report each incomplete or failed allocated session before a phase may advance."""
    _, problems = _audit(rows, manifest)
    return problems


def _matched(arms, a, b):
    """Require matching seeds and retain all scheduled watchdog outcomes."""
    by_pair = defaultdict(list)
    incomplete = set()
    for pair, seed in sorted(arms[a].keys() | arms[b].keys(), key=str):
        key = (pair, seed)
        left, right = arms[a].get(key), arms[b].get(key)
        if any(r is None or r.get('accuracy') is None or not _session_complete(r)
               for r in (left, right)):
            incomplete.add(pair)
        else:
            by_pair[pair].append((left, right))
    incomplete.update(pair for pair, values in by_pair.items() if len(values) < 3)
    return by_pair, sorted(incomplete, key=str)


def _problem_pairs(problems, other=()):
    return sorted(set(other) | {issue['pair_id'] for issue in problems}, key=str)


def _estimate(values, level=.95):
    x = np.asarray(values, dtype=float)
    if not len(x):
        raise ValueError('at least one matched pair is required')
    rng = np.random.default_rng(SEED)
    distribution = np.empty(BOOTSTRAPS)
    batch = max(1, min(500, 300_000 // len(x)))
    for start in range(0, BOOTSTRAPS, batch):
        size = min(batch, BOOTSTRAPS - start)
        distribution[start:start + size] = rng.choice(x, (size, len(x))).mean(axis=1)
    alpha = (1 - level) / 2
    interval = np.quantile(distribution, [alpha, 1-alpha]).tolist()
    return dict(estimate=float(x.mean()), interval=interval, confidence=level,
                pairs=len(x), bootstrap_draws=BOOTSTRAPS)


def _pair_scores(pairs):
    return [[float(np.mean([l['accuracy'] for l, _ in matched])),
             float(np.mean([r['accuracy'] for _, r in matched]))]
            for matched in pairs.values()]


def _mean(values):
    return float(np.mean(values)) if values else None


def _paired_metric(pairs, field, alternate=None):
    results = []
    for matched in pairs.values():
        values = [r.get(field, r.get(alternate)) for r, _ in matched]
        if any(v is None for v in values):
            return None
        results.append(_mean([_number(v) for v in values]))
    return _mean(results)


def _check_phase(rows, phase, manifest=None):
    if not rows and manifest and manifest.get('phase') == phase:
        return
    if not rows or any(r.get('phase') != phase for r in rows):
        raise ValueError(f'requires {phase} phase data')


def difficulty_gate(rows, *, manifest=None):
    _check_phase(rows, 'difficulty', manifest)
    if manifest is not None and len(manifest['pairs']) != 30:
        raise ValueError('a difficulty allocation requires exactly 30 pairs')
    if any(r['arm'] not in {'T1', 'T3'} for r in rows):
        raise ValueError('difficulty uses only T1 and T3')
    arms, problems = _audit(rows, manifest)
    pair, missing = _matched(arms, 'T3', 'T1')
    missing = _problem_pairs(problems, missing)
    result = dict(eligible=False, pairs=len(pair), incomplete=missing)
    if missing or len(pair) != 30:
        return result
    scores = _pair_scores(pair)
    placebo = _mean([b for a, b in scores])
    gap = _estimate([a-b for a, b in scores])
    result.update(t1_accuracy=placebo, gap=gap,
                  machines=[dict(pair_id=p, t3=a, t1=b) for p, (a, b) in zip(pair, scores)],
                  eligible=.25-1e-12 <= placebo <= .80+1e-12 and
                  gap['estimate'] >= .10-1e-12)
    return result


def padding_gate(rows, *, manifest=None):
    _check_phase(rows, 'padding', manifest)
    arms, problems = _audit(rows, manifest)
    padded = 'T1_padded' if 'T1_padded' in arms else 'T1'
    unpadded = 'T1_unpadded' if 'T1_unpadded' in arms else 'T1-unpadded'
    pair, missing = _matched(arms, padded, unpadded)
    missing = _problem_pairs(problems, missing)
    result = dict(equivalent=False, incomplete=missing)
    if pair and not missing:
        eq = _estimate([a-b for a,b in _pair_scores(pair)], .90)
        lo, hi = eq['interval']
        result.update(gap=eq, equivalent=lo > -.05+1e-12 and hi < .05-1e-12)
    return result


def timing_gate(rows, verification=False, *, manifest=None):
    """Assess one full timing batch, preserving censored observations in arm counts."""
    _check_phase(rows, 'timing', manifest)
    _, problems = _audit(rows, manifest)
    if len({(r.get('timing_batch'), r.get('timing_stage')) for r in rows}) > 1:
        raise ValueError('timing batches must be assessed separately')
    groups = defaultdict(list)
    for r in rows:
        groups[r['arm']].append(r)
    by_arm = {}
    seconds = []
    incomplete = bool(problems)
    for arm, group in groups.items():
        interrupted = sum(_timeout(r) for r in group)
        by_arm[arm] = dict(sessions=len(group), interruptions=interrupted,
                           interrupted_fraction=interrupted/len(group),
                           watchdog_seconds=sorted({r['watchdog_seconds'] for r in group
                                                    if r.get('watchdog_seconds') is not None}))
        for r in group:
            duration = r.get('wall_seconds', r.get('elapsed_seconds', r.get('latency')))
            if not _timeout(r) and duration is not None:
                seconds.append(_number(duration))
            else:
                incomplete |= not _timeout(r)
            incomplete |= r.get('status') in ('cancelled', 'canceled', 'quarantined',
                                               'missing', 'error', 'failed')
    resolved = not incomplete and all(s['interrupted_fraction'] <= (.01 if verification else 0)
                                      for s in by_arm.values())
    proposed = None
    if resolved and not verification:
        proposed = max(60, 60 * math.ceil(1.5 * float(np.quantile(seconds, .95)) / 60))
    return dict(resolved=resolved, proposed_seconds=proposed, by_arm=by_arm,
                verification=verification, incomplete=_problem_pairs(problems))


def forecast(counts, minutes, *, used_hours, overhead_hours, ceiling_hours):
    """Counts are future scheduled sessions. Timings are measured per session type."""
    for n in counts.values():
        if type(n) is not int or n < 0:
            raise ValueError('session counts must be nonnegative integers')
    session_hours = sum(n * _number(minutes[name]) for name, n in counts.items() if n) / 60
    total = _number(used_hours) + _number(overhead_hours) + session_hours
    return dict(session_hours=session_hours, total_hours=total, used_hours=used_hours,
                remaining_hours=ceiling_hours-used_hours, overhead_hours=overhead_hours,
                ceiling_hours=ceiling_hours, feasible=total <= _number(ceiling_hours))


def _arm_details(group):
    by_pair = defaultdict(list)
    for r in group:
        by_pair[r['pair_id']].append(r)
    def measured(*fields):
        pair_means = []
        for values in by_pair.values():
            measured_values = [next((r[f] for f in fields if r.get(f) is not None), None)
                               for r in values]
            if any(v is None for v in measured_values):
                return None
            pair_means.append(_mean(measured_values))
        return _mean(pair_means)
    counts = {key: sum(r[key] for r in group) if all(r.get(key) is not None for r in group) else None
              for key in ('test_count', 'missing_count', 'invalid_count', 'timeout_count',
                          'invalid_rule', 'exact_discovery', 'unauthorized_executed')}
    for key, field in (('invalid_rule', 'malformed'), ('exact_discovery', 'exact')):
        if counts[key] is None and all(field in r.get('rule_result', {}) for r in group):
            counts[key] = sum(r['rule_result'][field] for r in group)
    if all(isinstance(r.get('predictions'), list) and r.get('test_count')
           and r.get('accuracy') is not None and _session_complete(r) for r in group):
        valid = sum(type(x) is int and 0 <= x <= 6 for r in group
                    for x in r['predictions'][:r['test_count']])
        correct = sum(round(r['accuracy'] * r['test_count']) for r in group)
        submitted = sum(min(len(r['predictions']), r['test_count']) for r in group)
        counts.update(submitted_count=submitted, valid_submitted_count=valid, correct_count=correct,
                      accuracy_among_submissions=correct/submitted if submitted else None,
                      accuracy_among_valid_submissions=correct/valid if valid else None)
    for key in ('missing', 'invalid', 'timeout'):
        n = counts[key+'_count']
        counts[key+'_rate'] = n/counts['test_count'] if n is not None and counts['test_count'] else None
    return dict(sessions=len(group), pairs=len(by_pair), timeouts=sum(map(_timeout,group)),
                timeout_fraction=sum(map(_timeout,group))/len(group),
                accuracy=measured('accuracy'), mean_wall_seconds=measured('wall_seconds','elapsed_seconds','latency'),
                mean_prediction_latency=measured('latency','elapsed_seconds'),
                mean_full_input_tokens=measured('input_tokens'), mean_restored_tokens=measured('restored_tokens','restore_tokens'),
                peak_rss_bytes=max((r['peak_rss_bytes'] for r in group if r.get('peak_rss_bytes') is not None),default=None),
                watchdog_seconds=sorted({r['watchdog_seconds'] for r in group if r.get('watchdog_seconds') is not None}),
                status_counts=dict(Counter(r.get('status','unrecorded') for r in group)), **counts)


def summarize(rows, *, manifest=None):
    """Summarize one sealed phase/family/batch. Preserve fixtures as a distinct stratum."""
    arms, problems = _audit(rows, manifest)
    if not rows:
        return dict(phase=manifest['phase'] if manifest else 'unobserved', mode='unobserved',
                    arms={}, contrasts={}, incomplete={'allocation': problems} if problems else {})
    summary = dict(phase=rows[0]['phase'], family=rows[0].get('family'), mode=_mode(rows[0]),
                   arms={}, contrasts={}, incomplete={}, compression={}, selection={})
    summary['arms'] = {name: _arm_details(group.values()) for name,group in arms.items()}
    if problems:
        summary['incomplete']['allocation'] = problems
        for arm in {p['arm'] for p in problems} & summary['arms'].keys():
            summary['arms'][arm]['accuracy'] = None
    expected_arms = set(arms) | {p['arm'] for p in problems}
    for a,b in CONTRASTS:
        if a not in expected_arms or b not in expected_arms:
            continue
        pairs, incomplete = _matched(arms,a,b)
        name = f'{a}-{b}'
        if incomplete or problems:
            summary['incomplete'][name] = _problem_pairs(problems, incomplete)
            continue
        values = _pair_scores(pairs)
        stat = _estimate([l-r for l,r in values])
        summary['contrasts'][name] = stat
        if name == 'T2-T1':
            summary['gain_criteria'] = criteria(stat['estimate'],stat['interval'])
        if b == 'R1':
            accuracy, reference = np.mean(values,axis=0).tolist()
            left_tokens = _paired_metric(pairs,'restored_tokens','restore_tokens')
            right_tokens = _paired_metric({p:[(r,l) for l,r in m] for p,m in pairs.items()},
                                          'restored_tokens','restore_tokens')
            summary['compression'][a] = dict(accuracy=accuracy, reference_accuracy=reference,
                restored_tokens=left_tokens, reference_tokens=right_tokens,
                retained_accuracy_pct=100*accuracy/reference if reference else None,
                restore_savings_pct=100*(1-left_tokens/right_tokens) if right_tokens and left_tokens is not None else None)
    for name, group in arms.items():
        selected = defaultdict(list)
        for (pair,_),r in group.items():
            if isinstance(r.get('selection'),dict):
                selected[pair].append(r['selection'])
        if selected and not problems:
            metrics = {}
            for field in ('exact_match','family_correct','precision','recall','fallback'):
                def metric(s):
                    if field != 'fallback' and s['fallback']:
                        return 0
                    return s[field]
                if all(field in s and 'fallback' in s for vals in selected.values() for s in vals):
                    metrics[field] = _mean([_mean([metric(s) for s in vals]) for vals in selected.values()])
            summary['selection'][name] = metrics
    identical = defaultdict(lambda: dict(identical_notes=0, same_predictions=0, unchecked=0))
    for a,b in combinations(sorted(set(arms) & {'T0','T1','T2','T3'}),2):
        for k in arms[a].keys() & arms[b].keys():
            l,r = arms[a][k], arms[b][k]
            if l.get('note_hash') and l['note_hash'] == r.get('note_hash'):
                counts = identical[f'{a}/{b}']
                counts['identical_notes'] += 1
                if l.get('predictions') is None or r.get('predictions') is None:
                    counts['unchecked'] += 1
                elif l['predictions'] == r['predictions']:
                    counts['same_predictions'] += 1
    summary['identical_notes'] = dict(identical)
    if summary['phase'] == 'difficulty':
        summary['difficulty'] = difficulty_gate(rows, manifest=manifest)
    if summary['phase'] == 'padding':
        summary['padding'] = padding_gate(rows, manifest=manifest)
    if summary['phase'] == 'timing':
        summary['timing'] = timing_gate(rows, rows[0].get('timing_stage') == 'verify', manifest=manifest)
    return summary


def simulate(config):
    from .power import simulate_power
    return simulate_power(config)


def report(summary):
    """Render a reviewable Markdown report from the actual phase summaries."""
    phases = summary.get('phases', [summary] if 'phase' in summary else [])
    lines = ['# CogOS v0.1 pilot report', '',
             'Formal evaluation requires protocol freeze, review and explicit approval.', '']
    def section(title, value):
        lines.extend([f'### {title}', ''])
        if value is None or value == {} or value == []:
            lines.extend(['No measurements supplied.', ''])
        else:
            lines.extend(['```json', json.dumps(value, indent=2, allow_nan=False),
                          '```', ''])
    for p in phases:
        label = 'scripted fixture' if p.get('mode') == 'fixture' else p.get('mode','unknown')
        lines.extend([f"## {p.get('phase','Pending')} · {p.get('family') or 'all families'} · {label}",''])
        if p.get('arms'):
            lines.extend(['| Arm | Pairs | Sessions | Accuracy | Timeouts |',
                          '| --- | ---: | ---: | ---: | ---: |'])
            for arm, v in p['arms'].items():
                acc = 'unmeasured' if v['accuracy'] is None else f"{100*v['accuracy']:.2f}%"
                lines.append(f"| {arm} | {v['pairs']} | {v['sessions']} | {acc} | {v['timeouts']} |")
            lines.append('')
        submitted = {k:v for k,v in p.get('arms', {}).items() if 'valid_submitted_count' in v}
        if submitted:
            lines.extend(['### Submitted predictions', '',
                          'The primary score above counts every allocated prediction. The table below '
                          'pools valid submitted predictions across sessions to describe response quality.', '',
                          '| Arm | Correct | Submitted | Valid | Allocated | Correct among valid submissions |',
                          '| --- | ---: | ---: | ---: | ---: | ---: |'])
            for arm, v in submitted.items():
                ratio = v['accuracy_among_valid_submissions']
                text = 'undefined' if ratio is None else f'{100*ratio:.2f}%'
                lines.append(f"| {arm} | {v['correct_count']} | {v['submitted_count']} | {v['valid_submitted_count']} | {v['test_count']} | {text} |")
            lines.append('')
        if p.get('contrasts'):
            lines.extend(['| Paired difference | Pairs | Gain (points) | 95% whole-pair interval (points) |',
                          '| --- | ---: | ---: | ---: |'])
            for name,v in p['contrasts'].items():
                lo,hi = v['interval']
                lines.append(f"| {name} | {v['pairs']} | {100*v['estimate']:.2f} | {100*lo:.2f} to {100*hi:.2f} |")
            lines.append('')
        for key in ('incomplete','compression','selection','identical_notes','gain_criteria',
                    'difficulty','padding','timing','arms'):
            if p.get(key):
                section(key.replace('_',' ').capitalize(),p[key])
    for key,title in [('allocation','Locked allocation and artifact hashes'),('integrity','Integrity and safety'),
                      ('recovery','Exclusions, recovery and incomplete allocations'),('resources','Compute ceiling and usage'),
                      ('power','Power scenarios, rejection rates and required N'),('forecast','Compute forecast')]:
        section(title,summary.get(key))
    lines.extend(['## Decision','',
                  'T2 − T1 addresses selected advice versus generic advice. Attributing a gain to source '
                  'experience requires a separately approved and powered T2 − T0 comparison. '
                  'Retain the narrower claim for this protocol.', ''])
    return '\n'.join(lines)
