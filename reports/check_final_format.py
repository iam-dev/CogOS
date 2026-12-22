"""Rescore the published final-format comparison. Run as python -m reports.check_final_format."""
import json
from pathlib import Path

from cogos.world import rule_result, score


def load(name):
    return json.loads(Path(__file__).with_name(name).read_text())


def read_answer(row):
    if "final_raw" in row:
        try:
            answer = json.loads(row["final_raw"])
        except json.JSONDecodeError:
            if "predictions" in row["final"]:
                raise ValueError("unparseable response has recorded predictions")
            return {}
        if list(answer) != ["hypothesis", "rule", "predictions"] or answer != row["final"]:
            raise ValueError("final fields or order differ from the raw response")
    else:
        answer = row["final"]
    if len(answer["predictions"]) != 10:
        raise ValueError("expected ten predictions per complete answer")
    return answer


def scores(data):
    targets = {row["pair_id"]: row for row in data["records"]}
    rows = [(row["arm"], row) for row in data["records"]]
    rows.extend(("replay", row) for row in data["reference_reading_replay"]["records"])
    by_condition = {}
    for arm, row in rows:
        target = targets[row["pair_id"]]
        a, b, c = target["coefficients"]
        expected = [(a * x + b * y + c) % 7 for x, y in target["test_inputs"]]
        answer = read_answer(row)
        correct = round(score(answer.get("predictions", []), expected) * len(expected))
        rule = rule_result(answer.get("rule"), target["coefficients"])
        if expected != row["expected"] or correct != row["correct"] or rule != row["rule_result"]:
            raise ValueError(f"saved score differs on {row['pair_id']} / {arm}")
        key = (row["pair_id"], row["seed"], arm)
        if key in by_condition:
            raise ValueError(f"duplicate result {key}")
        by_condition[key] = (correct, len(expected), bool(answer), rule["exact"])
    if len(targets) != 3 or len(by_condition) != 9:
        raise ValueError("expected three targets and nine answers")
    return by_condition


def compare_allocations(before, after):
    for original, revised in zip(before["records"], after["records"], strict=True):
        for field in ("pair_id", "seed", "arm", "coefficients", "test_inputs", "note_sha256"):
            if original[field] != revised[field]:
                raise ValueError(f"unmatched {field}")
    old_replays = before["reference_reading_replay"]["records"]
    new_replays = after["reference_reading_replay"]["records"]
    for original, revised in zip(old_replays, new_replays, strict=True):
        for field in ("pair_id", "seed", "observations", "expected"):
            if original[field] != revised[field]:
                raise ValueError(f"unmatched replay {field}")


def main():
    rerun = load("hypothesis-first-preflight.json")["models"]
    print("Model  Format             Arm      Correct  Complete  Exact trees")
    for size, data in rerun.items():
        baseline = load(data["baseline_file"])
        compare_allocations(baseline, data)
        for label, inputs in (("predictions-first", baseline), ("hypothesis-first", data)):
            results = scores(inputs)
            for arm in ("T1", "T3", "replay"):
                trials = [values for key, values in results.items() if key[2] == arm]
                if len(trials) != 3:
                    raise ValueError(f"expected three trials in {arm}")
                correct, total, complete, exact = map(sum, zip(*trials))
                print(f"{size:5}  {label:17}  {arm:6}  {correct:2}/{total}    {complete}/3       {exact}/3")


if __name__ == "__main__":
    main()
