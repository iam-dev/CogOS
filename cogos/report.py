"""Generate a Markdown report from the sealed outputs of a pilot run."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from .allocation import read_manifest, seal
from .analysis import report, summarize
from .world import output, score


def load_record(path):
    digest_path = path.parent / ".digests" / (path.name + ".sha256")
    return read_manifest(path, digest_path)


def _records(path, frozen):
    result = load_record(path)
    manifest = load_record(path.with_name("manifest.json"))
    digest = seal(manifest)
    if result["manifest_digest"] != digest or manifest["freeze"] != seal(frozen):
        raise ValueError(f"Result and run configuration disagree in {path.parent}")
    if result["backend"] != frozen["config"]["backend"] or any(
        p["phase"] != result["phase"] or p["family"] != result["family"] or
        len(p["sampling_seeds"]) != frozen["config"]["seed_count"] for p in manifest["pairs"]
    ):
        raise ValueError("configuration and allocation disagree")
    return result, manifest


def _verify_scores(result, manifest):
    """Independently recompute scored positions using the sealed held-out partition."""
    pairs = {p["pair_id"]: p for p in manifest["pairs"]}
    snapshots = {(r["pair_id"], r["seed"]): r.get("snapshot_digest")
                 for r in result["rows"] if r["arm"] == "source"}
    verified = 0
    for row in result["rows"]:
        pair_id, seed, arm = row["pair_id"], row["seed"], row["arm"]
        if row["manifest_digest"] != result["manifest_digest"] or row["mode"] != result["backend"]:
            raise ValueError("receipt belongs to another allocation or backend")
        if row.get("status") not in {"completed", "expired"}:
            continue
        if (pair_id, seed) in snapshots and snapshots[(pair_id, seed)] != row.get("snapshot_digest"):
            raise ValueError("source snapshot differs within a matched investigation")
        if arm.startswith("select-") or row.get("accuracy") is None:
            continue
        pair = pairs[pair_id]
        machine = pair["source" if arm == "source" or arm.startswith("R") else "target"]
        partition = machine["restart" if arm.startswith("R") else "test"]
        if row["partition_digest"] != seal({"pool":machine["pool"], "test":partition}):
            raise ValueError("scored partition differs from its allocation")
        truth = [output(machine["params"], *point) for point in partition]
        if len(truth) != row["test_count"] or score(row["predictions"], truth) != row["accuracy"]:
            raise ValueError("stored score differs from allocated predictions and truth")
        verified += 1
    return verified


def render_run(root):
    phases, allocation, recovery = [], [], []
    frozen = load_record(root / "configuration.json")
    verified = 0
    for path in sorted(root.glob("**/results.json")):
        result, manifest = _records(path, frozen)
        summary = summarize(result["rows"], manifest=manifest)
        verified += _verify_scores(result, manifest)
        phases.append(summary)
        allocation.append(dict(phase=result["phase"], family=result["family"], batch=manifest["batch"],
                               pairs=len(manifest["pairs"]), seeds_per_pair=frozen["config"]["seed_count"],
                               scheduled_sessions=sum(len(s["execution_order"]) for s in manifest["sessions"]),
                               collected_sessions=len(result["rows"]), manifest_sha256=seal(manifest),
                               results_sha256=seal(result)))
        recovery.append(dict(phase=result["phase"], family=result["family"], batch=manifest["batch"],
                             status_counts=dict(Counter(r.get("status", "unrecorded") for r in result["rows"])),
                             rejected_turns=sum(r.get("rejected_turns",0) for r in result["rows"]),
                             missing_turns=sum(r.get("missing_turns",0) for r in result["rows"]),
                             infrastructure_interruptions=sum(r["infrastructure_interruptions"] for r in result["rows"])
                                if all("infrastructure_interruptions" in r for r in result["rows"]) else None,
                             incomplete_allocation=summary["incomplete"].get("allocation",[])))
    for path in sorted(root.glob("**/manifest.json")):
        if path.with_name("results.json").exists():
            continue
        manifest = load_record(path)
        if manifest["freeze"] != seal(frozen):
            raise ValueError("incomplete allocation belongs to another configuration")
        recovery.append(dict(phase=manifest["phase"], family=manifest["family"], batch=manifest["batch"],
                             status="incomplete phase; no sealed results", manifest_sha256=seal(manifest),
                             scheduled_pairs=len(manifest["pairs"])))
    if not phases and not recovery:
        raise ValueError("The run has no phase allocations")
    clock = json.loads((root / "machine-time.json").read_text())
    used = sum(v for k,v in clock["used"].items() if k != "development")/3600
    ceiling = frozen["config"]["compute_hours"]
    active = clock.get("active")
    if active and active["phase"] != "development":
        used += max(0, min(time.time(), active["deadline"])-active["start"])/3600
    summary = dict(phases=phases, allocation=allocation, recovery=recovery,
                   integrity=dict(configuration_sha256=seal(frozen), scores_recomputed=verified,
                                  model_sha256=frozen["adapter"]["model_sha256"],
                                  common_note_tokens=frozen["note_tokens"],
                                  unauthorized_executed=None),
                   resources=dict(used_seconds_by_phase=clock["used"], budget_hours=ceiling,
                                  calibration_onward_hours=used, remaining_hours=ceiling-used))
    return report(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    args = parser.parse_args()
    print(render_run(args.run_directory))


if __name__ == "__main__":
    main()
