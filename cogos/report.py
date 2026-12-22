"""Generate a Markdown report from the sealed outputs of a pilot run."""

import argparse
import json
from pathlib import Path

from .allocation import read_manifest, seal
from .analysis import report, summarize


def load_record(path):
    digest_path = path.parent / ".digests" / (path.name + ".sha256")
    return read_manifest(path, digest_path)


def render_run(root):
    phases = []
    allocation = []
    frozen = load_record(root / "configuration.json")
    for path in sorted(root.glob("**/results.json")):
        result = load_record(path)
        manifest = load_record(path.with_name("manifest.json"))
        if result["manifest_digest"] != seal(manifest) or manifest["freeze"] != seal(frozen):
            raise ValueError(f"Result and run configuration disagree in {path.parent}")
        phases.append(summarize(result["rows"]))
        allocation.append({"phase": result["phase"], "family": result["family"],
                           "manifest_sha256": result["manifest_digest"]})
    if not phases:
        raise ValueError("The run has no completed phases")
    clock = json.loads((root / "machine-time.json").read_text())
    return report({"phases": phases, "allocation": allocation,
                   "resources": {"used_seconds": clock["used"],
                                 "budget_hours": frozen["config"]["compute_hours"]}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    args = parser.parse_args()
    print(render_run(args.run_directory))


if __name__ == "__main__":
    main()
