import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from cogos import arms, controller, pilot, pilot_session
from cogos.allocation import seal
from cogos.pilot import run_phase, schedule
from cogos.pilot_worker import configure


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

    def test_interrupted_seal_can_complete_only_matching_payload(self):
        path = Path(self.temp.name) / 'allocation.json'
        digest = path.parent / '.digests' / (path.name + '.sha256')
        digest.parent.mkdir()
        original = {'phase': 'development'}
        digest.write_text(seal(original))
        with self.assertRaises(ValueError):
            pilot._seal(path, {'phase': 'diagnostic'})
        self.assertFalse(path.exists())
        self.assertEqual(pilot._seal(path, original), seal(original))
        self.assertEqual(pilot._read(path), original)

    def test_setup_stops_at_compute_cap_and_accounts_for_interruption(self):
        config = dict(self.config, phase='development', compute_hours=.05 / 3600)
        with patch.object(pilot, '_prepare', side_effect=lambda *_: time.sleep(2)), \
                self.assertRaises(TimeoutError):
            started = time.monotonic()
            run_phase(config)
        self.assertLess(time.monotonic() - started, 1)
        clock = json.loads((Path(self.temp.name) / 'machine-time.json').read_text())
        self.assertIsNone(clock['active'])
        self.assertGreaterEqual(clock['used']['development'], .045)

    def test_formatter_consumes_remaining_budget_before_dispatch(self):
        configure(self.config)
        pair = pilot._pairs('development', self.config, 'linear', 0, 'a' * 64, 'b' * 64)[0]
        db = Path(self.temp.name) / 'checkpoints.sqlite'
        now = [time.time()]
        deadline = now[0] + 1
        original_format = pilot_session.inference.format_request

        def delayed(*args, **kwargs):
            result = original_format(*args, **kwargs)
            now[0] += 2
            return result

        with patch('time.time', side_effect=lambda: now[0]), \
                patch.object(pilot_session.inference, 'format_request', side_effect=delayed), \
                patch.object(pilot_session.inference, 'infer') as dispatch, \
                self.assertRaises(TimeoutError):
            pilot_session.session(db, self.config, 'a' * 64, pair, pair['sampling_seeds'][0],
                       'source', None, {}, {}, deadline)
        dispatch.assert_not_called()
        run = f"{pair['pair_id']}/{pair['sampling_seeds'][0]}/source"
        state = controller.inspect_run(db, run)
        self.assertEqual(state['status'], 'expired')
        self.assertEqual(state['remaining']['calls'], self.config['calls'])

    def test_slow_note_validation_expires_session_before_inference(self):
        config = dict(self.config, seconds=.1)
        configure(config)
        pair = pilot._pairs('development', config, 'linear', 0, 'a' * 64, 'b' * 64)[0]
        db = Path(self.temp.name) / 'checkpoints.sqlite'
        args = (db, config, 'a' * 64, pair, pair['sampling_seeds'][0], 'T1', None,
                {arms.GENERIC_NOTE: arms.GENERIC_NOTE}, {}, time.time() + 30)
        with patch.object(pilot_session.inference, 'verify_notes', side_effect=lambda *_: time.sleep(2)), \
                patch.object(pilot_session.inference, 'infer') as dispatch:
            started = time.monotonic()
            row, _ = pilot_session.session(*args)
            self.assertLess(time.monotonic() - started, 1)
            replay, _ = pilot_session.session(*args)
        dispatch.assert_not_called()
        self.assertEqual(row['status'], 'expired')
        self.assertEqual(row['missing_count'], 10)
        self.assertEqual(row, replay)
