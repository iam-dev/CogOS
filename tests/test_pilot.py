import copy
import json
from pathlib import Path
import tempfile
import unittest

from cogos.pilot import run_phase, schedule


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = json.loads(Path("configs/fixture.json").read_text())
        self.config["run_dir"] = self.temp.name

    def test_schedule(self):
        rows = schedule("diagnostic", self.config)
        first = rows[0]["pair_id"]
        self.assertEqual(sum(r["pair_id"] == first for r in rows), 30)
        self.assertEqual({r["arm"] for r in schedule("difficulty", self.config)}, {"T1", "T3"})
        self.assertEqual(len(schedule("development", self.config)), 150)

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            schedule("formal", self.config)
        for key in ["compute_hours", "calls", "tokens", "seconds", "max_output_tokens"]:
            bad = copy.deepcopy(self.config)
            bad.pop(key)
            with self.assertRaises(ValueError):
                schedule("development", bad)
        with self.assertRaises(ValueError):
            run_phase(dict(self.config, phase="diagnostic"))

    def test_fresh_inputs(self):
        dev = schedule("development", self.config)
        diag = schedule("diagnostic", self.config)
        self.assertTrue({r["pair_id"] for r in dev}.isdisjoint(r["pair_id"] for r in diag))
