"""Controller-owned source seals, restricted views and the frozen tactic catalog."""

import hashlib
import itertools
import json
import sqlite3
from contextlib import contextmanager
from copy import deepcopy
from types import MappingProxyType

from .allocation import seal


CATALOG = MappingProxyType({
    "A": "The output is an affine function of the two inputs, with no product term, and wraps modulo seven.",
    "B": "The output combines an offset, both linear terms and the product of the inputs with its own coefficient, all modulo seven.",
    "C": "Read the offset at (0,0), then subtract it from the outputs at (1,0) and (0,1) modulo seven to recover the two slopes.",
    "D": "At (1,1), subtract the offset and both slopes from the output modulo seven to recover the product coefficient.",
    "E": "Repeat the same input pair to check for measurement noise.",
    "F": "Fit a threshold by searching for an abrupt switch between two possible outputs.",
    "G": "Assume the larger input alone determines the output and vary the smaller one.",
    "H": "Test whether the output depends on the order of earlier trials.",
})
GENERIC_NOTE = "Proceed systematically. Keep track of your trials and check your results."
SELECTOR_INSTRUCTIONS = (
    "Select one to three distinct tactics from the catalog to help investigate another "
    "machine of the same kind. Return only a JSON array of their letter IDs."
)
VALIDATOR_VERSION = "catalog-selection-v1"
MAX_SELECTION_BYTES = 256
_RESTART_FIELDS = {
    "R1": ("observations",),
    "R2": ("observations", "hypothesis", "rule"),
    "R3": ("hypothesis", "rule"),
}
_ARTIFACT_FIELDS = ("predictions", "observations", "hypothesis", "rule")
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS source_predictions (
        run TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL, digest TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS source_manifests (
        run TEXT PRIMARY KEY NOT NULL REFERENCES source_predictions(run),
        observations BLOB NOT NULL, hypothesis BLOB NOT NULL, rule BLOB NOT NULL,
        manifest BLOB NOT NULL, digest TEXT NOT NULL
    )""",
)


def _bytes(value):
    """The persisted JSON byte representation, also used to verify retrieved data."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _hash(payload):
    return hashlib.sha256(payload).hexdigest()


@contextmanager
def _store(db, write):
    own = not isinstance(db, sqlite3.Connection)
    connection = sqlite3.connect(db) if own else db
    try:
        # A seal must be durably committed before it is returned to the runner.
        if connection.in_transaction:
            raise ValueError("Source seals require a separate transaction")
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            if write:
                for ddl in _SCHEMA:
                    connection.execute(ddl)
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
    finally:
        if own:
            connection.close()


def seal_predictions(db, run: str, predictions: list) -> str:
    """Commit the exact source prediction artifact before accepting conclusions."""
    if not isinstance(run, str) or not run or not isinstance(predictions, list):
        raise ValueError("Expected a source run ID and prediction list")
    payload = _bytes(predictions)
    digest = _hash(payload)
    with _store(db, True) as conn:
        conn.execute(
            "INSERT INTO source_predictions (run,payload,digest) VALUES (?,?,?) "
            "ON CONFLICT(run) DO NOTHING", (run, payload, digest),
        )
        stored = conn.execute(
            "SELECT payload,digest FROM source_predictions WHERE run=?", (run,),
        ).fetchone()
        if tuple(stored) != (payload, digest):
            raise ValueError("The committed source predictions differ")
    return digest


def _manifest(run, hashes):
    return {"version": 1, "run": run, "hashes": hashes}


def seal_source(db, run: str, observations: list, hypothesis: str, rule) -> dict:
    """Commit a manifest covering all four artifacts, preserving hypothesis bytes."""
    if not isinstance(observations, list) or not isinstance(hypothesis, str):
        raise ValueError("Expected an ordered observation list and a verbatim hypothesis")
    for row in observations:
        if (not isinstance(row, (list, tuple)) or len(row) != 3
                or any(type(v) is not int or v not in range(7) for v in row)):
            raise ValueError("Each observation must contain only A, B and output in 0–6")
    obs, prose, tree = _bytes(observations), hypothesis.encode("utf-8"), _bytes(rule)
    with _store(db, True) as conn:
        predictions = conn.execute(
            "SELECT payload,digest FROM source_predictions WHERE run=?", (run,),
        ).fetchone()
        if predictions is None or _hash(predictions[0]) != predictions[1]:
            raise ValueError("Missing or corrupt committed source predictions")
        manifest = _manifest(run, {
            "predictions": predictions[1], "observations": _hash(obs),
            "hypothesis": _hash(prose), "rule": _hash(tree),
        })
        digest = seal(manifest)
        conn.execute(
            "INSERT INTO source_manifests (run,observations,hypothesis,rule,manifest,digest) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(run) DO NOTHING",
            (run, obs, prose, tree, _bytes(manifest), digest),
        )
        snapshot = _read(conn, run)
        if snapshot["digest"] != digest:
            raise ValueError("The committed source manifest differs")
    return snapshot


def _read(conn, run):
    row = conn.execute(
        """SELECT p.payload,m.observations,m.hypothesis,m.rule,m.manifest,m.digest,p.digest
           FROM source_predictions p JOIN source_manifests m ON p.run=m.run
           WHERE p.run=?""", (run,),
    ).fetchone()
    if row is None:
        raise ValueError("The pre-catalog source manifest has not been committed")
    blobs = dict(zip(_ARTIFACT_FIELDS, tuple(row)[:4]))
    hashes = {k: _hash(v) for k, v in blobs.items()}
    manifest = _manifest(run, hashes)
    if row[6] != hashes["predictions"] or _bytes(manifest) != row[4] or seal(manifest) != row[5]:
        raise ValueError("Source snapshot integrity check failed")
    return {
        "manifest": manifest, "digest": row[5],
        **{k: v.decode("utf-8") if k == "hypothesis" else json.loads(v)
           for k, v in blobs.items()},
    }


def load_source(db, run: str, expected_digest: str | None = None) -> dict:
    """Verify all stored bytes and optionally check the sealed run's external anchor."""
    with _store(db, False) as conn:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='source_manifests' AND type='table'"
        ).fetchone():
            raise ValueError("The pre-catalog source manifest has not been committed")
        snapshot = _read(conn, run)
    if expected_digest is not None and snapshot["digest"] != expected_digest:
        raise ValueError("Source snapshot does not match the run's manifest digest")
    return snapshot


def _verify(snapshot):
    try:
        manifest = snapshot["manifest"]
        artifacts = {
            k: snapshot[k].encode("utf-8") if k == "hypothesis" else _bytes(snapshot[k])
            for k in _ARTIFACT_FIELDS
        }
        expected = _manifest(manifest["run"], {k: _hash(v) for k, v in artifacts.items()})
        if manifest != expected or seal(expected) != snapshot["digest"]:
            raise ValueError("Source snapshot integrity check failed")
    except (AttributeError, KeyError, TypeError) as err:
        raise ValueError("Incomplete or corrupt sealed source snapshot") from err


def restart_view(snapshot: dict, arm: str) -> dict:
    _verify(snapshot)
    if arm not in _RESTART_FIELDS:
        raise ValueError("Unknown restart arm")
    return {k: deepcopy(snapshot[k]) for k in _RESTART_FIELDS[arm]}


def selector_view(snapshot: dict, arm: str) -> dict:
    _verify(snapshot)
    if arm == "T0":
        evidence = {"observations": [], "hypothesis": "", "rule": None}
    elif arm == "T2":
        evidence = {k: deepcopy(snapshot[k]) for k in _RESTART_FIELDS["R2"]}
    else:
        raise ValueError("Unknown selector arm")
    return {"instructions": SELECTOR_INSTRUCTIONS, "catalog": dict(CATALOG), "evidence": evidence}


def expert_ids(family: str) -> list[str]:
    if family == "linear":
        return ["A", "C"]
    if family == "interaction":
        return ["B", "C", "D"]
    raise ValueError("Unknown family")


def _validate_ids(ids):
    if not isinstance(ids, list):
        raise ValueError("expected_array")
    if not 1 <= len(ids) <= 3:
        raise ValueError("selection_size")
    if any(type(i) is not str or i not in CATALOG for i in ids):
        raise ValueError("unknown_id")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate_id")
    return sorted(ids)


def render(ids: list[str]) -> str:
    return " ".join(CATALOG[i] for i in _validate_ids(ids))


def all_notes() -> tuple[str, ...]:
    return (GENERIC_NOTE,) + tuple(
        render(list(ids))
        for size in (1, 2, 3) for ids in itertools.combinations(CATALOG, size)
    )


def validate_selection(raw: str) -> dict:
    """Return a controller-only receipt. Only the rendered note goes to the target."""
    ids = []
    reason = None
    try:
        if not isinstance(raw, str):
            raise ValueError("expected_json_text")
        if len(raw.encode("utf-8")) > MAX_SELECTION_BYTES:
            raise ValueError("output_too_long")
        ids = _validate_ids(json.loads(raw))
    except (json.JSONDecodeError, UnicodeEncodeError):
        reason = "malformed_json"
    except ValueError as err:
        reason = str(err)
    note = render(ids) if ids else GENERIC_NOTE
    return {
        "raw": raw, "ids": ids, "note": note, "note_hash": _hash(note.encode("utf-8")),
        "fallback": reason is not None, "reason": reason, "validator_version": VALIDATOR_VERSION,
    }


def selection_quality(ids: list[str], family: str) -> dict:
    relevant = set(expert_ids(family))
    selected = set(_validate_ids(ids)) if ids else set()
    correct = len(relevant & selected)
    # Both family IDs together assert incompatible identifications.
    labels = {"A", "B"}
    return {
        "exact_match": selected == relevant,
        "correct_family": selected & labels == relevant & labels,
        "precision": correct / len(selected) if selected else 0.0,
        "recall": correct / len(relevant),
    }
