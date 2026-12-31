"""The three YOLOX-L runs on split v2: their notebooks, a tiny run through the notebook's own cells, the comparison."""

import json
from collections import Counter

import pytest

pytest.importorskip("pycocotools")

import test_split_v2_resume as resume
from test_split_v2_resume import photos  # noqa: F401  (a fixture)
from test_split_v2_runs import manifest, perfect, val  # noqa: F401  (fixtures)

import tools.compare_yolox as cy
import tools.verify_kaggle_run as vk
from tools import build_notebook as bn
from tools import kaggle_driver as kd

FIRST = "yolox-l-split2-seed20261229"
TINY = ("'yolox-l'", "'__tiny_yolox__'")


def _cells(variant):
    nb = json.loads(bn.committed_path(variant).read_bytes())
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def test_the_runs_use_the_r50_v5_recipe_seeds_and_split():
    assert list(bn.YOLOX_VARIANTS) == [f"yolox-l-split2-seed{s}" for s in bn.SPLIT2_SEEDS]
    for name, v in bn.YOLOX_VARIANTS.items():
        ours, r50 = bn.kaggle_edition(name), bn.kaggle_edition(f"r50v5-split2-seed{v['seed']}")
        differs = {k for k in r50 if ours[k] != r50[k]}
        assert ours.keys() == r50.keys() and differs == {"variant", "model_id", "base_model", "revision"}
        for key in ("title", "slug", "run", "file"):
            assert Counter(x[key] for x in bn.VARIANTS.values() if key in x)[v[key]] == 1, key


def test_the_notebooks_differ_from_the_six_runs_only_in_the_model_and_the_wording():
    for name, v in bn.YOLOX_VARIANTS.items():
        ours, r50 = _cells(name), _cells(f"r50v5-split2-seed{v['seed']}")
        text = {"intro", "seed-run", "problem", "fit-text", "interpret", "references"}
        same = [k for k in r50 if k not in text | {"paths", "drive", "carried", "seed-driver"} and not k.startswith("module-")]
        assert ours.keys() - r50.keys() == {"module-13"} and all(ours[k] == r50[k] for k in same)
        assert ours["drive"].replace("run-yolox-l-split2", "run-r50v5-split2") == r50["drive"]
        files = lambda cells: {s.split("\n", 1)[0]: s for k, s in cells.items() if k.startswith("module-")}
        extra = files(ours).items() - files(r50).items()
        assert [head for head, _ in extra] == ["%%writefile /tmp/rpd/rice_pest_detector/yolox.py"]
        assert "test-look" not in ours and "annotations_test" not in ours["data"]
        assert "Hungarian" not in ours["fit-text"] and "300 queries" not in ours["fit-text"]
        declared = json.loads((bn.committed_path(name).parent / "declaration.json").read_text(encoding="utf-8"))
        assert "tools/yolox_cells.py" in declared["generator"] and "manifest" not in declared["model"]
        assert "notebooks/split-v2/yolox/yolox.py" in declared["embedded"]


@pytest.mark.torch
def test_the_notebook_trains_continues_and_exports_a_tiny_yolox(photos, tmp_path):  # noqa: F811
    pytest.importorskip("transformers")
    cells = _cells(FIRST)
    whole = resume._session(cells, tmp_path / "whole", photos, *TINY)
    assert "resumed at epoch" not in resume._train(tmp_path / "whole", whole)
    root = tmp_path / "cut"
    cut = resume._session(cells, root, photos, *TINY)
    assert resume.AFTER_THE_COPY in resume._train(root, cut, kill_at=resume.AFTER_THE_COPY)
    again = resume._session(cells, root, photos, *TINY)
    assert "resumed at epoch 2" in resume._train(root, again)
    resume._assert_same_training(whole, again)

    folder = again["Path"](again["RUN_DIR"])
    state = pytest.importorskip("torch").load(folder / "best.pt", map_location="cpu", weights_only=True)["model"]
    assert any(k.startswith("neck.backbone.dark2") for k in state)  # YOLOX was trained, not the driver's own model
    for stage in ("evaluate", "export", "reload"):
        resume._train(root, again, stage=stage)
    assert (folder / "model.onnx").is_file() and (folder / "val_detections.json").is_file()
    report = json.loads((folder / "reload_check.json").read_text())
    assert report["files"] and all(p["paired"] for p in report["per_photo"])


@pytest.fixture
def six(tmp_path, perfect, monkeypatch):  # noqa: F811
    monkeypatch.setattr(vk, "SPLIT2_RECORDS", tmp_path / "records")
    (tmp_path / "records").mkdir()
    for variant, v in cy.VARIANTS.items():
        path = tmp_path / "runs" / variant / "val_detections.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(perfect[0]))
        vk.split2_record(variant).write_text(json.dumps(
            {"variant": variant, "seed": v["seed"], "verdict": "VERIFIED", "val_detections_sha256": kd.sha256_file(path)}))
    return tmp_path


def test_the_comparison_shows_nothing_until_all_six_runs_are_verified(six, capsys):
    args = ["--runs", str(six / "runs"), "--out", str(six / "comparison.json")]
    record = vk.split2_record(FIRST)
    good = record.read_text()
    record.unlink()
    with pytest.raises(SystemExit, match="no figure is shown"):
        cy.main(args)
    assert capsys.readouterr().out == "" and not (six / "comparison.json").exists()
    record.write_text(good)
    assert cy.main(args) == 0
    result = json.loads((six / "comparison.json").read_text())
    assert result["mean_count_accuracy"] == {"r50v5": 1.0, "yolox-l": 1.0}
    assert (result["comparison"]["mean"], result["comparison"]["df"]) == (0.0, 44)
    assert ".jpg" not in json.dumps(result)


def test_the_difference_is_yolox_minus_r50_v5_and_the_reading_follows_its_interval(perfect, val):  # noqa: F811
    empty = {**perfect[0], "images": [{**i, "detections": []} for i in perfect[0]["images"]]}
    runs = {k: (perfect[0] if v["source"] == "r50v5" else empty) for k, v in cy.VARIANTS.items()}
    result = cy.compare(runs, val)
    assert result["comparison"]["mean"] < -0.5 and result["comparison"]["reading"].startswith("r50-v5 counts better")
    assert cy.reading({"low": 0.1, "high": 0.2}).startswith("YOLOX-L counts better")
    assert cy.reading({"low": 0.0, "high": 0.1}).startswith("not shown to differ")
    assert cy.reading({"low": -0.1, "high": 0.0}).startswith("not shown to differ")


def test_the_frozen_adapter_is_the_tested_one():
    """Until the runs are finished; a later change to src/ keeps the frozen copy and removes this test."""
    live = bn.ROOT / "src" / "rice_pest_detector" / "yolox.py"
    assert bn._text_bytes(live) == bn._text_bytes(bn.YOLOX_FROZEN)
