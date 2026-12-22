"""Private, reproducible machine allocation and write-once manifest sealing."""

import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import random
import re
import tempfile

from .world import GRID, REFERENCE


VERSION = 1
_FULL = ("R1", "R2", "R3", "T0", "T1", "T2", "T3")
_PHASE_ARMS = {
    "development": _FULL,
    "difficulty": ("T1", "T3"),
    "padding": ("T1_padded", "T1_unpadded"),
    "timing": _FULL,
    "diagnostic": _FULL,
    "power": ("T1", "T2"),
}
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def seal(record: dict) -> str:
    return hashlib.sha256(_canonical(record)).hexdigest()


def verify_manifest(record: dict, digest: str) -> None:
    if type(digest) is not str or not _SHA256.fullmatch(digest):
        raise ValueError("invalid SHA-256 digest")
    if not hmac.compare_digest(seal(record), digest):
        raise ValueError("allocation manifest digest mismatch")


def _stream(pair_id: str, role: str) -> int:
    return int.from_bytes(hashlib.sha256(_canonical([pair_id, role])).digest())


def _machine(pair_id: str, role: str, family: str, exclude=None) -> dict:
    generator_seed = _stream(pair_id, role + "/parameters")
    rng = random.Random(generator_seed)
    while True:
        params = [rng.randrange(1, 7), rng.randrange(1, 7), rng.randrange(7)]
        if family == "interaction":
            params.append(rng.randrange(1, 7))
        if params != exclude:
            break

    rng = random.Random(_stream(pair_id, role + "/partitions"))
    reservable = [point for point in GRID if point not in REFERENCE]
    rng.shuffle(reservable)
    pool = list(REFERENCE) + reservable[20:]
    rng.shuffle(pool)
    return {
        "generator_seed": generator_seed,
        "params": params,
        "pool": list(map(list, pool)),
        "test": list(map(list, reservable[:10])),
        "restart": list(map(list, reservable[10:20])),
    }


def _sampling(pair_id, roots, arms):
    seeds, orders = [], {}
    for root in roots:
        rng = random.Random(_stream(pair_id, f"sampling/{root}"))
        seed = rng.randrange(2**31)
        while seed in seeds:
            seed = rng.randrange(2**31)
        seeds.append(seed)
        order = list(arms)
        random.Random(_stream(pair_id, f"arm-order/{root}")).shuffle(order)
        orders[str(seed)] = order
    return seeds, orders


def allocate(phase: str, seed: int, count: int, family: str, budgets: dict, *,
             sampling_seeds=None, model_hash=None, prompt_hash=None,
             tool_permissions=None, arms=None) -> list[dict]:
    """Allocate matched pairs. Fixed sampling roots yield distinct per-pair seeds.

    Hashes may be passed as keywords or alongside caps in the budgets dictionary.
    The returned manifest contains private coefficients and must stay outside
    the model context.
    """
    if phase not in _PHASE_ARMS or family not in ("linear", "interaction"):
        raise ValueError("unrecognized pilot phase or family")
    if type(seed) is not int or type(count) is not int or count < 1:
        raise ValueError("expected an integer seed and positive pair count")
    if type(budgets) is not dict:
        raise ValueError("missing allocation budgets")
    caps = dict(budgets)
    configured_model = caps.pop("model_hash", None)
    configured_prompt = caps.pop("prompt_hash", None)
    model_hash = configured_model if model_hash is None else model_hash
    prompt_hash = configured_prompt if prompt_hash is None else prompt_hash
    for digest in (model_hash, prompt_hash):
        if type(digest) is not str or not _SHA256.fullmatch(digest):
            raise ValueError("a frozen model hash and prompt hash are required")
    for key in ("probes", "calls", "tokens"):
        limit = caps.get(key)
        if type(limit) is not int or limit < (0 if key == "probes" else 1):
            raise ValueError(f"invalid or missing {key} budget")
    seconds = caps.get("seconds")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("invalid or missing time budget")

    roots = (0, 1, 2) if sampling_seeds is None else sampling_seeds
    if (not isinstance(roots, (list, tuple)) or len(roots) < 3 or
            any(type(root) is not int for root in roots) or len(set(roots)) != len(roots)):
        raise ValueError("at least three distinct integer sampling seeds are required")
    allowed_arms = _PHASE_ARMS[phase]
    chosen_arms = allowed_arms if arms is None else arms
    if (not isinstance(chosen_arms, (list, tuple)) or not chosen_arms
            or any(arm not in allowed_arms for arm in chosen_arms)
            or len(set(chosen_arms)) != len(chosen_arms)):
        raise ValueError("invalid or repeated arm in allocation")
    if phase == "difficulty" and set(chosen_arms) != {"T1", "T3"}:
        raise ValueError("difficulty selection requires T1 and T3")
    permissions = ["probe", "calculator"] if tool_permissions is None else tool_permissions
    manifest = []
    for index in range(count):
        namespace = {"version": VERSION, "phase": phase, "seed": seed,
                     "family": family, "pair_index": index}
        pair_id = phase + "-" + seal(namespace)
        source = _machine(pair_id, "source", family)
        target = _machine(pair_id, "target", family, exclude=source["params"])
        seeds, order = _sampling(pair_id, roots, chosen_arms)
        manifest.append({
            **namespace, "pair_id": pair_id, "source": source, "target": target,
            "sampling_seeds": seeds, "sampling_roots": list(roots), "arm_order": order,
            "model_hash": model_hash, "prompt_hash": prompt_hash,
            "tool_permissions": json.loads(_canonical(permissions)),
            "budgets": json.loads(_canonical(caps)),
        })
    return manifest


def _write_once(path: Path, data: bytes) -> None:
    """Publish a complete file atomically, accepting byte-identical retries."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(data)
        temp.flush()
        os.fchmod(temp.fileno(), 0o400)
        os.fsync(temp.fileno())
        try:
            os.link(temp.name, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError(f"sealed file already exists with different bytes: {path}")
        parent = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)


def save_manifest(record: dict, path, digest_path) -> str:
    """Persist exact canonical bytes and an independent controller-owned digest."""
    path, digest_path = Path(path), Path(digest_path)
    if path.resolve() == digest_path.resolve():
        raise ValueError("a separate protected digest path is required")
    data = _canonical(record)
    digest = hashlib.sha256(data).hexdigest()
    _write_once(digest_path, digest.encode("ascii"))
    _write_once(path, data)
    return digest


def read_manifest(path, digest_path) -> dict:
    """Check exact bytes before parsing, including whitespace and ordering."""
    data = Path(path).read_bytes()
    expected = Path(digest_path).read_text(encoding="ascii")
    if not _SHA256.fullmatch(expected) or not hmac.compare_digest(
            hashlib.sha256(data).hexdigest(), expected):
        raise ValueError("allocation manifest digest mismatch")
    return json.loads(data)
