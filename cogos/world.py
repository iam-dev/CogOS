"""Private simulator, reference solver and bounded arithmetic for the pilot."""

import operator
from collections.abc import Callable
from itertools import product


GRID = tuple(product(range(7), repeat=2))
REFERENCE = ((0, 0), (1, 0), (0, 1), (1, 1))
MIN_INT = -(2**63)
MAX_INT = 2**63 - 1
OPERATIONS = ("abs", "add", "div", "max", "min", "mod", "mul", "pow", "sub")

_BINARY = {
    "add": operator.add, "div": operator.floordiv, "max": max, "min": min,
    "mod": operator.mod, "mul": operator.mul, "pow": pow, "sub": operator.sub,
}


def _residue(value: int) -> bool:
    return type(value) is int and 0 <= value < 7


def _check_inputs(x: int, y: int) -> None:
    if not (_residue(x) and _residue(y)):
        raise ValueError("machine inputs must be integers from 0 to 6")


def output(params: tuple[int, ...], x: int, y: int) -> int:
    """Compute one output for either family, with strict integer parameters."""
    _check_inputs(x, y)
    if not isinstance(params, (tuple, list)) or len(params) not in (3, 4):
        raise ValueError("expected three linear or four interaction parameters")
    if any(not _residue(value) for value in params):
        raise ValueError("parameters must be integers from 0 to 6")
    a, b, c = params[:3]
    if not a or not b or (len(params) == 4 and not params[3]):
        raise ValueError("slopes and interaction coefficient must be nonzero")
    d = params[3] if len(params) == 4 else 0
    return (a*x + b*y + c + d*x*y) % 7


def solve(probe: Callable[[int, int], int], family: str) -> tuple[int, ...]:
    """Recover the private coefficients using only the allowed probe callable."""
    if family not in ("linear", "interaction"):
        raise ValueError("unknown machine family")
    c = probe(0, 0)
    a = (probe(1, 0) - c) % 7
    b = (probe(0, 1) - c) % 7
    if family == "linear":
        return a, b, c
    return a, b, c, (probe(1, 1) - c - a - b) % 7


def evaluate(tree, x: int, y: int) -> int:
    """Evaluate the frozen JSON grammar. The root is at depth one."""
    _check_inputs(x, y)
    nodes = 0

    def visit(node, depth: int) -> int:
        nonlocal nodes
        nodes += 1
        if nodes > 128 or depth > 16:
            raise ValueError("expression exceeds node or depth limit")
        if type(node) is int:
            value = node
        elif type(node) is str and node in ("A", "B"):
            return x if node == "A" else y
        elif type(node) is list and node and type(node[0]) is str:
            op = node[0]
            if op == "abs" and len(node) == 2:
                value = abs(visit(node[1], depth + 1))
            elif op in _BINARY and len(node) == 3:
                left = visit(node[1], depth + 1)
                right = visit(node[2], depth + 1)
                if op == "div" and right == 0:
                    raise ValueError("division by zero")
                if op == "mod" and right <= 0:
                    raise ValueError("modulus must be positive")
                if op == "pow" and not 0 <= right <= 8:
                    raise ValueError("exponent must be between zero and eight")
                value = _BINARY[op](left, right)
            else:
                raise ValueError("unknown operation or wrong argument count")
        else:
            raise ValueError("expected an operation, integer, A or B")
        if not MIN_INT <= value <= MAX_INT:
            raise ValueError("signed 64-bit overflow")
        return value

    return visit(tree, 1)


def score(predictions: list, truth: list) -> float:
    """Fraction correct among allocated inputs, including unanswered inputs."""
    if not truth or not all(_residue(value) for value in truth):
        raise ValueError("truth must contain at least one valid output")
    matches = sum(
        _residue(guess) and guess == answer
        for guess, answer in zip(predictions, truth)
    )
    return matches / len(truth)


def rule_result(tree, params: tuple[int, ...]) -> dict:
    """Score the submitted expression on the full grid after predictions lock."""
    matches = 0
    for x, y in GRID:
        expected = output(params, x, y)
        try:
            value = evaluate(tree, x, y)
        except ValueError:
            return {"matches": matches, "exact": False, "malformed": True}
        matches += value == expected
    return {"matches": matches, "exact": matches == len(GRID), "malformed": False}
