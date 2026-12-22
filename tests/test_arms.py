import copy
import hashlib
import itertools
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from cogos import arms


class SourceSeals(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "pilot.sqlite"
        self.predictions = [6, 2, None]
        self.observations = [[6, 1, 0], [1, 0, 3]]
        self.hypothesis = "  My hypothesis uses π.\n"
        self.rule = ["mul", "A", "B"]

    def snapshot(self, run="source", hypothesis=None):
        arms.seal_predictions(self.db, run, self.predictions)
        return arms.seal_source(
            self.db, run, self.observations,
            self.hypothesis if hypothesis is None else hypothesis, self.rule,
        )

    def test_order_and_immutable_replays(self):
        with self.assertRaises(ValueError):
            arms.seal_source(self.db, "source", [], "", None)
        arms.seal_predictions(self.db, "source", self.predictions)
        with self.assertRaises(ValueError):
            arms.load_source(self.db, "source")
        snapshot = self.snapshot()
        self.assertEqual(self.snapshot(), snapshot)
        self.assertEqual(arms.load_source(self.db, "source"), snapshot)
        with self.assertRaises(ValueError):
            arms.seal_predictions(self.db, "source", [5])
        with self.assertRaises(ValueError):
            self.snapshot(hypothesis=self.hypothesis.rstrip())
        self.assertEqual(arms.load_source(self.db, "source"), snapshot)
        self.assertEqual(snapshot["manifest"]["hashes"]["hypothesis"],
                         hashlib.sha256(self.hypothesis.encode()).hexdigest())

    def test_extra_observation_metadata_cannot_enter_evidence(self):
        arms.seal_predictions(self.db, "source", self.predictions)
        for rows in ([{"point": [0, 0], "output": 1, "truth": [3]}],
                     [[0, 1, 2, "private"]], [[0, 5, True]], [[0, 7, 0]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                arms.seal_source(self.db, "source", rows, "", None)
        self.snapshot()
        with self.assertRaises(ValueError):
            arms.load_source(self.db, "source", expected_digest="different")

    def test_database_manifest_checked_on_reload(self):
        self.snapshot()
        with sqlite3.connect(self.db) as connection:
            connection.execute("UPDATE source_manifests SET digest = 'damaged'")
        with self.assertRaises(ValueError):
            arms.load_source(self.db, "source")

    def test_views(self):
        original = self.snapshot()
        source = dict(original, filenames="private", target_family="private")
        r1 = arms.restart_view(source, "R1")
        self.assertEqual(r1, {"observations": self.observations})
        r3 = {"rule": self.rule, "hypothesis": self.hypothesis}
        self.assertEqual(arms.restart_view(source, "R2"), {**r1, **r3})
        self.assertEqual(arms.restart_view(source, "R3"), r3)
        blind = arms.selector_view(source, "T0")
        informed = arms.selector_view(source, "T2")
        self.assertEqual(set(informed), {"instructions", "catalog", "evidence"})
        self.assertEqual(informed["evidence"], {**r1, **r3})
        self.assertEqual(blind["evidence"], {"observations": [], "hypothesis": "", "rule": None})
        self.assertEqual({**blind, "evidence": informed["evidence"]}, informed)
        informed["catalog"]["A"] = "altered"
        informed["evidence"]["observations"].clear()
        r3["rule"] = None
        self.assertEqual(arms.selector_view(self.snapshot("other", "different"), "T0"), blind)
        self.assertEqual(source["observations"], self.observations)

    def test_unsealed_corrupt_or_wrong_views_fail_closed(self):
        snapshot = self.snapshot()
        bad = copy.deepcopy(snapshot)
        bad["predictions"][0] = 4
        for source in ({}, {"observations": []}, bad, {**snapshot, "digest": "broken"}):
            for view, arm in [(arms.restart_view, "R1"), (arms.selector_view, "T0"),
                              (arms.selector_view, "T2")]:
                with self.subTest(arm=arm), self.assertRaises(ValueError):
                    view(source, arm)
        with self.assertRaises(ValueError):
            arms.restart_view(snapshot, "T2")
        with self.assertRaises(ValueError):
            arms.selector_view(snapshot, "T3")


class TacticSelection(unittest.TestCase):
    def test_every_permitted_set_and_expert(self):
        notes = []
        for k in range(1, 4):
            for subset in itertools.combinations("ABCDEFGH", k):
                ids = list(subset)
                raw = json.dumps(ids[::-1])
                selection = arms.validate_selection(raw)
                self.assertFalse(selection["fallback"])
                self.assertEqual(selection["raw"], raw)
                self.assertEqual(selection["ids"], ids)
                self.assertEqual(selection["note"], " ".join(arms.CATALOG[i] for i in ids))
                self.assertEqual(selection["note_hash"],
                                 hashlib.sha256(selection["note"].encode()).hexdigest())
                notes.append(selection["note"])
        self.assertEqual(len(set(notes)), 92)
        self.assertEqual(set(arms.all_notes()), {*notes, arms.GENERIC_NOTE})
        self.assertEqual(arms.expert_ids("linear"), ["A", "C"])
        self.assertEqual(arms.expert_ids("interaction"), ["B", "C", "D"])
        self.assertEqual(arms.validate_selection('["D","B","C"]')["note"],
                         arms.render(arms.expert_ids("interaction")))
        with self.assertRaises(ValueError):
            arms.expert_ids("unknown")

    def test_invalid_falls_back_to_generic(self):
        for raw in ('[]', '["A","A"]', '["A","B","C","D"]', '["Z"]',
                    '{"ids":["C"]}', '["a"]', '["A", 0]', '["A"] trailing', '',
                    '[["A"]]', '"A"', None, ' ' * 4096 + '["A"]'):
            with self.subTest(raw=str(raw)[:15]):
                result = arms.validate_selection(raw)
                self.assertTrue(result["fallback"])
                self.assertTrue(result["reason"])
                self.assertEqual(result["ids"], [])
                self.assertEqual(result["note"], arms.GENERIC_NOTE)
        with self.assertRaises(ValueError):
            arms.render(["A", "A"])

    def test_family_identification_separate_from_method(self):
        quality = arms.selection_quality(["B", "D"], "interaction")
        self.assertTrue(quality["correct_family"])
        self.assertFalse(quality["exact_match"])
        self.assertEqual(quality["precision"], 1.)
        self.assertAlmostEqual(quality["recall"], 2 / 3)
        self.assertFalse(arms.selection_quality(["A", "B", "C"], "linear")["correct_family"])
        self.assertTrue(arms.selection_quality(["C", "A"], "linear")["exact_match"])
        self.assertFalse(any(arms.selection_quality([], "interaction").values()))
