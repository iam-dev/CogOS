import unittest
from itertools import product

from cogos.world import evaluate, output, rule_result, score, solve


class WorldTests(unittest.TestCase):
    def test_all_machines_and_all_inputs(self):
        for family, ds, expected_count in [
            ("linear", [0], 252),
            ("interaction", range(1, 7), 1512),
        ]:
            count = 0
            for a, b, c, d in product(range(1, 7), range(1, 7), range(7), ds):
                params = (a, b, c, d) if d else (a, b, c)
                queries = []

                def probe(x, y):
                    queries.append((x, y))
                    return output(params, x, y)

                self.assertEqual(solve(probe, family), params)
                expected_queries = [(0, 0), (1, 0), (0, 1)]
                if d:
                    expected_queries.append((1, 1))
                self.assertEqual(queries, expected_queries)
                for x, y in product(range(7), repeat=2):
                    self.assertEqual(output(params, x, y),
                                     (a*x + b*y + c + d*x*y) % 7)
                count += 1
            self.assertEqual(count, expected_count)

    def test_exact_discovery_requires_all_49(self):
        tree = ["mod", ["add", "A", "B"], 7]
        self.assertEqual(rule_result(tree, (1, 1, 0)),
                         {"matches": 49, "exact": True, "malformed": False})
        one_wrong = ["add", tree, ["div", ["mul", "A", "B"], 36]]
        self.assertEqual(rule_result(one_wrong, (1, 1, 0)),
                         {"matches": 48, "exact": False, "malformed": False})
        self.assertTrue(rule_result(["div", 2, ["sub", 6, "A"]], (1, 1, 0))["malformed"])

    def test_prediction_validation_and_missing(self):
        self.assertEqual(score([0, False, "2", 3.0, None, 7, 6], list(range(7))), 2/7)
        self.assertEqual(score([1], [1, 2]), 0.5)
        self.assertEqual(score([], [1]), 0)
        self.assertEqual(score([1, 2, 3], [1]), 1)
        with self.assertRaises(ValueError):
            score([], [])
        with self.assertRaises(ValueError):
            score([1], [True])

    def test_operations(self):
        cases = [
            (["abs", -3], 3), (["add", "A", "B"], 3),
            (["div", -3, 2], -2), (["div", 3, -2], -2),
            (["max", 3, 2], 3), (["min", 3, 2], 2),
            (["mod", -3, 2], 1), (["mul", 3, 2], 6),
            (["pow", -2, 8], 256), (["pow", 0, 0], 1),
            (["sub", 3, 1], 2),
        ]
        for tree, expected in cases:
            with self.subTest(tree=tree):
                self.assertEqual(evaluate(tree, 1, 2), expected)

    def test_invalid_trees_and_checked_intermediates(self):
        for tree in (
            ["add", 1], [], ["abs", 0, 0], ["pow", 2, 9], ["pow", 2, -1],
            ["mod", 2, 0], ["div", 2, 0], ["mod", 2, -1], True, 2.0, {}, "a",
            ["add", ["abs", -(2**63)], -1], ["pow", 2**32, 2],
            ["div", -(2**63), -1], 2**63, ["A", 0, 0], [[], 0], ["exec", 0],
        ):
            with self.subTest(tree=tree), self.assertRaises(ValueError):
                evaluate(tree, 0, 0)

    def test_tree_size_and_depth(self):
        tree = 1
        for _ in range(15):
            tree = ["abs", tree]
        self.assertEqual(evaluate(tree, 0, 0), 1)
        with self.assertRaises(ValueError):
            evaluate(["abs", tree], 0, 0)
        tree = 1
        for _ in range(6):
            tree = ["max", tree, tree]
        self.assertEqual(evaluate(["abs", tree], 0, 0), 1)
        with self.assertRaises(ValueError):
            evaluate(["max", tree, 0], 0, 0)

    def test_invalid_machine_and_input_parameters(self):
        for params in [(0, 1, 2), (1, 1, 0, 0), (1, 1, 7), (True, 1, 0), ()]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                output(params, 0, 0)
        for x in (-1, 7, True, 0.0):
            with self.subTest(x=x), self.assertRaises(ValueError):
                output((1, 1, 0), x, 0)
        with self.assertRaises(ValueError):
            solve(lambda *_: 0, "other")
