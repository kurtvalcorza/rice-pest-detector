"""CPU smoke test: synthetic data through the whole chain, so a broken pipeline is caught before a GPU hour.

Order: generate (tests/synthetic_detection.py) -> manifest.prepare -> train.fit (the __tiny__ RT-DETR,
30 epochs, three training seeds) -> check that the middle run learned -> tools/export_onnx -> parity. It proves
the chain runs, that each stage hands the next what it expects, and that training learns the synthetic classes:
shuffled training labels or a learning rate of 0 fail it. It says nothing about accuracy on real light-trap photos: the model is tiny and
the images are noise with one coloured box each.
"""

import hashlib
import json
import math
import shutil
import statistics
from collections import Counter
from pathlib import Path

import pytest
from synthetic_detection import MARKER, make_dataset

from rice_pest_detector import CLASS_NAMES
from rice_pest_detector.manifest import prepare

SEED = 20261218
SIZE = 64  # model input side; small to keep the CPU run short
NUM_QUERIES = 30  # at 64 px the encoder has 84 anchors (8x8 + 4x4 + 2x2), so 300 queries would not fit
PER_CLASS = 67  # 70/15/15 gives 40 validation images; with 6, one image moved the score too much
TRAIN_PER_CLASS = 20  # training images kept a class, so that three trainings stay short
TRAIN_SEEDS = (20261013, 20261014, 20261015)  # fixed in advance, not picked by score
BOX = (0.6, 0.9)  # box side as a fraction of the image; large boxes let a few CPU epochs reach IoU 0.5
EPOCHS = 30
LR = 3e-3  # raised from train.py's 1e-4 so the tiny model learns within EPOCHS
# Floor for the middle of the three runs' last-epoch validation mAP50 over the 4 classes. Measured on fresh
# seeds (2026-12-29): with working training the middle score was 0.51 to 1.00 on 12 datasets (33 of the 36
# single runs reached 0.5); with shuffled training labels it was 0.15 to 0.30 on 8 datasets (0 of 24 single
# runs). A learning rate of 0 scored 0.000 (one run). At SEED the middle score is 0.605 with AVX2 kernels and
# 0.823 with ATEN_CPU_CAPABILITY=default; the figures depend on the CPU kernels, so CI pins them.
LEARNED_MAP50 = 0.5


def _tree_digest(root: Path) -> str:
    """SHA-256 over every file's relative path and bytes, in sorted order."""
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0" + path.read_bytes())
    return h.hexdigest()


def _require_synthetic(data: Path) -> Path:
    """Refuse a dataset root without the SYNTHETIC marker: real data never enters CI."""
    if not (data / MARKER).is_file():
        raise RuntimeError(f"{data} has no {MARKER} marker; the smoke test only runs on synthetic data")
    return data


def _synthetic(root: Path) -> Path:
    return _require_synthetic(make_dataset(root, seed=SEED, per_class=PER_CLASS, size=SIZE, box=BOX))


def _smoke_manifest(data: Path, run: Path) -> dict:
    """manifest.prepare's own manifest, with its training split cut to TRAIN_PER_CLASS images a class."""
    prepare(data, run)
    manifest = json.loads((run / "split_manifest.json").read_text(encoding="utf-8"))
    kept, images = Counter(), []
    for rec in manifest["images"]:
        if rec["split"] == "train":
            class_id = rec["boxes"][0][0]
            if kept[class_id] == TRAIN_PER_CLASS:
                continue
            kept[class_id] += 1
        images.append(rec)
    return {**manifest, "images": images}


def _tiny_config():
    """A small RT-DETR. initializer_range 0.2 as in test_export_onnx.py, so the outputs depend on the input.

    The backbone is a one-block-per-stage ResNet (the default is ResNet-50), which keeps the CPU run short.
    """
    from transformers import RTDetrConfig, RTDetrResNetConfig

    backbone = RTDetrResNetConfig(embedding_size=16, hidden_sizes=[16, 32, 64, 128], depths=[1, 1, 1, 1],
                                  layer_type="basic", out_features=["stage2", "stage3", "stage4"])
    return RTDetrConfig(
        num_labels=len(CLASS_NAMES), num_queries=NUM_QUERIES, encoder_layers=1, decoder_layers=1, d_model=32,
        encoder_hidden_dim=32, decoder_in_channels=[32, 32, 32], use_pretrained_backbone=False,
        backbone_config=backbone, encoder_in_channels=[32, 64, 128], initializer_range=0.2)


def _train_config(seed: int, lr: float = LR):
    from rice_pest_detector.train import TrainConfig

    return TrainConfig(base_model="__tiny__", revision="", epochs=EPOCHS, batch_size=4, lr=lr, backbone_lr=lr,
                       grad_clip=1.0, fp16=False, num_workers=0, num_queries=NUM_QUERIES, input_size=SIZE, seed=seed)


def _last_map50(history: list[dict]) -> float:
    return history[-1]["map50_by_class"]["all"]


def test_a_root_without_the_synthetic_marker_is_refused(tmp_path: Path):
    data = make_dataset(tmp_path / "data", seed=SEED, per_class=1, size=SIZE)
    (data / MARKER).unlink()  # stands in for a real dataset folder
    with pytest.raises(RuntimeError, match=MARKER):
        _require_synthetic(data)


def test_generator_is_deterministic_for_a_seed_and_depends_on_it(tmp_path: Path):
    a = make_dataset(tmp_path / "a", seed=1)
    b = make_dataset(tmp_path / "b", seed=1)
    c = make_dataset(tmp_path / "c", seed=2)
    assert _tree_digest(a) == _tree_digest(b)
    assert _tree_digest(a) != _tree_digest(c)


def test_generated_families_survive_dedup_and_sessions_and_fill_every_split(tmp_path: Path):
    data = _synthetic(tmp_path / "data")
    summary = prepare(data, tmp_path / "out")
    n = PER_CLASS * len(CLASS_NAMES)
    assert summary["excluded_families"] == 0
    assert summary["families"] == summary["sessions"] == summary["groups"] == n
    assert all(summary["images"][s] > 0 for s in ("train", "val", "test")), summary


@pytest.mark.torch
@pytest.mark.onnx
def test_pipeline_runs_end_to_end_on_synthetic_data(tmp_path: Path, monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    pytest.importorskip("onnxruntime")
    from PIL import Image

    from rice_pest_detector import train as T
    from rice_pest_detector.infer import preprocess
    from tools.export_onnx import export_onnx, parity

    torch.set_num_threads(2)
    data = _synthetic(tmp_path / "data")
    run = tmp_path / "run"

    # 1. Manifest: every split non-empty, every class present, the training split cut to size.
    manifest = _smoke_manifest(data, run)
    images_in = Counter(r["split"] for r in manifest["images"])
    assert images_in["train"] == TRAIN_PER_CLASS * len(CLASS_NAMES) and images_in["val"] == 40, images_in
    assert images_in["test"] > 0, images_in
    assert {b[0] for r in manifest["images"] for b in r["boxes"]} == set(range(len(CLASS_NAMES)))

    # 2. Train the tiny model once per training seed, each in its own folder with the same manifest files.
    monkeypatch.setattr(T, "_tiny_config", _tiny_config)
    scores = []
    for seed in TRAIN_SEEDS:
        seed_run = tmp_path / f"run-{seed}"
        shutil.copytree(run, seed_run)
        cfg = _train_config(seed)
        best = T.fit(cfg, manifest, data, seed_run)
        history = T.read_history(seed_run / "history.jsonl")
        assert [row["epoch"] for row in history] == list(range(EPOCHS))
        # The loss is finite and falls, and no weight is NaN or inf in the best or the last checkpoint. With
        # shuffled labels the loss still falls, so the mAP check below is the one that catches them.
        losses = [row["train_loss"] for row in history]
        assert all(math.isfinite(v) for v in losses), losses
        assert losses[-1] < losses[0], losses
        assert all(row["nonfinite_loss_steps"] == 0 and row["skipped_updates"] == 0 for row in history)
        last = torch.load(seed_run / "last.pt", map_location="cpu", weights_only=True)["model"]
        for weights in (T.load_best(best)[0], last):
            assert all(torch.isfinite(v).all() for v in weights.values() if v.is_floating_point())
        scores.append(_last_map50(history))

    # 3. It learned: the middle score clears the floor (see LEARNED_MAP50). One weak start does not fail the
    # test, and one lucky run does not pass it. The rest of the test uses the last seed's run.
    assert statistics.median(scores) >= LEARNED_MAP50, [round(s, 3) for s in scores]
    run = seed_run

    # The experiment record names the exact manifest it trained on, hashed with train.py's own function.
    manifest_sha256 = T._sha256_json(manifest)
    record = json.loads((run / "config.json").read_text())
    assert record["experiment"]["manifest_sha256"] == manifest_sha256
    state, meta = T.load_best(best)
    assert meta["experiment"]["manifest_sha256"] == manifest_sha256

    # 4. Export the best checkpoint at the training size.
    model = T.build_model(cfg)
    model.load_state_dict(state)
    model.eval()
    onnx_path = run / "model.onnx"
    info = export_onnx(model, onnx_path, size=SIZE)
    assert info["bytes"] == onnx_path.stat().st_size and info["outputs"] == ["logits", "pred_boxes"]

    # 5. Parity with the repo's own tolerances (IoU >= 0.99, score diff <= 1e-3) on the held-out images.
    # Threshold 0.0 keeps every query, so the comparison is never empty, as it could be at 0.5.
    images = []
    for rec in manifest["images"]:
        if rec["split"] != "train":
            with Image.open(data / rec["relative_path"]) as img:
                images.append(preprocess(img, SIZE))
    report = parity(model, onnx_path, images, threshold=0.0, width=SIZE, height=SIZE)
    assert report["failures"] == [], report
    assert report["detections_compared"] == len(images) * NUM_QUERIES
