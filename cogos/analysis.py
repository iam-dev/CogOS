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


def _matched(arms, a, b):
    """Report every unbalanced allocation; never drop incomplete observations silently."""
    by_pair = defaultdict(list)
    incomplete = set()
    for pair, seed in sorted(arms[a].keys() | arms[b].keys(), key=str):
        key = (pair, seed)
        left, right = arms[a].get(key), arms[b].get(key)
        bad = (None, 'cancelled', 'canceled', 'quarantined', 'pending', 'running')
        if any(r is None or r.get('accuracy') is None or
               r.get('status', 'completed') in bad for r in (left, right)):
            incomplete.add(pair)
        else:
            by_pair[pair].append((left, right))
    incomplete.update(pair for pair, values in by_pair.items() if len(values) < 3)
    return by_pair, sorted(incomplete, key=str)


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


def _check_phase(rows, phase):
    if not rows or any(r.get('phase') != phase for r in rows):
        raise ValueError(f'requires {phase} phase data')


def difficulty_gate(rows):
    _check_phase(rows, 'difficulty')
    if any(r['arm'] not in {'T1', 'T3'} for r in rows):
        raise ValueError('difficulty uses only T1 and T3')
    pair, missing = _matched(_index(rows), 'T3', 'T1')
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


def padding_gate(rows):
    _check_phase(rows, 'padding')
    arms = _index(rows)
    padded = 'T1_padded' if 'T1_padded' in arms else 'T1'
    unpadded = 'T1_unpadded' if 'T1_unpadded' in arms else 'T1-unpadded'
    pair, missing = _matched(arms, padded, unpadded)
    result = dict(equivalent=False, incomplete=missing)
    if pair and not missing:
        eq = _estimate([a-b for a,b in _pair_scores(pair)], .90)
        lo, hi = eq['interval']
        result.update(gap=eq, equivalent=lo > -.05+1e-12 and hi < .05-1e-12)
    return result


def timing_gate(rows, verification=False):
    """Assess one full timing batch, preserving censored observations in arm counts."""
    _check_phase(rows, 'timing')
    _stratum(rows)
    if len({(r.get('timing_batch'), r.get('timing_stage')) for r in rows}) != 1:
        raise ValueError('timing batches must be assessed separately')
    groups = defaultdict(list)
    for r in rows:
        groups[r['arm']].append(r)
    by_arm = {}
    seconds = []
    incomplete = False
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
                verification=verification)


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


def summarize(rows):
    """Summarize one sealed phase/family/batch. Preserve fixtures as a distinct stratum."""
    if not rows:
        return dict(phase='unobserved', mode='unobserved', arms={}, contrasts={}, incomplete={})
    arms = _index(rows)
    summary = dict(phase=rows[0]['phase'], family=rows[0].get('family'), mode=_mode(rows[0]),
                   arms={}, contrasts={}, incomplete={}, compression={}, selection={})
    summary['arms'] = {name: _arm_details(group.values()) for name,group in arms.items()}
    for a,b in CONTRASTS:
        if a not in arms or b not in arms:
            continue
        pairs, incomplete = _matched(arms,a,b)
        name = f'{a}-{b}'
        if incomplete:
            summary['incomplete'][name] = incomplete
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
        if selected:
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
        summary['difficulty'] = difficulty_gate(rows)
    if summary['phase'] == 'padding':
        summary['padding'] = padding_gate(rows)
    if summary['phase'] == 'timing':
        summary['timing'] = timing_gate(rows, rows[0].get('timing_stage') == 'verify')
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
