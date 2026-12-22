"""Regression cases for interrupted inference and context pressure."""

import http.client
import json
from pathlib import Path
import socketserver
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cogos import controller, inference, pilot, pilot_session
from cogos.pilot_worker import configure


class DropConnection(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.recv(4096)
        # Disappear after accepting the request, before sending a response.


class PilotInterruptionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cfg = dict(json.loads(Path("configs/fixture.json").read_text()),
                        phase="development", run_dir=str(self.root))
        configure(self.cfg)
        self.pair = pilot._pairs("development", self.cfg, "linear", 0, "a"*64, "b"*64)[0]
        self.db = self.root / "checkpoints.sqlite"
        self.seed = self.pair["sampling_seeds"][0]
        self.run = f"{self.pair['pair_id']}/{self.seed}/source"

    def session(self):
        return pilot_session.session(self.db, self.cfg, 'f'*64, self.pair, self.seed,
                                     "source", None, {}, {}, time.time()+60)[0]

    def test_mid_phase_disconnect_stops_without_a_score_or_following_dispatch(self):
        complete = inference.FixtureBackend.complete
        calls = []
        server = socketserver.TCPServer(("127.0.0.1", 0), DropConnection)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.handle_request, daemon=True)
        worker.start()

        def disconnected(backend, req, timeout):
            view = json.loads(req["view_json"])
            calls.append(view)
            if "catalog" in view:
                conn = http.client.HTTPConnection(*server.server_address, timeout=1)
                try:
                    conn.request("POST", "/completion", body=b"{}")
                    conn.getresponse()
                finally:
                    conn.close()
            return complete(backend, req, timeout)

        with patch.object(inference.FixtureBackend, "complete", disconnected):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "RemoteDisconnected"):
                pilot.run_phase(self.cfg)
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(sum("catalog" in v for v in calls), 1)
        self.assertFalse((self.root / 'development/results.json').exists())
        self.assertFalse((self.root / 'condition.json').exists())
        with sqlite3.connect(self.db) as db:
            runs = [r[0] for r in db.execute("SELECT run FROM runs")]
        self.assertEqual(len(runs), 2)
        lost = next(run for run in runs if "select-" in run)
        state = controller.inspect_run(self.db, lost)
        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["turns"]["turn-0"]["state"], "missing")
        self.assertIn("RemoteDisconnected", state["reason"])
        self.assertEqual(len(state["infrastructure_events"]), 1)
        with patch.object(inference, "infer", side_effect=AssertionError("duplicate dispatch")):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "RemoteDisconnected"):
                pilot.run_phase(self.cfg)
        self.assertEqual(controller.inspect_run(self.db, lost), state)

    def test_lost_tool_turn_blocks_phase_on_immediate_restart(self):
        with patch.object(inference, "infer", side_effect=ConnectionRefusedError("server unavailable")):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "server unavailable"):
                pilot.run_phase(self.cfg)
        progress_path = self.root / "development/progress.json"
        progress = json.loads(progress_path.read_text())
        self.assertEqual(progress["completed_sessions"], 0)
        self.assertEqual(progress["total_sessions"], 150)
        lost = progress["interrupted_session"]
        run = f"{lost['pair_id']}/{lost['seed']}/{lost['arm']}"
        before = controller.inspect_run(self.db, run)
        turn = before["turns"]["turn-0"]
        self.assertFalse(turn["limits"]["final"])
        self.assertEqual(turn["state"], "missing")
        self.assertEqual(before["remaining"]["calls"], self.cfg["calls"] - 1)
        self.assertEqual(before["remaining"]["probes"], 5)
        with patch.object(inference, "infer") as dispatch:
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "server unavailable"):
                pilot.run_phase(self.cfg)
        dispatch.assert_not_called()
        self.assertEqual(controller.inspect_run(self.db, run), before)
        self.assertEqual(json.loads(progress_path.read_text())["completed_sessions"], 0)
        self.assertFalse((self.root / "development/results.json").exists())

    def test_unreported_tool_dispatch_loss_is_terminal(self):
        class Crash(BaseException):
            pass

        with patch.object(inference, "infer", side_effect=Crash), self.assertRaises(Crash):
            self.session()
        with patch.object(inference, "infer") as dispatch:
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "durable receipt"):
                self.session()
        dispatch.assert_not_called()
        state = controller.inspect_run(self.db, self.run)
        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["turns"]["turn-0"]["state"], "missing")

    def test_pre_dispatch_failure_can_resume_before_deadline(self):
        with patch.object(inference, "format_request", side_effect=OSError("server unavailable")):
            with self.assertRaises(pilot_session.PhaseInterrupted):
                self.session()
        before = controller.inspect_run(self.db, self.run)
        self.assertEqual(before["turns"], {})
        self.assertEqual(self.session()["answer_status"], "valid")
        self.assertEqual(controller.inspect_run(self.db, self.run)["deadline"], before["deadline"])

    def test_outage_without_dispatch_cannot_turn_into_a_watchdog_score(self):
        with patch.object(inference, "format_request", side_effect=TimeoutError("loopback read timed out")):
            with self.assertRaises(pilot_session.PhaseInterrupted):
                self.session()
        state = controller.inspect_run(self.db, self.run)
        self.assertEqual(state["remaining"]["calls"], self.cfg["calls"])
        with patch('time.time', return_value=state["deadline"] + 1):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "loopback read timed out"):
                self.session()
        self.assertEqual(controller.inspect_run(self.db, self.run)["status"], "failed")

    def test_context_limit_forces_one_logged_compacted_final(self):
        fmt = inference.format_request
        def overlong(view, *args, **kwargs):
            if view.get("history"):
                raise inference.ContextLimitExceeded("test context limit")
            return fmt(view, *args, **kwargs)
        with patch.object(inference, "format_request", side_effect=overlong):
            row = self.session()
        state = controller.inspect_run(self.db, self.run)
        self.assertEqual(len(state["turns"]), 2)
        final = state["turns"]["turn-1"]["receipt"]
        self.assertTrue(final["final"])
        self.assertEqual(final["history_entries_omitted"], 1)
        self.assertEqual(row["answer_status"], "valid")
        with patch.object(inference, "infer", side_effect=AssertionError("duplicate dispatch")):
            self.assertEqual(row, self.session())

    def test_watchdog_inside_dispatch_is_a_scored_timeout(self):
        self.cfg["seconds"] = 10
        configure(self.cfg)
        now = [time.time()]
        def late_dispatch(*args, **kwargs):
            now[0] += 11
            raise TimeoutError("session watchdog expired")
        with patch("time.time", side_effect=lambda: now[0]), patch.object(inference, "infer", side_effect=late_dispatch):
            row = self.session()
        self.assertEqual(row["answer_status"], "timeout")
        self.assertEqual(row["missing_turns"], 1)
        self.assertEqual(row["infrastructure_missing_turns"], 0)
        self.assertEqual(row["accuracy"], 0)

    def test_slow_initial_checkpoint_is_live_watchdog_time(self):
        self.cfg["seconds"] = 10
        configure(self.cfg)
        now = [time.time()]
        start = controller.start_run
        def slow_commit(*args):
            state = start(*args)
            now[0] += 11
            return state
        with patch("time.time", side_effect=lambda: now[0]), patch.object(controller, "start_run", side_effect=slow_commit):
            row = self.session()
        self.assertEqual(row["answer_status"], "timeout")
        self.assertEqual(row["missing_turns"], 0)
        self.assertEqual(row["infrastructure_interruptions"], 0)

    def test_lost_final_after_unreported_crash_cannot_be_replaced_or_scored(self):
        complete = inference.FixtureBackend.complete
        class Crash(BaseException):
            pass
        def crash(backend, req, timeout):
            if "test_inputs" in json.loads(req["view_json"]):
                raise Crash
            return complete(backend, req, timeout)
        with patch.object(inference.FixtureBackend, "complete", crash), self.assertRaises(Crash):
            self.session()
        self.assertEqual(controller.inspect_run(self.db, self.run)["status"], "active")
        with patch.object(inference, "infer", side_effect=AssertionError("duplicate dispatch")):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "final answer missing"):
                self.session()

    def test_incomplete_cached_diagnostic_blocks_replay_and_power_prerequisite(self):
        self.cfg.update(diagnostic_pairs=1)
        freeze = pilot._seal(self.root / "configuration.json", {"protocol": "test freeze"})
        model = "a" * 64
        def store(phase, folder, incomplete=False):
            pairs = pilot._pairs(phase, self.cfg, "linear", 0, model, freeze)
            roster = [{"pair_id": pair["pair_id"], "seed": seed,
                       "execution_order": pilot._sessions(pair, seed)} for pair in pairs
                      for seed in pair["sampling_seeds"]]
            manifest = dict(version=1, phase=phase, family="linear", batch=0,
                            freeze=freeze, sessions=roster, pairs=pairs)
            digest = pilot._seal(folder / "manifest.json", manifest)
            rows = [dict(pair_id=plan["pair_id"], seed=plan["seed"], arm=arm, status="completed",
                         phase=phase, family="linear", backend="fixture", accuracy=.5,
                         manifest_digest=digest) for plan in roster for arm in plan["execution_order"]]
            if incomplete:
                rows[-1].update(status="failed", accuracy=0)
            pilot._seal(folder / "results.json", dict(phase=phase, family="linear", backend="fixture",
                                                      manifest_digest=digest, rows=rows))
            return digest
        store("development", self.root / "development")
        screen = store("difficulty", self.root / "difficulty" / "linear")
        pilot._seal(self.root / "condition.json", {"family":"linear", "configuration_digest":freeze,
                    "screens":[{"family":"linear", "manifest_digest":screen}]})
        store("diagnostic", self.root / "diagnostic", incomplete=True)
        with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "incomplete allocated sessions"):
            pilot._one(self.root, "diagnostic", "linear", 0, self.cfg, {"model_sha256":model},
                       {}, freeze, time.time()+60)
        with patch.object(pilot, "_prepare", side_effect=AssertionError("contacted model")):
            with self.assertRaisesRegex(pilot_session.PhaseInterrupted, "incomplete allocated sessions"):
                pilot.run_phase(dict(self.cfg, phase="power"))

    def test_malformed_final_belongs_to_model(self):
        complete = inference.FixtureBackend.complete
        truncated = '{"predictions":[0,1,2,3,4,5,6,0,1,2],"hypothesis":"example","rule":["add",'
        def malformed(backend, req, timeout):
            result = complete(backend, req, timeout)
            if "test_inputs" in json.loads(req["view_json"]):
                result.update(text=truncated, stop_type="limit")
            return result
        with patch.object(inference.FixtureBackend, "complete", malformed):
            row = self.session()
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["answer_status"], "invalid")
        self.assertEqual(row["invalid_count"], 10)
        self.assertEqual(row["accuracy"], 0)
