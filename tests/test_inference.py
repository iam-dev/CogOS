import hashlib
import unittest
from unittest.mock import patch

from cogos import inference as api


class BoundaryFixture(api.FixtureBackend):
    """Simulate a BPE merge at the note's JSON closing quote."""

    def tokenize(self, text, *, formatted=False):
        text = text.replace('x"', '§')
        return [ord(c) for c in text]


class InferenceTests(unittest.TestCase):
    def setUp(self):
        self.seen = []
        def answer(view, seed):
            self.seen.append(view)
            return "answer"
        self.backend = BoundaryFixture(answer)
        api.configure(self.backend, context_size=4096, max_output_tokens=16,
                      timeout_seconds=4, temperature=0)

    def test_completed_turn_is_stateless_and_measured(self):
        source = {"evidence": "distinct source secret"}
        first = api.format_request(source, 123, restored_state=source)
        self.assertEqual(first["restored_tokens"], api.token_count(api.serialize(source)))
        result = api.infer(first)
        self.assertEqual(result["input_tokens"], first["prompt_tokens"])
        self.assertEqual(result["text"], "answer")
        self.assertEqual(result["prompt_sha256"], hashlib.sha256(
            first["prompt"].encode()).hexdigest())
        second = api.format_request({"evidence": ""}, 123)
        self.assertNotIn("distinct source secret", second["prompt"])
        self.assertEqual(second["restored_tokens"], 0)
        api.infer(second)
        self.assertEqual(self.seen, [source, {"evidence": ""}])

    def test_limits(self):
        with self.assertRaises(ValueError):
            api.format_request({"note": "a" * 4096}, 4)
        with self.assertRaises(ValueError):
            api.format_request({}, 4, max_output_tokens=17)
        request = api.format_request({}, 4)
        with patch.object(self.backend, "complete", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                api.infer(request)
        with self.assertRaises(ValueError):
            api.infer(request, timeout_seconds=5)

    def test_note_and_formatted_lengths(self):
        view = {"note": "ax", "neighbor": "fixed"}
        notes = ("ax", "cz", "longer generic note")
        with patch.object(api, "_all_notes", return_value=notes):
            table = api.prepare_notes(view, 8)
            self.assertEqual(set(table), set(notes))
            self.assertEqual(len({api.token_count(s) for s in table.values()}), 1)
            lengths = [api.format_request(dict(view, note=t), 8)["prompt_tokens"]
                       for t in table.values()]
            self.assertEqual(len(set(lengths)), 1)
            api.verify_notes(view, table)
            api.verify_note(view, table["ax"], table["cz"])
            with self.assertRaises(ValueError):
                api.verify_note(view, "ax", "cz")

    def test_limits_required_and_no_remote_server(self):
        with self.assertRaises(ValueError):
            api.configure(self.backend, context_size=0, max_output_tokens=10,
                          timeout_seconds=10)
        for endpoint in ["https://example.org", "http://127.0.0.1@evil",
                         "http://anywhere", "http://127.0.0.1:8000/path"]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                api.LlamaServer(endpoint, metadata={})

    def test_llama_rejects_truncation_and_prompt_drift(self):
        server = object.__new__(api.LlamaServer)
        base = {"content": "ignored", "tokens_predicted": 1,
                "tokens_evaluated": 2, "truncated": False, "timings": {}}
        request = {"prompt_ids": [1, 2], "seed": 3, "max_output_tokens": 4,
                   "prompt_tokens": 2, "sampling": {"temperature": 0.0}}
        for override in [{"truncated": True}, {"tokens_evaluated": 1},
                         {"tokens_predicted": 5}]:
            with self.subTest(override=override), patch.object(
                    server, "_post", return_value=base | override):
                with self.assertRaises(RuntimeError):
                    server.complete(request, 1)
        with patch.object(server, "_post", return_value=base) as post:
            self.assertEqual(server.complete(request, 1)["text"], "ignored")
            payload = post.call_args.args[1]
            self.assertIs(payload["cache_prompt"], False)
            self.assertEqual(payload["prompt"], [1, 2])


if __name__ == "__main__":
    unittest.main()
