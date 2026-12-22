"""Fresh inference workers and the private, non-model-facing scoring worker."""

import json
import sys


def configure(config):
    from . import inference
    from .pilot_protocol import fixture_response
    backend = (inference.FixtureBackend(fixture_response) if config["backend"] == "fixture"
               else inference.LlamaServer(config["endpoint"], metadata=config["metadata"]))
    inference.configure(backend, context_size=config["context_size"],
                        max_output_tokens=config["max_output_tokens"],
                        timeout_seconds=config["seconds"], temperature=config["temperature"])


def main():
    request = json.load(sys.stdin)
    if request["operation"] == "phase":
        from .pilot import run_phase
        result = run_phase(request["config"])
    elif request["operation"] == "inference":
        from . import inference
        configure(request["config"])
        view = request["view"]
        formatted = inference.format_request(view, request["seed"],
                                             restored_state=view.get("restored_state"))
        if formatted["prompt"] != request["prompt"]:
            raise ValueError("fresh worker formatting differs from the reserved prompt")
        from .pilot_deadline import remaining
        result = inference.infer(formatted, timeout_seconds=remaining(request["deadline"]))
    else:
        from .world import output, score, rule_result
        machine = request["machine"]
        params = machine["params"]
        if request["operation"] == "probe":
            point = request["point"]
            if point not in machine["pool"]:
                raise ValueError("probe outside permitted pool")
            result = output(params, *point)
        elif request["operation"] == "score":
            truth = [output(params, *point) for point in machine[request["partition"]]]
            result = {"accuracy": score(request["predictions"], truth),
                      "rule_result": rule_result(request["rule"], params)}
        else:
            raise ValueError("unknown worker operation")
    json.dump(result, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    main()
