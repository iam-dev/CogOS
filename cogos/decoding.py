"""Public response grammars for llama.cpp's constrained sampler (GBNF).

These fix the wire format independently of the machine, evidence and arm.
Arithmetic values and permitted actions are checked separately by the controller.
"""

import json
from itertools import permutations


# JSON literals in GBNF need two levels of quoting. Keep the recursive
# expression common to both the calculator and the final machine rule.
_ARITHMETIC = r'''
expr ::= integer | "\"A\"" | "\"B\"" | "[\"abs\"," expr "]" | "[" binary "," expr "," expr "]"
binary ::= "\"add\"" | "\"div\"" | "\"max\"" | "\"min\"" | "\"mod\"" | "\"mul\"" | "\"pow\"" | "\"sub\""
integer ::= "-"? ("0" | [1-9] [0-9]{0,18})
'''
_ACTION = r'''root ::= "{\"finish\":true}" | "{\"probe\":[" [0-6] "," [0-6] "]}" | "{\"calculate\":{\"tree\":" expr ",\"A\":" [0-6] ",\"B\":" [0-6] "}}"
''' + _ARITHMETIC

# Every ordered valid ID selection is legal. No ranking or family relevance
# set is embedded. The independent validator still handles incomplete output.
_SELECTION = "root ::= " + " | ".join(
    json.dumps(json.dumps(ids, separators=(",", ":")))
    for size in (1, 2, 3) for ids in permutations("ABCDEFGH", size)
) + "\n"

# Unicode is emitted literally. Short JSON escapes cover quotes and control characters.
# Limit the space devoted to prose before generation reaches the rule.
_HYPOTHESIS = r'''
hypothesis ::= "\"" char{1,160} "\""
char ::= [^"\\\x00-\x1F] | "\\" ["\\/bfnrt]
'''


def prediction_grammar(count):
    if type(count) is not int or count < 1:
        raise ValueError("prediction request must contain at least one test input")
    predictions = ' "," '.join(["[0-6]"] * count)
    return (r'root ::= "{\"predictions\":[" ' + predictions +
            r' "],\"hypothesis\":" hypothesis ",\"rule\":" expr "}"'
            + "\n" + _HYPOTHESIS + _ARITHMETIC)


def grammar_for(view):
    if "catalog" in view:
        return _SELECTION
    if "test_inputs" in view:
        return prediction_grammar(len(view["test_inputs"]))
    if "probes_left" in view:
        return _ACTION
    return None


def protocol_grammars():
    """Exact syntax for the frozen ten-input protocol, included in the manifest."""
    return {"action": _ACTION, "prediction": prediction_grammar(10), "selection": _SELECTION}
