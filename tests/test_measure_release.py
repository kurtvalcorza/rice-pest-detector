"""tools/measure_release.py on a tiny untrained RT-DETR and synthetic photos (CPU only, no real weights or data)."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")
pytest.importorskip("transformers")

from PIL import Image  # noqa: E402
from transformers import RTDetrConfig, RTDetrForObjectDetection  # noqa: E402

from tools import measure_release as mr  # noqa: E402
from tools.export_onnx import export_onnx  # noqa: E402

pytestmark = [pytest.mark.torch, pytest.mark.onnx]

SIZE = 64


@pytest.fixture(scope="module")
def tiny():
    torch.manual_seed(0)
    cfg = RTDetrConfig(num_labels=4, num_queries=30, encoder_layers=1, decoder_layers=1, d_model=32,
                       encoder_hidden_dim=32, decoder_in_channels=[32, 32, 32], use_pretrained_backbone=False,
                       initializer_range=0.2)
    return RTDetrForObjectDetection(cfg).eval()


@pytest.fixture(scope="module")
def onnx_path(tiny, tmp_path_factory):
    path = tmp_path_factory.mktemp("model") / "tiny.onnx"
    export_onnx(tiny, path, size=SIZE)
    return path


def _photos(root: Path, splits: dict[str, str]) -> dict:
    """Synthetic JPEGs under root/images and a split manifest in the repository's format."""
    rng = np.random.default_rng(5)
    records = []
    for name, split in splits.items():
        path = root / "images" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rng.integers(0, 255, (80, 96, 3), dtype=np.uint8)).save(path)
        records.append({"file": name, "relative_path": f"images/{name}", "split": split,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"images": records}


def test_only_validation_photos_with_matching_bytes_are_accepted(tmp_path):
    manifest = _photos(tmp_path, {"a.jpg": "val", "b.jpg": "val", "t.jpg": "test"})
    paths = mr.validation_photos(manifest, tmp_path, ["a.jpg", "b.jpg"])
    assert [p.name for p in paths] == ["a.jpg", "b.jpg"]
    with pytest.raises(ValueError, match="not 'val'"):
        mr.validation_photos(manifest, tmp_path, ["a.jpg", "t.jpg"])
    with pytest.raises(ValueError, match="not in the split manifest"):
        mr.validation_photos(manifest, tmp_path, ["missing.jpg"])
    (tmp_path / "images" / "b.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="sha256"):
        mr.validation_photos(manifest, tmp_path, ["a.jpg", "b.jpg"])


def test_a_test_photo_is_refused_before_it_is_opened(tmp_path, monkeypatch):
    manifest = _photos(tmp_path, {"t.jpg": "test"})
    opened = []
    monkeypatch.setattr(mr, "sha256_file", lambda path: opened.append(path) or "")
    with pytest.raises(ValueError, match="refused"):
        mr.validation_photos(manifest, tmp_path, ["t.jpg"])
    assert opened == []


def test_measure_reports_parity_latency_and_the_file_facts(tiny, onnx_path, tmp_path):
    manifest = _photos(tmp_path, {f"v{i}.jpg": "val" for i in range(3)})
    paths = mr.validation_photos(manifest, tmp_path, [f"v{i}.jpg" for i in range(3)])
    record = mr.measure(tiny, onnx_path, paths, SIZE, threshold=0.0, also_thresholds=(0.5,))
    parity = record["parity"]
    assert parity["failures"] == [] and parity["detections_compared"] == 3 * 30  # threshold 0 keeps every query
    assert parity["unmatched_detections"] == 0
    assert record["parity_at_other_thresholds"][0]["threshold"] == 0.5
    lat = record["latency"]
    assert len(lat["seconds"]) == 3 and lat["warmup_photos"] == 1
    assert lat["median_seconds"] == sorted(lat["seconds"])[1] and all(s > 0 for s in lat["seconds"])
    data = onnx_path.read_bytes()
    assert record["onnx_sha256"] == hashlib.sha256(data).hexdigest() and record["onnx_bytes"] == len(data)
    assert record["precision"] == "fp32"
    assert record["runtime"].startswith("onnxruntime ") and record["device"].endswith("(CPU)")
    assert record["images"] == [p.name for p in paths]
    json.dumps(record)  # the record is plain JSON


def test_unmatched_is_not_counted_when_a_photo_did_not_pair():
    assert mr.unmatched({"failures": [{"image": 0, "reason": "score diff 2e-3, iou 1.0000"}]}) == 0
    assert mr.unmatched({"failures": [{"image": 0, "reason": "kept 3 vs 2 or classes differ"}]}) is None
