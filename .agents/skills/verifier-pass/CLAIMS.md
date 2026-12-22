# What a passing check does not say

A check can pass and still say less than it seems to. This file is for steps 2, 4, 5 and 8 of [SKILL.md](SKILL.md). The ideas come from the threat model, soundness records and fault-planting tools of [Rattle](https://github.com/anthropics/rattle) (commit 3237c1496, read 2026-12-22), restated for Python projects. Nobody has measured how many faults they find in ours.

## Could a useless implementation pass?

Ask this of every check before counting it. Name the laziest wrong code (returns an empty list, returns its input, refuses everything, always answers the first class) and plant it, as a throwaway plugin (step 5) when it replaces a whole function. If the check passes, it does not test the rule.

These pass without testing anything:

| Looks like | Why it can pass on wrong code | Write instead |
| :--- | :--- | :--- |
| `assert all(ok(x) for x in result)` | True when `result` is empty | Also assert how many items came back |
| `for a, b in zip(got, want): assert a == b` | `zip` stops at the shorter list | `zip(got, want, strict=True)` |
| `assert not abs(a - b) > tol` | NaN compares false, so NaN passes | `assert abs(a - b) <= tol` |
| `if condition: assert ...` inside a property | Passes when no example meets the condition, with no warning | Count the examples that reach it, as below |
| `pytest.raises(Exception)` | A typo in the test raises too | The exact error and `match=`, with a valid twin, as below |
| A rule that holds for "every accepted file" | True of a gate that accepts nothing | One known good file that must be accepted |

Count how often a property reaches the cases the rule is about, and fail when one is never reached:

```python
from hypothesis import given, settings, strategies as st

reached = {"tie": 0, "one class": 0}


def first_highest(scores):
    return scores.index(max(scores))


@settings(derandomize=True)
@given(st.lists(st.integers(0, 3), min_size=1))
def check_first_highest(scores):
    reached["tie"] += scores.count(max(scores)) > 1
    reached["one class"] += len(scores) == 1
    got = first_highest(scores)
    assert all(s < scores[got] for s in scores[:got]) and all(s <= scores[got] for s in scores[got:])


def test_first_highest():
    reached.update(dict.fromkeys(reached, 0))
    check_first_highest()
    assert all(reached.values()), f"never reached: {[k for k, n in reached.items() if not n]}"
```

## Never pass by weakening the rule

When a check fails, the code is wrong, the rule is wrong, or the check is. Only the first is fixed without asking. Do not, to get a pass:

- raise a tolerance, or lower a threshold or a count;
- narrow a generator, add an `assume()`, or drop the example that failed;
- turn an equality into a bound, or an error into a warning;
- add a skip or an expected failure without the defect's ID.

If the rule itself is wrong, show the owner the old and the new sentence and the case that separates them: the rules are the owner's (step 1). If a rule cannot be shown to hold, report it as open. Before the report, read the pass's diff for these changes in tests, generators and constants.

## Refused for the right reason

A test that bad input is refused needs two things, or it shows nothing about the rule:

1. **The reason.** Match the error's type and the part of its message that names the rule. Input refused for another reason, such as a missing file, has not tested it.
2. **A valid twin.** The nearest input that must be accepted, differing in only the part that breaks the rule. It shows the refusal comes from that part.

```python
import pytest


def load_split(rows):
    if {r["session"] for r in rows["train"]} & {r["session"] for r in rows["test"]}:
        raise ValueError("session in both train and test")
    return rows


def test_shared_session_is_refused_and_its_twin_is_not():
    twin = {"train": [{"session": "A"}], "test": [{"session": "B"}]}
    assert load_split(twin) == twin
    with pytest.raises(ValueError, match="both train and test"):
        load_split({**twin, "test": [{"session": "A"}]})
```

"Could not tell" is a third answer, apart from accepted and refused. A timeout, a missing tool or a limit that was met must not be reported as either: give it its own exit code or status, and test that a smaller limit turns "accepted" into "could not tell", never into "refused".

## A guard that only some builds run

`python -O` and `PYTHONOPTIMIZE` remove every `assert`. For each `assert` outside the tests, ask what happens next if the condition is false. If the answer is a wrong result with no error, make it a raised exception. In this repository, the check in `evaluate` that predictions and labels line up was such an `assert` (W4 in `docs/verifier-pass/rules-2026-12-18.md`).

## A slow reference as the rule

When a fast or clever function has a rule that is hard to state as a property, write the plainest version that follows the definition, however slow, and require the two to agree on generated inputs. Keep it in the tests, share no helper with the code it checks, and have someone read it: it is now the rule. This suits non-maximum suppression, metrics, grouping, and code that exists in two languages. Every rewrite of the fast version is held to the same reference.

## Keep the plants

Planted bugs that are thrown away show the tests worked on one day. Commit `bugs.json` (for example as `tests/plants.json`), with `expect` set on every bug, and rerun it at each later pass, or on a schedule in CI:

- A bug that was caught and now survives means a guard has gone blind. Find the change that did it.
- `plant.py` exits 2 when `old` no longer occurs exactly once: the code moved. Find where the step lives now and update the entry. Do not delete it unless the code it weakened is gone, and then say so in the PR.
- State the number of bugs in the report. A shorter list needs a reason, or a run over almost nothing looks as good as a full one.

## The trust section of the report

Step 8 ends with these four lists. Write each entry so a reader could disagree with it, and write "none known" rather than leaving a list out.

| List | What goes in | Example |
| :--- | :--- | :--- |
| **Shown** | Each rule, in the words the owner confirmed, with how: proved, property-tested over which inputs, or tried on examples | "No capture session is in both splits: property-tested, lists of 0 to 50 sessions" |
| **Trusted** | What the result rests on and nothing here checked | The labels; ONNX Runtime; that the Lean model matches the Python; the test generators |
| **Not claimed** | What a reader might assume and should not | Speed; behaviour on a phone model that was not tested; anything from a build without the checks |
| **Known holes** | Every open defect and unread survivor, by ID, and what it could let through | "(ID), open: a cut download is reported as a bad model" |

Under **Trusted**, name each link between a model or proof and the code that runs, and say whether a test covers it. Under **Known holes**, say what the last review found. If every review so far found something, say that too: the next one probably will.
