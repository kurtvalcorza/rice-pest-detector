"""The YOLOX adapter: same interface as the other detectors, one box per insect, and an ONNX file that agrees."""

import hashlib
import json

import numpy as np
import pytest
import torch
from PIL import Image

from rice_pest_detector import train, yolox
from rice_pest_detector.infer import postprocess
from tools import export_onnx as ex

SIZE = 64
TINY = "__tiny_yolox__"


def outputs(rows):
    """Raw network outputs for one photo from (cx, cy, w, h, class, score); the other classes score about 0."""
    boxes = torch.tensor([[r[:4] for r in rows]], dtype=torch.float32)
    cls = torch.full((1, len(rows), 4), -30.0)
    for i, r in enumerate(rows):
        cls[0, i, r[4]] = torch.logit(torch.tensor(r[5]))
    return boxes, torch.full((1, len(rows), 1), 30.0), cls


def detections(rows, threshold=0.05):
    logits, boxes = yolox.YoloxDetector.select(*outputs(rows))
    return postprocess(logits[None].numpy(), boxes[None].numpy() / 100, 100, 100, threshold)


def test_one_insect_called_female_and_male_is_counted_once():
    found = detections([(50, 50, 20, 20, 0, 0.6), (51, 50, 20, 20, 1, 0.9), (50, 51, 20, 20, 1, 0.5)])
    assert [(d.class_id, round(d.score, 3)) for d in found] == [(1, 0.9)]


def test_boxes_of_two_species_or_apart_are_all_kept():
    found = detections([(50, 50, 20, 20, 0, 0.6), (50, 50, 20, 20, 2, 0.9), (80, 50, 20, 20, 0, 0.5)])
    assert sorted(d.class_id for d in found) == [0, 0, 2]


@pytest.mark.parametrize("shift, kept", [(4.0, 1), (4.5, 2)])  # IoU 0.667 and 0.633, around the 0.65 limit
def test_overlap_limit(shift, kept):
    assert len(detections([(50, 50, 20, 20, 3, 0.9), (50 + shift, 50, 20, 20, 3, 0.8)])) == kept


def test_always_300_rows_and_the_empty_ones_score_about_zero():
    logits, boxes = yolox.YoloxDetector.select(*outputs([(50, 50, 20, 20, 0, 0.6)]))
    assert logits.shape == boxes.shape == (300, 4)
    assert (logits.sigmoid().max(1).values > 1e-6).sum() == 1 and torch.isfinite(logits).all()


def test_more_than_300_insects_keeps_the_best_300():
    rows = [(10 * (i % 20), 10 * (i // 20), 5, 5, i % 4, 0.1 + i * 0.002) for i in range(400)]
    found = detections(rows, threshold=0.0)
    assert len(found) == 300 and found[-1].score == pytest.approx(0.1 + 100 * 0.002, abs=1e-4)


def test_the_onnx_file_agrees_when_more_boxes_come_in_than_either_limit(tmp_path):
    """4,000 boxes for a limit of 3,000 before duplicate removal, and far more than 300 left after it."""
    import onnxruntime as ort

    class Select(torch.nn.Module):
        def forward(self, boxes, obj, cls):
            return yolox.YoloxDetector.select(boxes, obj, cls)

    rng = np.random.default_rng(5)
    score = rng.permutation(np.linspace(0.02, 0.98, 4000))
    # Pairs of one species, 1 pixel apart (overlap 0.78, above the 0.65 limit); pairs do not touch each other.
    rows = [(20 * (i // 2 % 40) + i % 2, 10 * (i // 80), 8, 8, i // 2 % 4, float(score[i])) for i in range(4000)]
    raw = outputs(rows)
    expected = Select()(*raw)
    kept = expected[0].sigmoid().max(1).values
    best = torch.tensor(score).sort(descending=True).values[:300]
    assert kept.min() < best.min()  # duplicates were removed, so lower-scored boxes moved up
    torch.onnx.export(Select(), raw, str(tmp_path / "s.onnx"), input_names=["boxes", "obj", "cls"], opset_version=17,
                      dynamo=False)
    session = ort.InferenceSession(str(tmp_path / "s.onnx"), providers=["CPUExecutionProvider"])
    logits, boxes = session.run(None, {n: t.numpy() for n, t in zip(("boxes", "obj", "cls"), raw, strict=True)})
    assert logits.shape == (300, 4) and (expected[0].sigmoid().max(1).values > 0.5).all()
    np.testing.assert_allclose(logits, expected[0].numpy(), atol=1e-3)
    np.testing.assert_allclose(boxes, expected[1].numpy(), atol=1e-3)


def test_the_network_reads_bgr_from_0_to_255():
    model, seen = yolox.new_model(TINY).eval(), []
    model.neck.register_forward_pre_hook(lambda module, args: seen.append(args[0]))
    red = torch.zeros(1, 3, SIZE, SIZE)
    red[:, 0] = 1.0  # the shared photo code gives RGB from 0 to 1
    with torch.no_grad():
        model(pixel_values=red)
    assert [seen[0][0, c].unique().tolist() for c in range(3)] == [[0.0], [0.0], [255.0]]


def test_a_cell_wanted_by_two_insects_answers_for_the_better_match():
    head = yolox.new_model(TINY).head
    centres = torch.tensor([[x * 8.0 + 4, y * 8.0 + 4] for y in range(8) for x in range(8)])
    strides, gt = torch.full((64,), 8.0), torch.tensor([[32.0, 32, 24, 24], [36.0, 32, 24, 24]])
    boxes = gt[1].repeat(64, 1)  # every cell predicts the second insect's box
    fg, matched, ious = head.assign(boxes, torch.zeros(64, 1), torch.zeros(64, 4), centres, strides,
                                    torch.tensor([0, 0]), gt)
    delta = (centres[fg][:, None] - gt[None, :, :2]).abs().amax(2)
    inside_both = (delta < 12).all(1)
    assert int(fg.sum()) == len(matched) == len(ious) and inside_both.any()
    assert (matched[inside_both] == 1).all() and torch.allclose(ious[matched == 1], torch.ones(()))


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_a_broken_network_stops_the_run_instead_of_finding_no_insects(bad):
    model = yolox.new_model(TINY).eval()
    norm = next(m for m in model.modules() if isinstance(m, torch.nn.BatchNorm2d))
    norm.running_mean[0] = bad  # as one overflow in a training step would leave it
    with torch.no_grad(), pytest.raises(FloatingPointError, match="not finite"):
        model(pixel_values=torch.rand(1, 3, SIZE, SIZE))


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
@pytest.mark.parametrize("layer", ["cls_preds", "obj_preds", "reg_preds"])
def test_any_output_that_is_not_finite_makes_the_loss_not_finite(layer, bad):
    model = yolox.new_model(TINY).train()
    getattr(model.head, layer)[0].register_forward_hook(lambda module, args, out: torch.full_like(out, bad))
    target = {"class_labels": torch.tensor([1]), "boxes": torch.tensor([[0.5, 0.5, 0.4, 0.4]])}
    assert not torch.isfinite(model(pixel_values=torch.rand(1, 3, SIZE, SIZE), labels=[target]).loss)


def test_evaluation_refuses_a_batch():
    with pytest.raises(ValueError, match="one photo"):
        yolox.new_model(TINY).eval()(pixel_values=torch.zeros(2, 3, SIZE, SIZE))


def test_only_the_backbone_trains_at_the_backbone_rate():
    names = [n for n, _ in yolox.new_model(TINY).named_parameters() if "backbone" in n]
    assert names and all(n.startswith("neck.backbone.") for n in names)


def coco_like(model):
    """The model's own weights under the names and class count of the published file."""
    state = {(k.removeprefix("neck.") if k.startswith("neck.backbone.") else k.replace("neck.", "", 1)): v.clone()
             for k, v in model.state_dict().items()}
    state = {("backbone." + k if not k.startswith("head.") else k): v for k, v in state.items()}
    for i in range(3):
        width = state[f"head.cls_preds.{i}.weight"].shape[1]
        state[f"head.cls_preds.{i}.weight"], state[f"head.cls_preds.{i}.bias"] = torch.zeros(80, width, 1, 1), torch.zeros(80)
    return state


def test_coco_weights_fill_everything_but_the_class_scores():
    source, target = yolox.new_model(TINY), yolox.new_model(TINY)
    left = yolox.load_coco(target, coco_like(source))
    assert len(left) == 6 and all(k.startswith("head.cls_preds.") for k in left)
    a, b = source.state_dict(), target.state_dict()
    assert all(torch.equal(a[k], b[k]) for k in a if k not in left)


def test_a_checkpoint_that_does_not_fit_is_refused():
    state = coco_like(yolox.new_model(TINY))
    state.pop("backbone.lateral_conv0.conv.weight")
    with pytest.raises(ValueError, match="does not fit"):
        yolox.load_coco(yolox.new_model(TINY), state)


def test_another_release_is_refused(tmp_path):
    with pytest.raises(ValueError, match="pinned"):
        yolox.build_model(train.TrainConfig(base_model=yolox.BASE_MODEL, revision="main"))
    with pytest.raises(ValueError, match="pinned"):
        yolox.load_trained(tmp_path / "best.pt", yolox.BASE_MODEL, "main")


def test_a_downloaded_file_with_another_checksum_is_not_used(tmp_path, monkeypatch):
    (tmp_path / "yolox_l.pth").write_bytes(b"something else")

    def refuse(*args):
        raise ValueError("sha256 mismatch")

    monkeypatch.setattr(yolox, "download", refuse)
    with pytest.raises(ValueError, match="mismatch"):
        yolox.coco_weights(tmp_path)


def test_a_downloaded_file_with_the_right_checksum_is_used_again(tmp_path, monkeypatch):
    import hashlib

    path = tmp_path / "yolox_l.pth"
    torch.save({"model": {"a": torch.ones(2)}}, path)
    monkeypatch.setattr(yolox, "WEIGHTS_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(yolox, "download", lambda *args: pytest.fail("downloaded again"))
    assert torch.equal(yolox.coco_weights(tmp_path)["a"], torch.ones(2))


def test_a_photo_without_insects_does_not_disturb_the_other_photos_of_its_batch():
    torch.manual_seed(0)
    model = yolox.new_model(TINY).train()
    empty = {"class_labels": torch.zeros(0, dtype=torch.long), "boxes": torch.zeros(0, 4)}
    target = {"class_labels": torch.tensor([1]), "boxes": torch.tensor([[0.5, 0.5, 0.4, 0.4]])}
    photos = torch.rand(2, 3, SIZE, SIZE)
    one = model(pixel_values=photos, labels=[empty, target]).loss
    other = model(pixel_values=photos.flip(0), labels=[target, empty]).loss
    one.backward()
    assert torch.isfinite(one) and one.item() == pytest.approx(other.item(), rel=1e-4)
    assert all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None)


def test_photos_without_insects_give_a_finite_loss():
    model = yolox.new_model(TINY).train()
    empty = {"class_labels": torch.zeros(0, dtype=torch.long), "boxes": torch.zeros(0, 4)}
    loss = model(pixel_values=torch.rand(2, 3, SIZE, SIZE), labels=[empty, empty]).loss
    loss.backward()
    assert torch.isfinite(loss) and loss > 0


def test_the_loss_is_computed_in_float32_under_mixed_precision():
    torch.manual_seed(0)
    model = yolox.new_model(TINY).train()
    target = {"class_labels": torch.tensor([0, 3]), "boxes": torch.tensor([[0.3, 0.3, 0.4, 0.4], [0.7, 0.6, 0.3, 0.5]])}
    photos = torch.rand(2, 3, SIZE, SIZE)
    full = model(pixel_values=photos, labels=[target, target]).loss
    with torch.autocast("cpu", dtype=torch.bfloat16):
        mixed = model(pixel_values=photos, labels=[target, target]).loss
    assert mixed.dtype == torch.float32 and mixed.item() == pytest.approx(full.item(), rel=0.05)


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    """Six training and two validation photos, each with one bright square of one class."""
    root, rng = tmp_path_factory.mktemp("yolox"), np.random.default_rng(3)
    colours, records = ((220, 40, 40), (40, 200, 40), (40, 40, 220), (220, 200, 40)), []
    for i in range(8):
        c, x, y = i % 4, int(rng.integers(4, 28)), int(rng.integers(4, 28))
        pixels = np.full((SIZE, SIZE, 3), 128, dtype=np.uint8)
        pixels[y:y + 32, x:x + 32] = colours[c]
        Image.fromarray(pixels).save(root / f"{i}.png")
        records.append({"file": f"{i}.png", "relative_path": f"{i}.png", "split": "train" if i < 6 else "val",
                        "width": SIZE, "height": SIZE,
                        "boxes": [[c, (x + 16) / SIZE, (y + 16) / SIZE, 32 / SIZE, 32 / SIZE]]})
    val = [r for r in records if r["split"] == "val"]
    coco = {"images": [{"id": i, "file_name": r["file"], "width": SIZE, "height": SIZE} for i, r in enumerate(val, 1)],
            "annotations": [{"id": i, "image_id": i, "category_id": r["boxes"][0][0] + 1, "iscrowd": 0, "area": 1024.0,
                             "bbox": [r["boxes"][0][1] * SIZE - 16, r["boxes"][0][2] * SIZE - 16, 32, 32]}
                            for i, r in enumerate(val, 1)],
            "categories": [{"id": i + 1, "name": n} for i, n in enumerate(train.CLASS_NAMES)]}
    return root, {"images": records}, coco


@pytest.fixture(scope="module")
def trained(dataset, tmp_path_factory):
    """The tiny model after the shared training loop, as the notebooks run it."""
    root, manifest, coco = dataset
    folder = tmp_path_factory.mktemp("run")
    (folder / "annotations_val.json").write_text(json.dumps(coco))
    cfg = train.TrainConfig(base_model=TINY, revision="none", epochs=40, batch_size=2, lr=3e-3, backbone_lr=3e-3,
                            fp16=False, num_workers=0, input_size=SIZE)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(train, "build_model", yolox.build_model)
        return train.fit(cfg, manifest, root, folder), folder


def test_the_shared_training_loop_trains_saves_and_reloads_it(trained):
    best, folder = trained
    rows = train.read_history(folder / "history.jsonl")
    assert len(rows) == 40 and rows[-1]["train_loss"] < 0.5 * rows[0]["train_loss"]
    assert all(r["skipped_updates"] == r["nonfinite_loss_steps"] == 0 for r in rows)
    model, meta = yolox.load_trained(best, TINY, "none")
    assert not model.training and meta["epoch"] == json.loads((folder / "best.json").read_text())["epoch"]


def test_one_broken_step_is_skipped_and_counted_and_training_goes_on(dataset, tmp_path, monkeypatch):
    root, manifest, coco = dataset
    (tmp_path / "annotations_val.json").write_text(json.dumps(coco))

    def build(cfg):
        model, calls = yolox.build_model(cfg), []

        def break_the_second_call(module, args, out):
            calls.append(1)
            return torch.full_like(out, float("nan")) if len(calls) == 2 else out

        model.head.obj_preds[0].register_forward_hook(break_the_second_call)
        return model

    monkeypatch.setattr(train, "build_model", build)
    cfg = train.TrainConfig(base_model=TINY, revision="none", epochs=1, batch_size=2, fp16=False, num_workers=0,
                            input_size=SIZE)
    train.fit(cfg, manifest, root, tmp_path)
    row = train.read_history(tmp_path / "history.jsonl")[0]
    assert (row["nonfinite_loss_steps"], row["updates"]) == (1, 2)


def test_the_onnx_file_keeps_the_same_detections(tmp_path):
    # Fixed weights, not the trained ones: after so short a training the scores can tie to the last digit, and then
    # rounding decides which of two overlapping boxes goes first. Here no two scores are close (checked below).
    photos = list(np.random.default_rng(0).random((8, 1, 3, SIZE, SIZE), dtype=np.float32))
    torch.manual_seed(8)
    model = yolox.new_model(TINY).train()
    for norm in (m for m in model.modules() if isinstance(m, torch.nn.BatchNorm2d)):
        norm.momentum = 1.0
    with torch.no_grad():
        for k in range(3):
            for layer in (model.head.obj_preds[k], model.head.cls_preds[k]):
                layer.weight.normal_(0, 0.2)
                layer.bias.zero_()
            model.head.reg_preds[k].weight.zero_()
            model.head.reg_preds[k].bias[2:] = 2.5  # every box 12 cells wide and tall: neighbours overlap
        model.head(model.neck(torch.from_numpy(np.concatenate(photos)) * 255.0))  # sets the averages: scores spread out
    model.eval()
    info = ex.export_onnx(model, tmp_path / "m.onnx", size=SIZE)
    assert info["sha256"] == hashlib.sha256((tmp_path / "m.onnx").read_bytes()).hexdigest()
    low = 1e-5  # compare every box but the filler
    report = ex.parity(model, tmp_path / "m.onnx", photos, threshold=low)
    assert report["failures"] == [] and report["detections_compared"] >= 8
    before = after = 0
    for photo in map(torch.from_numpy, photos):
        with torch.no_grad():
            _, obj, cls = model.head(model.neck(photo[:, [2, 1, 0]] * 255.0))[:3]
            logits = model(pixel_values=photo).logits
        best = (obj.sigmoid() * cls.sigmoid()).max(2).values
        assert best.sort().values.diff().min() > 1e-6  # no ties: far more than the two programs' rounding
        before += int(best.ge(low).sum())
        after += int(logits.sigmoid().max(2).values.ge(low).sum())
    assert after < before  # duplicates really were removed
