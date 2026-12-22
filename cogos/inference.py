"""Stateless, local llama.cpp inference and matched transfer-note formatting."""

import hashlib
import http.client
import json
import math
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import decoding


SYSTEM = ("You are investigating a simulated machine. Follow the instructions in the "
          "user's JSON request. Return only the requested response.")
PADDING = " ."
SAMPLING = {"top_k": 40, "top_p": 0.95, "min_p": 0.05, "repeat_penalty": 1.0,
            "presence_penalty": 0.0, "frequency_penalty": 0.0}


class ContextLimitExceeded(ValueError):
    """The formatted prompt and its requested output cannot fit in one slot."""


def serialize(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _messages(view):
    # Escape model delimiter openers in user-controlled text inside the JSON.
    data = serialize(view).replace("<", r"\u003c").replace(">", r"\u003e")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": data}]


def _positive_number(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


class FixtureBackend:
    """An explicitly scripted double. Only the provided view and seed reach it."""

    def __init__(self, responder=None):
        self.responder = responder
        template = "SYSTEM\n{system}\nUSER\n{user}\nASSISTANT\n"
        self.metadata = {
            "backend": "scripted fixture", "model_sha256": _sha("fixture-v1"),
            "chat_template": template, "llama_cpp_build": "fixture",
            "quantization": "fixture", "cpu": "fixture", "gpu": "none",
            "threads": 1, "gpu_layers": 0,
        }

    def format_chat(self, messages):
        return self.metadata["chat_template"].format(
            system=messages[0]["content"], user=messages[1]["content"])

    def tokenize(self, text, *, formatted=False):
        pieces = re.findall(r" ?\w+| ?[^\w\s]|\s", text)
        return [int(_sha(piece)[:8], 16) for piece in pieces]

    def complete(self, request, timeout):
        if self.responder is None:
            raise RuntimeError("fixture requires an explicit responder")
        text = self.responder(json.loads(request["view_json"]), request["seed"])
        if not isinstance(text, str):
            raise TypeError("fixture responder must return text")
        tokens = len(self.tokenize(text))
        if tokens > request["max_output_tokens"]:
            raise ValueError("fixture responder exceeded the reserved output budget")
        return {"text": text, "output_tokens": tokens, "timings": {},
                "stop_type": "fixture"}


class LlamaServer:
    """Talk to a single frozen local server. No redirects, proxies, or remote hosts."""

    def __init__(self, endpoint, *, metadata):
        url = urlsplit(endpoint)
        if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1"}
                or url.username is not None or url.password is not None
                or url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("expected an HTTP loopback endpoint with no path")
        self.host = url.hostname
        self.port = url.port or 80
        required = {"model_sha256", "llama_cpp_build", "quantization", "cpu", "gpu",
                    "backend", "threads", "gpu_layers"}
        if required - metadata.keys():
            raise ValueError(f"missing model metadata: {sorted(required - metadata.keys())}")
        if not re.fullmatch(r"[a-f0-9]{64}", metadata["model_sha256"]):
            raise ValueError("invalid model SHA-256")
        props = self._call("GET", "/props", None, 10)
        if props.get("total_slots") != 1 or not props.get("chat_template"):
            raise ValueError("expected one slot and a loaded chat template")
        self.max_context = props["default_generation_settings"]["n_ctx"]
        self.metadata = {**metadata, "chat_template": props["chat_template"],
                         "server_build": props.get("build_info"),
                         "server_defaults": props["default_generation_settings"],
                         "server_model": props.get("model_alias"),
                         "server_quantization": props.get("model_ftype")}

    def _call(self, method, path, payload, timeout):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        body = None if payload is None else serialize(payload).encode("utf-8")
        try:
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
            res = conn.getresponse()
            data = res.read(16 * 1024 * 1024 + 1)
            if res.status != 200:
                raise RuntimeError(f"llama-server {path} returned {res.status}: {data[:512]!r}")
            if len(data) > 16 * 1024 * 1024:
                raise RuntimeError("unexpectedly large backend response")
            return json.loads(data)
        finally:
            conn.close()

    def _post(self, path, payload, timeout=15):
        return self._call("POST", path, payload, timeout)

    def format_chat(self, messages):
        return self._post("/apply-template", {"messages": messages,
                                               "add_generation_prompt": True})["prompt"]

    def tokenize(self, text, *, formatted=False):
        return self._post("/tokenize", {"content": text, "add_special": formatted,
                                        "parse_special": formatted})["tokens"]

    def complete(self, request, timeout):
        payload = {"prompt": request["prompt_ids"], "n_predict": request["max_output_tokens"],
                   "seed": request["seed"], "cache_prompt": False, "stream": False,
                   **request["sampling"]}
        if request.get("grammar") is not None:
            payload["grammar"] = request["grammar"]
        result = self._post("/completion", payload, timeout)
        if (result.get("truncated") is not False
                or result.get("tokens_evaluated") != request["prompt_tokens"]):
            raise RuntimeError("backend truncated the prompt or changed the input token count")
        output = result["tokens_predicted"]
        if type(output) is not int or not 0 <= output <= request["max_output_tokens"]:
            raise RuntimeError("backend exceeded or misreported the output reservation")
        return {"text": result["content"], "output_tokens": output,
                "timings": result.get("timings", {}), "stop_type": result.get("stop_type"),
                "generation_settings": result.get("generation_settings", {})}


@dataclass(frozen=True)
class _Adapter:
    backend: object
    context_size: int
    max_output_tokens: int
    timeout_seconds: float
    temperature: float


_active = None
_note_bank = None


def configure(backend, *, context_size, max_output_tokens, timeout_seconds, temperature=0.0):
    global _active, _note_bank
    if not (type(context_size) is int and type(max_output_tokens) is int
            and 0 < max_output_tokens < context_size):
        raise ValueError("positive context and output limits are required")
    if context_size > getattr(backend, "max_context", context_size):
        raise ValueError("configured context exceeds server slot capacity")
    if not _positive_number(timeout_seconds):
        raise ValueError("positive finite watchdog required")
    if type(temperature) not in (int, float) or not math.isfinite(temperature) or temperature < 0:
        raise ValueError("invalid temperature")
    _active = _Adapter(backend, context_size, max_output_tokens, timeout_seconds, temperature)
    _note_bank = None


def _adapter():
    if _active is None:
        raise RuntimeError("configure a frozen adapter before inference")
    return _active


def adapter_manifest():
    a = _adapter()
    return json.loads(serialize({
        **a.backend.metadata, "context_size": a.context_size, "max_output_tokens": a.max_output_tokens,
        "timeout_seconds": a.timeout_seconds, "sampling": {**SAMPLING, "temperature": a.temperature},
        "template_sha256": _sha(a.backend.metadata["chat_template"]),
        "request_formatter_sha256": _sha(serialize(_messages({"sentinel": "<>"}))),
        "response_grammars_sha256": _sha(serialize(decoding.protocol_grammars())),
        "system": SYSTEM, "padding": PADDING}))


def token_count(text):
    if not isinstance(text, str):
        raise TypeError("token_count requires text")
    return len(_adapter().backend.tokenize(text))


def _formatted(view):
    a = _adapter()
    prompt = a.backend.format_chat(_messages(view))
    return prompt, a.backend.tokenize(prompt, formatted=True)


def format_request(view, seed, *, max_output_tokens=None, restored_state=None):
    a = _adapter()
    if not isinstance(view, dict):
        raise TypeError("expected a model-visible view")
    if type(seed) is not int or not 0 <= seed < 2**32 - 1:
        raise ValueError("model seed must be in [0, 4294967294]")
    limit = a.max_output_tokens if max_output_tokens is None else max_output_tokens
    if type(limit) is not int or not 0 < limit <= a.max_output_tokens:
        raise ValueError("requested output exceeds configured reservation")
    prompt, ids = _formatted(view)
    if len(ids) + limit > a.context_size:
        raise ContextLimitExceeded("formatted prompt and output reservation exceed context")
    return {"grammar": decoding.grammar_for(view), "prompt": prompt, "prompt_ids": ids, "prompt_sha256": _sha(prompt),
            "view_json": serialize(view), "prompt_tokens": len(ids),
            "restored_tokens": 0 if restored_state is None else token_count(serialize(restored_state)),
            "seed": seed, "max_output_tokens": limit, "sampling": {**SAMPLING, "temperature": a.temperature}}


def infer(request, *, timeout_seconds=None):
    a = _adapter()
    timeout = a.timeout_seconds if timeout_seconds is None else timeout_seconds
    if not _positive_number(timeout) or timeout > a.timeout_seconds:
        raise ValueError("invalid dispatch timeout")
    start = time.monotonic()
    result = a.backend.complete(request, timeout)
    elapsed = time.monotonic() - start
    if elapsed > timeout:
        raise TimeoutError("inference watchdog expired")
    return {**result, "input_tokens": request["prompt_tokens"],
            "restored_tokens": request["restored_tokens"], "elapsed_seconds": elapsed,
            "prompt_sha256": request["prompt_sha256"]}


def _all_notes():
    from .arms import all_notes
    return all_notes()


def verify_note(view, note, reference):
    """Compare two complete formatted inputs with all other bytes held fixed."""
    if note != reference and (len(_formatted(dict(view, note=note))[1])
                              != len(_formatted(dict(view, note=reference))[1])):
        raise ValueError("formatted transfer-note token lengths differ")


def verify_notes(view, notes):
    lengths = {len(_formatted(dict(view, note=note))[1]) for note in notes.values()}
    if len(lengths) != 1 or len({token_count(s) for s in notes.values()}) != 1:
        raise ValueError("transfer notes are not token matched")


def prepare_notes(view, seed=0):
    """Freeze a single padded bank and verify its boundaries in the supplied base.

    A shared trailing neutral punctuation mark prevents a merge at the closing
    JSON quote from depending on which tactic appeared last.
    """
    global _note_bank
    if "note" not in view:
        raise ValueError("transfer prompt must have a note")
    if _note_bank is not None:
        verify_notes(view, _note_bank)
        return _note_bank.copy()
    notes = tuple(_all_notes())
    for prefix in ("", " . "):
        bases = {note: prefix + note + PADDING for note in notes}
        initial = {note: token_count(base) for note, base in bases.items()}
        for extra in range(4):
            goal = max(initial.values()) + extra
            matched = {}
            for note, base in bases.items():
                for unit in (PADDING, "·"):
                    # First try one added token per unit, then locate the
                    # count for tokenizers that split or merge padding.
                    target = goal - initial[note]
                    low, high, repeats = 0, min(4096, 4 * target + 8), target
                    while low <= high:
                        candidate = base + unit * repeats
                        delta = goal - token_count(candidate)
                        if delta == 0:
                            matched[note] = candidate
                            break
                        if delta > 0:
                            low = repeats + 1
                        else:
                            high = repeats - 1
                        repeats = (low + high) // 2
                    if note in matched:
                        break
                if note not in matched:
                    break
            if len(matched) == len(notes):
                try:
                    verify_notes(view, matched)
                except ValueError:
                    continue
                _note_bank = matched.copy()
                return matched
    raise ValueError("unable to freeze common note and formatted prompt lengths")
