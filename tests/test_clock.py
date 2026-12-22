import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cogos.pilot import _abandoned_seconds, _clock


class ClockTests(unittest.TestCase):
    def test_idle_time_after_a_crash_is_bounded(self):
        lease = dict(start=10, deadline=20000, heartbeat=120, heartbeat_interval=15)
        self.assertEqual(_abandoned_seconds(lease, 10000), 125)
        self.assertEqual(_abandoned_seconds(lease, 125), 115)

    def test_periodic_flush_and_clean_shutdown(self):
        with tempfile.TemporaryDirectory() as temp, patch("cogos.pilot.HEARTBEAT_SECONDS", .01):
            root = Path(temp)
            with _clock(root, {"compute_hours": 1}, "difficulty"):
                end = time.monotonic() + 2
                while time.monotonic() < end:
                    lease = json.loads((root / "machine-time.json").read_text())["active"]
                    if lease["heartbeat"] > lease["start"]:
                        break
                    time.sleep(.01)
                self.assertGreater(lease["heartbeat"], lease["start"])
            record = json.loads((root / "machine-time.json").read_text())
            self.assertIsNone(record["active"])
            self.assertGreater(record["used"]["difficulty"], 0)
