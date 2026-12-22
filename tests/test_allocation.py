import copy
import hashlib
import itertools
from pathlib import Path
import tempfile
import unittest

from cogos.allocation import allocate, read_manifest, save_manifest, seal, verify_manifest


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.budgets = {"probes": 6, "calls": 8, "tokens": 1000, "seconds": 15}
        self.freeze = {"model_hash": "a" * 64, "prompt_hash": "b" * 64}

    def pairs(self, phase="development", family="linear", count=5, **options):
        return allocate(phase, 999, count, family, self.budgets, **(self.freeze | options))

    def test_partitions(self):
        grid = set(itertools.product(range(7), repeat=2))
        references = {(0, 0), (1, 0), (0, 1), (1, 1)}
        for family in ("linear", "interaction"):
            for pair in self.pairs(family=family):
                self.assertNotEqual(pair["source"]["params"], pair["target"]["params"])
                self.assertNotEqual(pair["source"]["generator_seed"], pair["target"]["generator_seed"])
                for machine in (pair["source"], pair["target"]):
                    self.assertEqual(len(machine["params"]), 3 if family == "linear" else 4)
                    pool, test, restart = [set(map(tuple, machine[key]))
                                           for key in ("pool", "test", "restart")]
                    self.assertEqual((len(pool), len(test), len(restart)), (29, 10, 10))
                    self.assertEqual(pool | test | restart, grid)
                    self.assertTrue(references <= pool)

    def test_replay_and_matching(self):
        seeds = [3, 5, 7, 11]
        arms = ["T1", "T3"]
        pairs = self.pairs(phase="difficulty", sampling_seeds=seeds, arms=arms)
        self.assertEqual(pairs, self.pairs(phase="difficulty", sampling_seeds=seeds, arms=arms))
        self.assertEqual(pairs[:2], self.pairs(phase="difficulty", count=2,
                                              sampling_seeds=seeds, arms=arms))
        all_orders = set()
        for pair in pairs:
            self.assertEqual(len(set(pair["sampling_seeds"])), 4)
            self.assertEqual(pair["budgets"], self.budgets)
            for seed in pair["sampling_seeds"]:
                order = pair["arm_order"][str(seed)]
                self.assertCountEqual(order, arms)
                all_orders.add(tuple(order))
        self.assertEqual(len(all_orders), 2)
        self.assertNotEqual(pairs[0]["sampling_seeds"], pairs[1]["sampling_seeds"])

    def test_run_ids_independent_of_repeated_formulas_and_phase(self):
        first = self.pairs(count=260)
        second = self.pairs(phase="diagnostic", count=260)
        formulas = lambda group: {tuple(pair["source"]["params"]) for pair in group}
        self.assertTrue(formulas(first) & formulas(second))
        self.assertEqual(len({p["pair_id"] for p in first + second}), 520)
        self.assertNotEqual(first[0]["source"]["generator_seed"], second[0]["source"]["generator_seed"])
        self.assertNotEqual(first[0]["pair_id"], self.pairs(family="interaction")[0]["pair_id"])

    def test_canonical_seal_and_tampering(self):
        self.assertEqual(seal({"z": 2, "a": "µ"}),
                         hashlib.sha256('{"a":"µ","z":2}'.encode()).hexdigest())
        pair = self.pairs()[0]
        saved = seal(pair)
        verify_manifest(pair, saved)
        pair["target"]["test"].reverse()
        self.assertNotEqual(saved, seal(pair))
        with self.assertRaises(ValueError):
            verify_manifest(pair, saved)
        with self.assertRaises(ValueError):
            seal({"value": float("nan")})

    def test_separate_protected_digest_survives_retry_and_detects_edit(self):
        record = {"pairs": self.pairs()}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "data", "allocation.json")
            digest = Path(temp, "control", "allocation.sha256")
            save_manifest(record, path, digest)
            self.assertEqual(read_manifest(path, digest), record)
            self.assertEqual(save_manifest(record, path, digest), seal(record))
            self.assertFalse(digest.stat().st_mode & 0o222)
            with self.assertRaises(ValueError):
                save_manifest({"pairs": []}, path, digest)
            path.chmod(0o600)
            path.write_bytes(path.read_bytes() + b' ')
            with self.assertRaises(ValueError):
                read_manifest(path, digest)
            with self.assertRaises(ValueError):
                save_manifest(record, path, digest)

    def test_missing_limits_and_invalid_inputs(self):
        for key in self.budgets:
            config = copy.copy(self.budgets)
            del config[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                allocate("development", 3, 5, "linear", config, **self.freeze)
        for args in [
            {"sampling_seeds": [1, 1, 2]}, {"sampling_seeds": [1, 2]},
            {"model_hash": "bad"}, {"prompt_hash": None}, {"family": "unknown"},
            {"count": 0}, {"arms": ["T0", "T0"]},
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.pairs(**args)
        with self.assertRaises(ValueError):
            self.pairs(phase="difficulty", arms=["T1", "T2"])
