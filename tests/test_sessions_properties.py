"""R4: photos taken one after another form one capture session (verifier pass, 2026-12-18).

The rule, stated without the code: within one naming series, sort the photos by capture position; two
neighbours belong to the same session exactly when their gap is at most the series' limit (1 for camera
sequence numbers and 19-digit ids, 60 s for timestamps). Burst frames share their base photo's position.
Photos from different series never share a session, and a name that carries no order stands alone.

The expected sessions are computed here from the generated positions, never by calling group_sessions.
Hypothesis seed: RP_VERIFIER_SEED (default 20261218).
"""

import calendar
import os
import socket
from datetime import UTC, datetime
from itertools import pairwise

import pytest
from hypothesis import given, seed, settings
from hypothesis import strategies as st

from rice_pest_detector.sessions import MAX_SECONDS_GAP, MAX_SEQUENCE_GAP, group_sessions

SEED = int(os.environ.get("RP_VERIFIER_SEED", "20261218"))
ID19_BASE = 1_765_432_100_000_000_000
TIME_BASE = calendar.timegm((2025, 11, 7, 23, 58, 0))  # close to midnight, so runs cross a day boundary


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def _seq_name(pos: int, wide: bool) -> str:
    return f"img_{pos:04d}" if wide else f"img_{pos}"


def _time_name(t: int, prefixed: bool) -> str:
    stamp = datetime.fromtimestamp(t, tz=UTC).strftime("%Y%m%d_%H%M%S")
    return f"img_{stamp}" if prefixed else stamp


def _expected(series: dict[str, list[tuple[int, str]]], limits: dict[str, int], loners: list[str]) -> set:
    """Cut each series, sorted by position, wherever two neighbours are more than the limit apart."""
    sessions: set[frozenset[str]] = {frozenset([n]) for n in loners}
    for name, items in series.items():
        if not items:
            continue
        items = sorted(items)
        run = [items[0][1]]
        for (prev, _), (cur, fam) in pairwise(items):
            if cur - prev > limits[name]:
                sessions.add(frozenset(run))
                run = []
            run.append(fam)
        sessions.add(frozenset(run))
    return sessions


# Timestamp-shaped names that are not an instant: no 30 February, no second 60, no hour 24. They carry no order.
NOT_A_DATE = ["20250230_120000", "img_20251107_235960", "20251107_240000", "img_20251301_000000"]


# Gaps drawn around each limit: 0 (same position, a burst), the limit, the limit + 1, and far apart.
_SEQ_GAPS = st.sampled_from([1, 1, MAX_SEQUENCE_GAP, MAX_SEQUENCE_GAP + 1, 2, 7])
_TIME_GAPS = st.sampled_from([0, 1, MAX_SECONDS_GAP - 1, MAX_SECONDS_GAP, MAX_SECONDS_GAP + 1, 3600])


@st.composite
def capture_names(draw):
    """Families from three ordered series, with bursts and unordered names, and their expected sessions."""
    series: dict[str, list[tuple[int, str]]] = {"sequence": [], "id19": [], "time": []}
    pos = draw(st.integers(0, 50))
    for gap in draw(st.lists(_SEQ_GAPS, max_size=8)):
        pos += gap
        series["sequence"].append((pos, _seq_name(pos, draw(st.booleans()))))
    pos = 0
    for gap in draw(st.lists(_SEQ_GAPS, max_size=6)):
        pos += gap
        series["id19"].append((pos, str(ID19_BASE + pos)))
    t = TIME_BASE
    used: set[int] = set()
    for gap in draw(st.lists(_TIME_GAPS, max_size=8)):
        t += gap
        if t in used:  # same second: a burst frame of the photo already there
            base = next(n for p, n in series["time"] if p == t)
            k = sum(1 for p, _ in series["time"] if p == t)
            series["time"].append((t, f"{base}_burst{k:03d}" + ("_cover" if draw(st.booleans()) else "")))
        else:
            used.add(t)
            series["time"].append((t, _time_name(t, draw(st.booleans()))))
    loners = draw(st.lists(st.sampled_from(["dsc_0001", "photo", "tray_a", "img_abc", "20251107", "img_123456",
                                            *NOT_A_DATE]), unique=True, max_size=3))
    # Drop names that collide (img_0007 and img_7 are the same position but two families; keep both: legal).
    names = [n for items in series.values() for _, n in items] + loners
    assert len(names) == len(set(names))
    limits = {"sequence": MAX_SEQUENCE_GAP, "id19": MAX_SEQUENCE_GAP, "time": MAX_SECONDS_GAP}
    return names, _expected(series, limits, loners)


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(capture_names(), st.randoms(use_true_random=False))
def test_sessions_cut_exactly_where_the_gap_exceeds_the_limit(case, rnd):
    names, expected = case
    rnd.shuffle(names)  # input order must not matter
    assert set(group_sessions(names)) == expected


@pytest.mark.parametrize(("a", "b", "together"), [
    (_seq_name(725, True), _seq_name(725 + MAX_SEQUENCE_GAP, True), True),
    (_seq_name(725, True), _seq_name(725 + MAX_SEQUENCE_GAP + 1, True), False),
    (str(ID19_BASE), str(ID19_BASE + MAX_SEQUENCE_GAP), True),
    (str(ID19_BASE), str(ID19_BASE + MAX_SEQUENCE_GAP + 1), False),
    (_time_name(TIME_BASE, True), _time_name(TIME_BASE + MAX_SECONDS_GAP, True), True),
    (_time_name(TIME_BASE, True), _time_name(TIME_BASE + MAX_SECONDS_GAP + 1, True), False),
    (_time_name(TIME_BASE, False), _time_name(TIME_BASE + MAX_SECONDS_GAP, True), True),  # mixed prefixes
    (_time_name(TIME_BASE, True), _time_name(TIME_BASE, True) + "_burst001_cover", True),
    (_time_name(TIME_BASE, True) + "_burst001", _time_name(TIME_BASE, True) + "_burst002", True),
    ("img_0001", str(ID19_BASE + 2), False),  # different series never merge
    ("img_0002", "photo_0003", False),  # unordered name stands alone
])
def test_gap_boundaries(a: str, b: str, together: bool):
    sessions = group_sessions([b, a])
    assert (frozenset([a, b]) in sessions) is together
    assert sorted(n for s in sessions for n in s) == sorted([a, b])


def test_limits_are_the_measured_values():
    """Rule R4 names the limits; a change to them is a rule change, not a refactor."""
    assert (MAX_SEQUENCE_GAP, MAX_SECONDS_GAP) == (1, 60)


@pytest.mark.parametrize("names", [[], ["img_0001"], ["photo"], ["img_0001", "img_0001"]])
def test_empty_one_and_repeated(names: list[str]):
    assert set(group_sessions(names)) == ({frozenset(names)} if names else set())


@pytest.mark.parametrize("name", NOT_A_DATE)
def test_timestamp_shaped_name_that_is_not_a_date_stands_alone(name: str):
    neighbour = _time_name(TIME_BASE, True)
    assert set(group_sessions([name, neighbour])) == {frozenset([name]), frozenset([neighbour])}
