"""R24: calibration folds and capture groups (verifier pass, 2026-12-18; owner decision: measure first).

tools/calibrate_scores.family_folds groups the out-of-fold calibration by photo family. The rule's open
question is whether photos of one capture group (near-duplicates merged with capture sessions) can sit in
different folds, which would make the out-of-fold numbers optimistic. This file measures that on split v1's
validation set, the one calibrate_scores uses by default, and asserts nothing about the count. It reads
split manifests only (no annotations, no images).

The properties below state what family_folds promises today: one fold per family, every fold used, fold
sizes within one family of each other, and the same folds for the same seed.
Hypothesis seed: RP_VERIFIER_SEED (default 20261218).
"""

import json
import os
import socket
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from hypothesis import given, seed, settings
from hypothesis import strategies as st

from rice_pest_detector.sessions import group_sessions
from tools.calibrate_scores import V1_MANIFEST, K, family_folds

ROOT = Path(__file__).resolve().parents[1]
SEED = int(os.environ.get("RP_VERIFIER_SEED", "20261218"))
CALIBRATION_SEED = 20261016


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


families_lists = st.lists(st.sampled_from([f"f{i:02d}" for i in range(30)]), max_size=60)


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(families_lists, st.integers(2, 7), st.integers(0, 2**32 - 1))
def test_each_family_has_one_fold_and_folds_balance(families, k, fold_seed):
    folds = family_folds(families, k, seed=fold_seed)
    assert len(folds) == len(families)
    fold_of: dict[str, int] = {}
    for fam, f in zip(families, folds):
        assert 0 <= f < k
        assert fold_of.setdefault(fam, f) == f
    sizes = Counter(fold_of.values())
    n = len(fold_of)
    assert len(sizes) == min(k, n)
    if n:
        assert max(sizes.values()) - min(sizes[f] for f in range(min(k, n))) <= 1
    assert family_folds(list(reversed(families)), k, seed=fold_seed) == list(reversed(folds))


def test_folds_repeat_for_the_calibration_seed():
    families = [f"f{i:03d}" for i in range(50)]
    assert family_folds(families) == family_folds(families, K, CALIBRATION_SEED)
    assert family_folds(families, K, CALIBRATION_SEED) != family_folds(families, K, CALIBRATION_SEED + 1)


def _spanning(val_families: list[str], group_of: dict[str, str], folds: dict[str, int]) -> dict:
    members: dict[str, set[str]] = defaultdict(set)
    for fam in val_families:
        members[group_of[fam]].add(fam)
    multi = {g: m for g, m in members.items() if len(m) > 1}
    spanning = {g: m for g, m in multi.items() if len({folds[f] for f in m}) > 1}
    return {"groups_with_2plus_val_families": len(multi),
            "families_in_those": sum(len(m) for m in multi.values()),
            "groups_spanning_2plus_folds": len(spanning),
            "families_in_spanning_groups": sum(len(m) for m in spanning.values())}


def test_measure_v1_validation_capture_groups_across_folds(record_property, capsys):
    """Measurement only (R24 'measure first, decide later'): prints and records the counts."""
    v1 = json.loads((ROOT / V1_MANIFEST).read_text(encoding="utf-8"))["images"]
    v2 = json.loads((ROOT / "data" / "split_manifest.json").read_text(encoding="utf-8"))["images"]
    val = [r for r in v1 if r["split"] == "val"]
    families = [r["family"] for r in val]
    folds = dict(zip(families, family_folds(families, K, CALIBRATION_SEED)))
    v2_group = {r["family"]: r["group"] for r in v2}
    sessions = {f: min(s) for s in group_sessions(set(families)) for f in s}
    report = {
        "val_photos": len(val), "val_families": len(set(families)), "folds": K, "fold_seed": CALIBRATION_SEED,
        "by_v1_group (dHash only)": _spanning(families, {r["family"]: r["group"] for r in val}, folds),
        "by_session among val families": _spanning(families, sessions, folds),
        "by_v2_group (dHash + sessions, whole dataset)": _spanning(
            families, {f: v2_group.get(f, f"missing:{f}") for f in families}, folds),
        "val_families_missing_from_v2": sum(f not in v2_group for f in families),
    }
    record_property("r24_measurement", json.dumps(report))
    with capsys.disabled():
        print("\nR24 measurement:", json.dumps(report, indent=1))
    assert report["val_photos"] == report["val_families"] == 253
    # The figures docs/verifier-pass/README.md quotes (R24): a change to the split, folds or session rule shows here.
    assert report["by_session among val families"] == {
        "groups_with_2plus_val_families": 33, "families_in_those": 68,
        "groups_spanning_2plus_folds": 25, "families_in_spanning_groups": 51}
    assert report["by_v2_group (dHash + sessions, whole dataset)"] == {
        "groups_with_2plus_val_families": 40, "families_in_those": 217,
        "groups_spanning_2plus_folds": 33, "families_in_spanning_groups": 201}
