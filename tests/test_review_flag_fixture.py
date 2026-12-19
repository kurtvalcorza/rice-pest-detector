"""The PC's review flag against the shared golden fixture (R22).

app/test/fixtures/review_flag_cases.json lists counted scores, a review_below and the expected
reasons, written from the README's statement of the rule ("Review flags"), not from either
implementation. This test checks tools/kaggle_driver.review_reason against it;
app/test/review_flag_parity_test.dart checks the app's countPhoto against the same file, so the
phone and the PC flag the same photos.
"""

import json
from pathlib import Path

import pytest

from tools import kaggle_driver as kd

FIXTURES = Path(__file__).resolve().parents[1] / "app" / "test" / "fixtures" / "review_flag_cases.json"
SPEC = json.loads(FIXTURES.read_text(encoding="utf-8"))


def _reasons(text: str, review_below: float) -> list[str]:
    """Map review_reason's text back to the fixture's reason names; unknown text fails."""
    known = {f"a counted insect scored below {review_below}": "low_confidence",
             f"more than {SPEC['crowded_above']} insects": "crowded"}
    parts = [p for p in text.split("; ") if p]
    assert all(p in known for p in parts), text
    return [known[p] for p in parts]


def test_python_crowding_limit_is_the_fixture_limit():
    assert kd.CROWDED == SPEC["crowded_above"]


def test_fixture_agrees_with_the_documented_rule():
    # The fixture's expectations restated from the README: strict "below" and strict "more than".
    for case in SPEC["cases"]:
        expected = []
        if any(s < case["review_below"] for s in case["scores"]):
            expected.append("low_confidence")
        if len(case["scores"]) > SPEC["crowded_above"]:
            expected.append("crowded")
        assert case["expected"] == expected, case["name"]
    names = [c["name"] for c in SPEC["cases"]]
    assert len(names) == len(set(names))
    # The edge cases the fixture exists for.
    assert any(c["scores"] == [c["review_below"]] and c["expected"] == [] for c in SPEC["cases"])
    assert {len(c["scores"]) for c in SPEC["cases"]} >= {0, 30, 31}


@pytest.mark.parametrize("case", SPEC["cases"], ids=lambda c: c["name"])
def test_review_reason_matches_the_shared_fixture(case):
    got = kd.review_reason(case["scores"], case["review_below"])
    assert _reasons(got, case["review_below"]) == case["expected"]
