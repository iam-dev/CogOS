import unittest
from unittest.mock import patch

from cogos.analysis import difficulty_gate, padding_gate, simulate, summarize, timing_gate
from tests.test_analysis import rows


def allocation(r):
    sessions = {}
    seeds = {}
    for item in r:
        pair = item['pair_id']
        seed = item['seed']
        sessions.setdefault((pair, seed), []).append(item['arm'])
        seeds.setdefault(pair, set()).add(seed)
    return dict(phase=r[0]['phase'], family='linear',
                pairs=[{'pair_id': p, 'sampling_seeds': sorted(s)} for p, s in seeds.items()],
                sessions=[dict(pair_id=p, seed=s, execution_order=arms) for (p,s),arms in sessions.items()])


class AllocationIntegrityTests(unittest.TestCase):
    def test_infrastructure_failure_with_old_zero_score_is_incomplete(self):
        for state in ('failed', 'missing', 'quarantined', 'cancelled', 'unrecognized'):
            for gate, flag, arms, phase, count in [
                        (difficulty_gate, 'eligible', {'T1': .4, 'T3': .6}, 'difficulty', 30),
                        (padding_gate, 'equivalent', {'T1_padded': .5, 'T1_unpadded': .5}, 'padding', 3),
                        (timing_gate, 'resolved', {'T1': .4, 'T2': .6}, 'timing', 3)]:
                with self.subTest(state=state, phase=phase):
                    r = rows(arms, count, phase)
                    manifest = allocation(r)
                    r[0]['status'] = state
                    result = gate(r, manifest=manifest)
                    self.assertFalse(result[flag])
                    self.assertIn(0, result['incomplete'])
        r = rows({'T1': .4, 'T2': .6}, phase='power')
        manifest = allocation(r)
        r[-1].update(status='failed', accuracy=0)
        s = summarize(r, manifest=manifest)
        self.assertIn('T2-T1', s['incomplete'])
        self.assertIsNone(s['arms']['T2']['accuracy'])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            simulate({'rows':r,'manifest':manifest})

    def test_allocated_seed_missing_in_both_arms_is_still_incomplete(self):
        r = rows({'T1': .4, 'T3': .6}, 30, 'difficulty')
        extra = [dict(x, seed=3) for x in r if x['seed']==0]
        manifest = allocation(r+extra)
        gate = difficulty_gate(r, manifest=manifest)
        self.assertFalse(gate['eligible'])
        self.assertEqual(len(gate['incomplete']), 30)

    def test_entirely_missing_timing_batch_reports_allocated_pairs(self):
        manifest = allocation(rows({'T1': .4, 'T2': .6}, phase='timing'))
        gate = timing_gate([], manifest=manifest)
        self.assertFalse(gate['resolved'])
        self.assertEqual(len(gate['incomplete']), 3)

    def test_completed_session_with_missing_inference_turn_blocks_screen(self):
        r = rows({'T1': .4, 'T3': .6}, 30, 'difficulty')
        manifest = allocation(r)
        r[-1].update(missing_turns=1, status='completed')
        self.assertFalse(difficulty_gate(r, manifest=manifest)['eligible'])
        summary = summarize(r, manifest=manifest)
        self.assertIn('T3-T1', summary['incomplete'])
        self.assertEqual(summary['arms']['T3']['sessions'], 90)
        self.assertEqual(summary['incomplete']['allocation'][0]['reason'],
                         'consumed inference turn has no receipt')

    def test_timeouts_and_invalid_answers_are_retained(self):
        r = rows({'T1': .4, 'T2': .5})
        r[-1].update(status='expired', timeout=True, accuracy=0, missing_turns=1)
        r[-2].update(answer_status='missing', accuracy=0)
        s = summarize(r, manifest=allocation(r))
        self.assertEqual(s['incomplete'], {})
        self.assertIn('T2-T1', s['contrasts'])

    def test_watchdog_after_an_earlier_lost_turn_is_incomplete(self):
        r = rows({'T1': .4, 'T2': .5})
        manifest = allocation(r)
        r[-1].update(status='expired', timeout=True, accuracy=0, missing_turns=2,
                     infrastructure_missing_turns=1, reason='watchdog expired')
        self.assertIn('T2-T1', summarize(r, manifest=manifest)['incomplete'])

    def test_simulation_rejects_bad_null_with_high_detection(self):
        r = rows({'T1': .5, 'T2': .6}, phase='power')
        config = dict(rows=r, manifest=allocation(r), seed=12, candidate_sizes=[15],
                      scenarios=[dict(name='base',effect=.1,edge_fraction=0),
                                 dict(name='edge',effect=.1,edge_fraction=.2),
                                 dict(name='null',effect=0,edge_fraction=.2)])
        rates = dict(detection_rate=.97, magnitude_rate=.5, joint_rate=.5,
                     negative_rejection_rate=.02, two_sided_rejection_rate=.99)
        with patch('cogos.power._studies', return_value=rates):
            result = simulate(config)
        self.assertIsNone(result['required_n'])
        self.assertLess(result['null_rejection_limit'], .06)
        self.assertGreater(result['null_rejection_limit'], .05)

if __name__ == '__main__':
    unittest.main()
