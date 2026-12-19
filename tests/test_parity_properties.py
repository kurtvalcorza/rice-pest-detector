"""R26: ONNX-vs-PyTorch parity pairs the same detections and judges them by the tolerances (verifier pass).

The rule, stated without the code: each ONNX detection is paired with a PyTorch detection of the same class;
the photo passes only when the counts and classes agree, every paired box overlaps with IoU >= 0.99 and every
paired score differs by <= 1e-3. The order the runtimes list detections in does not matter.

IoU here is computed from the box corners in this file; tools/export_onnx._iou is never asked for its own
expected answer. Hypothesis seed: RP_VERIFIER_SEED (default 20261218).
"""

import os
import socket
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from hypothesis import given, seed, settings
from hypothesis import strategies as st

pytest.importorskip("onnxruntime")
torch = pytest.importorskip("torch")

from rice_pest_detector.infer import Detection
from tools import export_onnx as ex

SEED = int(os.environ.get("RP_VERIFIER_SEED", "20261218"))


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def _area(d: Detection) -> float:
    return max(0.0, d.x1 - d.x0) * max(0.0, d.y1 - d.y0)


def _overlap(a: Detection, b: Detection) -> float:
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return max(0.0, w) * max(0.0, h)


coord = st.integers(0, 64).map(float)


@st.composite
def boxes(draw, min_side: int = 0):
    x0, y0 = draw(coord), draw(coord)
    w, h = draw(st.integers(min_side, 32)), draw(st.integers(min_side, 32))
    return Detection(draw(st.integers(0, 3)), draw(st.floats(0.5, 1.0)), x0, y0, x0 + w, y0 + h)


# --- _iou -----------------------------------------------------------------------------------------------

@seed(SEED)
@settings(max_examples=500, deadline=None)
@given(boxes(), boxes())
def test_iou_is_symmetric_bounded_and_matches_the_corner_formula(a, b):
    v = ex._iou(a, b)
    assert v == ex._iou(b, a)
    assert 0.0 <= v <= 1.0
    union = _area(a) + _area(b) - _overlap(a, b)
    if union > 0:
        assert v == pytest.approx(_overlap(a, b) / union)


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(boxes(min_side=1))
def test_a_box_matches_itself_and_not_a_disjoint_copy(a):
    assert ex._iou(a, a) == pytest.approx(1.0)
    moved = Detection(a.class_id, a.score, a.x1 + 1, a.y0, a.x1 + 1 + (a.x1 - a.x0), a.y1)
    assert ex._iou(a, moved) == 0.0


def test_two_zero_area_boxes_far_apart_do_not_count_as_the_same_box():
    """F2: two degenerate boxes far apart used to score 1.0 and pass parity."""
    a = Detection(0, 0.9, 10.0, 10.0, 10.0, 10.0)
    b = Detection(0, 0.9, 500.0, 500.0, 500.0, 500.0)
    assert ex._iou(a, b) < ex.IOU_MIN


def test_a_zero_area_box_still_matches_itself():
    a = Detection(0, 0.9, 10.0, 10.0, 10.0, 10.0)
    assert ex._iou(a, a) == 1.0
    assert ex._iou(a, Detection(0, 0.9, 10.0, 10.0, 10.0, 12.0)) == 0.0  # a line against a point


def test_zero_area_box_against_a_real_box_is_no_overlap():
    assert ex._iou(Detection(0, 0.9, 5, 5, 5, 5), Detection(0, 0.9, 0, 0, 10, 10)) == 0.0


# --- _pair ----------------------------------------------------------------------------------------------

@st.composite
def separated_detections(draw):
    """0 to 6 detections on a grid, so no two overlap: each has exactly one right partner."""
    n = draw(st.integers(0, 6))
    cells = draw(st.permutations(range(9)))[:n]
    out = []
    for c in cells:
        x0, y0 = 100.0 * (c % 3), 100.0 * (c // 3)
        out.append(Detection(draw(st.integers(0, 3)), draw(st.sampled_from([0.6, 0.6, 0.8])),
                             x0, y0, x0 + 50, y0 + 50))
    return out


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(separated_detections(), st.randoms(use_true_random=False))
def test_pair_finds_each_detection_whatever_the_order(dets, rnd):
    other = list(dets)
    rnd.shuffle(other)
    pairs = ex._pair(dets, other)
    assert pairs is not None and len(pairs) == len(dets)
    assert all(a == b for a, b in pairs)


@seed(SEED)
@settings(max_examples=300, deadline=None)
@given(separated_detections().filter(bool), st.data())
def test_pair_refuses_a_count_or_class_difference(dets, data):
    assert ex._pair(dets, dets[:-1]) is None
    assert ex._pair(dets[:-1], dets) is None
    i = data.draw(st.integers(0, len(dets) - 1))
    changed = list(dets)
    d = changed[i]
    changed[i] = Detection((d.class_id + 1) % 4, d.score, d.x0, d.y0, d.x1, d.y1)
    assert ex._pair(dets, changed) is None


def test_pair_ties_identical_detections():
    d = Detection(1, 0.7, 0, 0, 10, 10)
    pairs = ex._pair([d, d, d], [d, d, d])
    assert pairs is not None and len(pairs) == 3


def test_pair_empty():
    assert ex._pair([], []) == []


# --- parity(): the verdict on near misses ---------------------------------------------------------------

def _parity(monkeypatch, onnx_dets: list[Detection], torch_dets: list[Detection]) -> dict:
    """Run tools.export_onnx.parity on one photo with the two runtimes' detections given directly."""
    queue = [onnx_dets, torch_dets]
    monkeypatch.setattr(ex, "postprocess", lambda *_a, **_k: queue.pop(0))
    session = SimpleNamespace(run=lambda *_a, **_k: (None, None))
    monkeypatch.setattr(ex.ort, "InferenceSession", lambda *_a, **_k: session)
    out = SimpleNamespace(logits=torch.zeros(1), pred_boxes=torch.zeros(1))

    class FakeModel:
        def eval(self):
            return self

        def __call__(self, **_kwargs):
            return out

    return ex.parity(FakeModel(), Path("unused.onnx"), [np.zeros((1, 3, 4, 4), np.float32)])


BASE = Detection(0, 0.80, 0.0, 0.0, 100.0, 100.0)
LOW = Detection(0, 0.001, 0.0, 0.0, 100.0, 100.0)  # 0.002 - 0.001 == 1e-3 exactly in binary floating point;
# near 0.8 no pair of floats differs by exactly 1e-3. parity() is given the detections, so no threshold.


@pytest.mark.parametrize(("onnx", "ref", "passes"), [
    ([BASE], [BASE], True),
    ([BASE], [Detection(0, 0.80 + 5e-4, 0, 0, 100, 100)], True),        # score within 1e-3
    ([BASE], [Detection(0, 0.80 + 2e-3, 0, 0, 100, 100)], False),       # score beyond 1e-3
    ([BASE], [Detection(0, 0.80, 0, 0, 100, 99.5)], True),              # IoU 0.995
    ([BASE], [Detection(0, 0.80, 0, 0, 100, 98.0)], False),             # IoU 0.98: a near miss
    ([BASE], [Detection(0, 0.80, 0, 0, 100, 99.0)], True),              # IoU exactly 0.99: at the limit
    ([BASE], [Detection(0, 0.80, 0, 0, 100, 98.9)], False),             # IoU 0.989: just past it
    ([LOW], [Detection(0, 0.002, 0, 0, 100, 100)], True),               # score diff exactly 1e-3
    ([LOW], [Detection(0, 0.0021, 0, 0, 100, 100)], False),             # score diff 1.1e-3: just past
    ([BASE], [Detection(1, 0.80, 0, 0, 100, 100)], False),              # class differs
    ([BASE], [], False),                                                # count differs
    ([BASE, Detection(2, 0.80, 200, 200, 300, 300)],
     [Detection(2, 0.80, 200, 200, 300, 300), BASE], True),            # swapped order
])
def test_parity_verdict(monkeypatch, onnx, ref, passes):
    report = _parity(monkeypatch, onnx, ref)
    assert (report["failures"] == []) is passes, report


def test_limit_cases_are_where_the_comments_say():
    assert 0.002 - 0.001 == ex.SCORE_DIFF_MAX and 0.0021 - 0.001 > ex.SCORE_DIFF_MAX
    assert ex._iou(BASE, Detection(0, 0.8, 0, 0, 100, 99.0)) == ex.IOU_MIN
    assert ex._iou(BASE, Detection(0, 0.8, 0, 0, 100, 98.9)) < ex.IOU_MIN
