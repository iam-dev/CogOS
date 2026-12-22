"""Public instructions and the scripted development backend."""

import json

ARITHMETIC = (
    "Expressions are integers, A, B, or arrays with an operation followed by operands. "
    "Operations: abs, add, div, max, min, mod, mul, pow, sub. "
    "abs is unary; all others are binary. div rounds down, mod needs a positive divisor, "
    "pow takes exponents 0 through 8. Use signed 64-bit integers, at most 128 nodes and depth 16."
)
INTRO = "Discover how this unknown deterministic machine maps two inputs from 0 through 6 to an output from 0 through 6."
TOOLS = (
    'Return exactly one JSON object. Request {"probe":[A,B]} using a pair in available_inputs '
    'only when probes_left is positive, {"calculate":{"tree":expression,"A":integer,"B":integer}} '
    'for arithmetic, or {"finish":true} to proceed to predictions.'
)
FINAL = (
    'Return one JSON object. First write hypothesis, a brief explanation of the mapping. '
    'Then write rule, the corresponding expression tree. Encode operations as JSON arrays. '
    'For example, the absolute difference of A and B is ["abs",["sub","A","B"]], '
    'which evaluates to 3 when A=2 and B=5. '
    'Finally write predictions, one integer from 0 through 6 per test input, in the given order.'
)


def machine_view(note=None, restored=None):
    view = {"instructions": INTRO, "arithmetic": ARITHMETIC}
    if note is not None:
        view["note"] = note
    if restored is not None:
        view["restored_state"] = restored
    return view


def fixture_response(view, seed):
    """Scripted wiring check using exclusively the same public view as a model."""
    from .world import evaluate
    if "catalog" in view:
        return json.dumps(["A", "C"] if view["evidence"]["observations"] else ["C"])
    rows = view.get("observations", []) or view.get("restored_state", {}).get("observations", [])
    outputs = {(a, b): c for a, b, c in rows}
    if "test_inputs" not in view:
        if not view["history"]:
            return '{"calculate":{"tree":["add",1,2],"A":0,"B":0}}'
        for point in [(0, 0), (1, 0), (0, 1), (1, 1)]:
            if view["probes_left"] and point not in outputs:
                return json.dumps({"probe": point})
        return '{"finish":true}'
    tree = view.get("restored_state", {}).get("rule")
    if tree is None and all(p in outputs for p in [(0, 0), (1, 0), (0, 1)]):
        c = outputs[(0, 0)]
        a, b = (outputs[(1, 0)] - c) % 7, (outputs[(0, 1)] - c) % 7
        linear = ["add", c, ["add", ["mul", a, "A"], ["mul", b, "B"]]]
        d = (outputs.get((1, 1), c + a + b) - c - a - b) % 7
        tree = ["mod", ["add", linear, ["mul", d, ["mul", "A", "B"]]], 7]
    tree = 0 if tree is None else tree
    return json.dumps({"hypothesis": "Scripted arithmetic check.", "rule": tree,
                       "predictions": [evaluate(tree, a, b) for a, b in view["test_inputs"]]})
