"""R1, W1, W2: the split that prepare() actually uses keeps every capture group in one split (verifier pass).

The rule, stated without the code: two photo families that are near-duplicates (dHash) or that were taken
one after another (same capture session) belong to one capture group, transitively, and every family of a
group lands in the same split. Each stratum's families divide about 70/15/15, and the split repeats for a
seed.

W1: tests/test_properties.py checks split_groups (v1); prepare() calls split_groups_by_size, tested here.
W2: the prepare()-level property below builds the expected groups itself, from how it drew the synthetic
families (shared pixels, consecutive sequence numbers), and never reads the manifest's own `group` field.
Hypothesis seed: RP_VERIFIER_SEED (default 20261218).
"""

import json
import os
import socket
import tempfile
from collections import Counter
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, seed, settings
from hypothesis import strategies as st
from PIL import Image

from rice_pest_detector.manifest import prepare
from rice_pest_detector.split import split_groups_by_size

SEED = int(os.environ.get("RP_VERIFIER_SEED", "20261218"))
RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


# --- split_groups_by_size -------------------------------------------------------------------------------

@st.composite
def grouped_strata(draw):
    """Groups with a stratum and a family count; sizes from a small set so ties are common."""
    n = draw(st.integers(0, 40))
    strata = {f"g{i:03d}": draw(st.sampled_from(["rbb", "wsb", "mixed"])) for i in range(n)}
    sizes = {g: draw(st.sampled_from([1, 1, 1, 2, 3, 5, 12])) for g in strata}
    return strata, sizes


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(grouped_strata(), st.integers(0, 2**32 - 1))
def test_every_group_gets_one_split(case, split_seed):
    # That a group's families follow it is prepare()'s job, tested below on real manifests.
    strata, sizes = case
    assignment = split_groups_by_size(strata, sizes, seed=split_seed)
    assert set(assignment) == set(strata)
    assert set(assignment.values()) <= set(RATIOS)


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(grouped_strata(), st.integers(0, 2**32 - 1))
def test_no_split_overshoots_its_family_share_by_its_smallest_group(case, split_seed):
    """Groups go largest first, each to a split still below its share of the stratum's families, so a split
    passes its share by less than the last (smallest) group it took. Counting groups instead of families, or
    dropping the largest-first order, breaks this."""
    strata, sizes = case
    assignment = split_groups_by_size(strata, sizes, seed=split_seed)
    for name in set(strata.values()):
        groups = [g for g in strata if strata[g] == name]
        total = sum(sizes[g] for g in groups)
        filled, smallest = Counter(), {}
        for g in groups:
            split = assignment[g]
            filled[split] += sizes[g]
            smallest[split] = min(smallest.get(split, sizes[g]), sizes[g])
        for split, ratio in RATIOS.items():
            if split in smallest:
                assert filled[split] - ratio * total < smallest[split] + 1e-9, (name, split, filled, total)


@pytest.mark.parametrize("n", [20, 100, 1000])
def test_singleton_families_split_70_15_15(n: int):
    strata = {f"g{i:04d}": "rbb" for i in range(n)}
    counts = Counter(split_groups_by_size(strata, dict.fromkeys(strata, 1)).values())
    for split, ratio in RATIOS.items():
        assert abs(counts[split] - ratio * n) <= 1, counts


@seed(SEED)
@settings(max_examples=100, deadline=None)
@given(grouped_strata(), st.integers(0, 2**32 - 1), st.randoms(use_true_random=False))
def test_same_seed_same_split_whatever_the_input_order(case, split_seed, rnd):
    strata, sizes = case
    keys = list(strata)
    rnd.shuffle(keys)
    reordered = {k: strata[k] for k in keys}
    assert split_groups_by_size(reordered, sizes, seed=split_seed) == split_groups_by_size(strata, sizes, seed=split_seed)


def test_seed_changes_the_split():
    strata = {f"g{i:03d}": "rbb" for i in range(60)}
    sizes = dict.fromkeys(strata, 1)
    assert split_groups_by_size(strata, sizes, seed=1) != split_groups_by_size(strata, sizes, seed=2)


@pytest.mark.parametrize(("strata", "sizes"), [({}, {}), ({"g": "wsb"}, {"g": 4})])
def test_empty_and_one_group(strata, sizes):
    assignment = split_groups_by_size(strata, sizes)
    assert set(assignment) == set(strata)
    if strata:
        assert assignment == {"g": "train"}  # train has the largest share, so the first group goes there


# --- prepare(): sessions and dHash groups both merge ----------------------------------------------------

def _write_family(root: Path, stem: str, pixel_seed: int, class_id: int) -> None:
    img_dir = root / "02_detection_dataset" / "train" / "images"
    lbl_dir = root / "02_detection_dataset" / "train" / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    pixels = np.random.default_rng(pixel_seed).integers(0, 255, (64, 64, 3), dtype=np.uint8)
    name = f"{stem}_jpg.rf.{pixel_seed:08x}{len(stem):04x}.jpg"
    Image.fromarray(pixels).save(img_dir / name, quality=95)
    (lbl_dir / (Path(name).stem + ".txt")).write_text(f"{class_id} 0.5 0.5 0.1 0.1", encoding="utf-8")


class _Union:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            x = self.parent[x]
        return x

    def join(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


@st.composite
def capture_dataset(draw):
    """Families named img_NNNN (a session runs while numbers are consecutive) or tray_N (no order); some
    families copy another family's pixels, which makes them near-duplicates, across naming kinds."""
    positions = sorted(draw(st.sets(st.integers(1, 60), min_size=4, max_size=30)))
    stems = [f"img_{p:04d}" for p in positions]
    stems += [f"tray_{i}" for i in range(draw(st.integers(0, 10)))]
    pixel = {s: 1000 + i for i, s in enumerate(stems)}
    for _ in range(draw(st.integers(0, 6))):  # copy pixels: a dHash link, possibly bridging two sessions
        a, b = draw(st.sampled_from(stems)), draw(st.sampled_from(stems))
        pixel[b] = pixel[a]
    classes = {s: draw(st.sampled_from([0, 0, 1, 2, 3])) for s in stems}
    expected = _Union()
    for s in stems:
        expected.find(s)
    for a, b in pairwise(positions):
        if b - a <= 1:
            expected.join(f"img_{a:04d}", f"img_{b:04d}")
    by_pixel: dict[int, list[str]] = {}
    for s in stems:
        by_pixel.setdefault(pixel[s], []).append(s)
    for same in by_pixel.values():
        for other in same[1:]:
            expected.join(same[0], other)
    return stems, pixel, classes, expected


def _prepare(stems, pixel, classes, split_seed: int) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "datasets"
        for s in stems:
            _write_family(root, s, pixel[s], classes[s])
        prepare(root, Path(tmp) / "out", seed=split_seed)
        return json.loads((Path(tmp) / "out" / "split_manifest.json").read_text(encoding="utf-8"))["images"]


@seed(SEED)
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(capture_dataset(), st.integers(0, 2**32 - 1))
def test_prepare_keeps_sessions_and_near_duplicates_in_one_split(case, split_seed):
    stems, pixel, classes, expected = case
    records = _prepare(stems, pixel, classes, split_seed)
    split_of = {r["family"]: r["split"] for r in records}
    assert set(split_of) == set(stems)
    by_component: dict[str, set[str]] = {}
    for fam, split in split_of.items():
        by_component.setdefault(expected.find(fam), set()).add(split)
    assert all(len(s) == 1 for s in by_component.values()), by_component


def test_prepare_bridged_chain_stays_together():
    """A fixed case: two sessions joined by a copied photo, plus enough loners that val and test fill."""
    stems = [f"img_{p:04d}" for p in (1, 2, 3, 10, 11, 12)] + [f"tray_{i}" for i in range(24)]
    pixel = {s: 5000 + i for i, s in enumerate(stems)}
    pixel["img_0012"] = pixel["img_0001"]  # bridges session 1-3 and session 10-12
    classes = dict.fromkeys(stems, 0)
    chain = {f"img_{p:04d}" for p in (1, 2, 3, 10, 11, 12)}
    for split_seed in range(8):
        records = _prepare(stems, pixel, classes, split_seed)
        assert len({r["split"] for r in records if r["family"] in chain}) == 1
        assert {r["split"] for r in records} == {"train", "val", "test"}
