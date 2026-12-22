import unittest

from cogos.analysis import (criteria, difficulty_gate, forecast, padding_gate,
                            report, simulate, summarize, timing_gate)


def rows(arms, count=3, phase='diagnostic'):
    return [dict(phase=phase, family='linear', mode='model', pair_id=i, seed=s,
                 arm=arm, accuracy=v, status='completed', test_count=10,
                 restored_tokens=400 if arm == 'R1' else 100,
                 input_tokens=500, wall_seconds=10, watchdog_seconds=60)
            for i in range(count) for s in range(3) for arm, v in arms.items()]


class AnalysisTests(unittest.TestCase):
    def test_scientific_and_practical_decisions(self):
        c = criteria(.08, [.01, .15])
        self.assertTrue(c['positive'])
        self.assertFalse(c['magnitude'])
        self.assertFalse(c['joint'])

    def test_pairs_ratios_and_undefined(self):
        r = rows({'R1': .8, 'R2': .7, 'R3': .8, 'T1': .4, 'T2': .6})
        s = summarize(r)
        self.assertEqual(s['contrasts']['T2-T1']['pairs'], 3)
        self.assertAlmostEqual(s['compression']['R3']['retained_accuracy_pct'], 100)
        self.assertAlmostEqual(s['compression']['R3']['restore_savings_pct'], 75)
        for row in r:
            if row['arm'] == 'R1':
                row.update(accuracy=0, restored_tokens=0)
        self.assertIsNone(summarize(r)['compression']['R3']['retained_accuracy_pct'])
        self.assertIsNone(summarize(r)['compression']['R3']['restore_savings_pct'])

    def test_incomplete_pairs_and_mode_separation(self):
        r = rows({'T1': .4, 'T2': .6})
        s = summarize(r[:-1])
        self.assertIn('T2-T1', s['incomplete'])
        self.assertNotIn('T2-T1', s['contrasts'])
        with self.assertRaises(ValueError):
            summarize(r + [dict(r[0], mode='fixture')])
        with self.assertRaises(ValueError):
            summarize(r + r[:1])

    def test_gates(self):
        screen = rows({'T1': .4, 'T3': .5}, 30, 'difficulty')
        self.assertTrue(difficulty_gate(screen)['eligible'])
        self.assertFalse(difficulty_gate(screen[:-1])['eligible'])
        with self.assertRaises(ValueError):
            difficulty_gate(screen + [dict(screen[0], arm='T2')])
        self.assertTrue(padding_gate(rows({'T1_padded': .4, 'T1_unpadded': .4},
                                         phase='padding'))['equivalent'])
        batch = rows({'T1': .5, 'T2': .5}, phase='timing')
        self.assertEqual(timing_gate(batch)['proposed_seconds'], 60)
        batch[-1]['status'] = 'timeout'
        self.assertFalse(timing_gate(batch)['resolved'])
        self.assertFalse(timing_gate(batch, verification=True)['resolved'])

    def test_scored_rule_counts(self):
        r = rows({'source': .3}, count=1)
        for row, exact, malformed in zip(r, (True, False, False), (False, True, False)):
            row['rule_result'] = dict(exact=exact, malformed=malformed)
        arm = summarize(r)['arms']['source']
        self.assertEqual(arm['exact_discovery'], 1)
        self.assertEqual(arm['invalid_rule'], 1)
        del r[0]['rule_result']
        self.assertIsNone(summarize(r)['arms']['source']['invalid_rule'])

    def test_hours(self):
        f = forecast({'session': 100 * 3 * 8}, {'session': 2},
                     used_hours=20, overhead_hours=3, ceiling_hours=100)
        self.assertEqual(f['session_hours'], 80)
        self.assertFalse(f['feasible'])

    def test_power_needs_independent_prespecified_data(self):
        with self.assertRaises(ValueError):
            simulate({'rows': rows({'T1': .5, 'T2': .6})})
        r = rows({'T1': .5, 'T2': .6}, phase='power')
        config = dict(rows=r, seed=19, candidate_sizes=[8], simulations=10_000,
                      scenarios=[dict(name='empirical', effect=.10, edge_fraction=0),
                                 dict(name='higher', effect=.10, edge_fraction=.2),
                                 dict(name='null', effect=0, edge_fraction=.2)])
        result = simulate(config)
        self.assertEqual(result['studies'][0]['detection_rate'], 1)
        self.assertEqual(result['studies'][0]['magnitude_rate'], 1)
        for item in result['studies']:
            self.assertLessEqual(item['joint_rate'], item['detection_rate'])
        self.assertIn('Formal', report(summarize(r)))

if __name__ == '__main__':
    unittest.main()
