"""The three YOLOX-L runs on split v2: their notebooks, a tiny run through the notebook's own cells, the comparison."""

import json
import os
import re
import shutil
from collections import Counter

import pytest

pytest.importorskip("pycocotools")

import test_split_v2_resume as resume
from test_split_v2_resume import photos  # noqa: F401  (a fixture)
from test_split_v2_runs import _change, manifest, perfect, sound_run, val  # noqa: F401  (three are fixtures)

import tools.compare_yolox as cy
import tools.verify_kaggle_run as vk
import tools.yolox_cells as yc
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
        assert ours.keys() - r50.keys() == {"fp16"} and r50.keys() <= ours.keys()
        assert differs == {"variant", "model_id", "base_model", "revision"}
        for key in ("title", "slug", "run", "file"):
            assert Counter(x[key] for x in bn.VARIANTS.values() if key in x)[v[key]] == 1, key


def test_the_three_runs_share_one_precision_and_the_notebook_text_states_it():
    editions = [bn.kaggle_edition(name) for name in bn.YOLOX_VARIANTS]
    assert len({ed["fp16"] for ed in editions}) == 1
    assert "; fp16 autocast, with the label" in yc.fit_text({**editions[0], "fp16": True})
    full = yc.fit_text({**editions[0], "fp16": False})
    assert "full precision (float32)" in full and "fp16" not in full


def test_the_notebooks_differ_from_the_six_runs_only_in_the_model_the_machine_and_the_wording():
    for name, v in bn.YOLOX_VARIANTS.items():
        ours, r50 = _cells(name), _cells(f"r50v5-split2-seed{v['seed']}")
        text = {"intro", "seed-run", "problem", "fit-text", "interpret", "references"}
        machine = {"runtime", "paths", "drive", "carrier", "fetch", "resume", "save"}  # the GPU and where files are kept
        same = [k for k in r50 if k not in text | machine | {"carried", "seed-driver", "lock"} and not k.startswith("module-")]
        assert ours.keys() - r50.keys() == {"module-13"} and all(ours[k] == r50[k] for k in same)
        files = lambda cells: {s.split("\n", 1)[0]: s for k, s in cells.items() if k.startswith("module-")}
        for cells, lock in ((ours, bn.LOCK_PATH), (r50, bn.FINISHED_LOCK_PATH)):  # each carries its own package list
            assert cells["lock"].split("\n", 1) == ["%%writefile /tmp/rpd/requirements-kaggle.lock.txt",
                                                    lock.read_text(encoding="utf-8")]
        extra = files(ours).items() - files(r50).items()
        assert [head for head, _ in extra] == ["%%writefile /tmp/rpd/rice_pest_detector/yolox.py"]
        assert "test-look" not in ours and "annotations_test" not in ours["data"]
        assert "Hungarian" not in ours["fit-text"] and "300 queries" not in ours["fit-text"]
        declared = json.loads((bn.committed_path(name).parent / "declaration.json").read_text(encoding="utf-8"))
        assert "tools/yolox_cells.py" in declared["generator"] and "manifest" not in declared["model"]
        assert "notebooks/split-v2/yolox/yolox.py" in declared["embedded"]


def test_the_notebooks_name_the_runpod_machine_and_nothing_of_colab_or_drive():
    for name in bn.YOLOX_VARIANTS:
        nb = json.loads(bn.committed_path(name).read_bytes())
        assert "colab" not in nb["metadata"] and bn.committed_path(name).name.startswith("train_runpod_")
        cells = {k: s for k, s in _cells(name).items() if not k.startswith("module-")}
        for key, source in cells.items():
            if key not in ("lock", "did-not-work", "references"):  # a package list, and text about earlier models
                assert not re.search(r"colab|/content|\bdrive\b|T4(?! computes)", source, re.IGNORECASE), key
        assert "if 'RTX A5000' not in GPUS[0]:" in cells["runtime"] and "RTX A5000" in cells["intro"]
        declared = json.loads((bn.committed_path(name).parent / "declaration.json").read_text(encoding="utf-8"))
        assert declared["runpod"] == {"accelerator": "RTX A5000"} and "colab" not in declared


def test_float32_is_computed_as_on_the_t4_of_the_other_runs():
    driver = _cells(FIRST)["seed-driver"]
    before_training = driver[:driver.index("import kaggle_driver")]
    for setting in ("cudnn", "cuda.matmul"):
        assert f"torch.backends.{setting}.allow_tf32 = False" in before_training


def test_the_notebook_stops_without_attached_storage(tmp_path):
    runtime = _cells(FIRST)["runtime"].replace("'/workspace'", f"'{tmp_path.as_posix()}/workspace'")
    check = runtime[runtime.index("if not os.path.ismount("):]  # after the GPU and network checks
    assert check.index("raise RuntimeError") < check.index("disk_usage")
    for make in (lambda: None, (tmp_path / "workspace").mkdir):  # no folder, then a folder without storage
        make()
        with pytest.raises(RuntimeError, match="No storage is attached"):
            exec(check, {"os": os, "shutil": shutil})  # noqa: S102  (the notebook's own cell)


def test_the_outputs_are_copied_to_the_storage_and_a_failed_copy_does_not_stop_the_run(tmp_path, capsys, monkeypatch):
    synced = []
    monkeypatch.setattr(os, "sync", lambda: synced.append(True), raising=False)
    run, attempt = tmp_path / "run", tmp_path / "attempt"
    run.mkdir()
    attempt.mkdir()
    scope = {"json": json, "os": os, "Path": type(tmp_path), "RUN_DIR": str(run), "ATTEMPT_DIR": attempt,
             "shutil": shutil, "_sha256": kd.sha256_file}
    exec(yc.SAVE_SOURCE, scope)  # noqa: S102  (the notebook's own cell)
    assert "NOT SAVED TO /workspace" in capsys.readouterr().out and not synced
    for name in scope["REQUIRED"]:
        (run / name).write_text(name)
    exec(yc.SAVE_SOURCE, scope)  # noqa: S102
    assert "8 files copied" in capsys.readouterr().out and synced and (attempt / "saved.json").is_file()


def _full_precision(session):
    """The other value of the setting that the notebooks carry: it must reach the training code."""
    path = session["Path"](session["WORK"], "edition.json")
    path.write_text(json.dumps({**json.loads(path.read_text()), "fp16": False}))
    return session


@pytest.mark.torch
def test_the_notebook_trains_continues_and_exports_a_tiny_yolox(photos, tmp_path):  # noqa: F811
    pytest.importorskip("transformers")
    cells = _cells(FIRST)
    whole = _full_precision(resume._session(cells, tmp_path / "whole", photos, *TINY))
    assert "resumed at epoch" not in resume._train(tmp_path / "whole", whole)
    root = tmp_path / "cut"
    cut = _full_precision(resume._session(cells, root, photos, *TINY))
    assert resume.AFTER_THE_COPY in resume._train(root, cut, kill_at=resume.AFTER_THE_COPY)
    again = _full_precision(resume._session(cells, root, photos, *TINY))
    assert "resumed at epoch 2" in resume._train(root, again)
    resume._assert_same_training(whole, again)

    folder = again["Path"](again["RUN_DIR"])
    assert json.loads((folder / "config.json").read_text())["fp16"] is False  # the edition's setting was used
    state = pytest.importorskip("torch").load(folder / "best.pt", map_location="cpu", weights_only=True)["model"]
    assert any(k.startswith("neck.backbone.dark2") for k in state)  # YOLOX was trained, not the driver's own model
    edition = folder.parents[2] / "work" / "edition.json"  # six epochs give very low scores: compare all but the filler boxes
    edition.write_text(json.dumps({**json.loads(edition.read_text()), "threshold": 1e-5}))
    for stage in ("evaluate", "export", "reload"):
        resume._train(root, again, stage=stage)
    assert (folder / "model.onnx").is_file() and (folder / "val_detections.json").is_file()
    report = json.loads((folder / "reload_check.json").read_text())
    assert report["verdict"] == "PASS" and report["detections_compared"] > 0, report
    assert not (folder / "onnx_problems.json").exists()


def test_a_sound_run_is_verified_and_one_with_another_precision_fails(tmp_path, perfect, val, manifest):  # noqa: F811
    folder, declaration = sound_run(FIRST, tmp_path, perfect, val, manifest)
    result = vk.verify(folder, declaration)
    assert result["verdict"] == "VERIFIED-REMOTE", result["findings"]
    assert "withheld" in json.dumps(result) and "count_accuracy" not in json.dumps(result)
    assert result["platform"] == "runpod" and vk._row(result, "x.json")["version"] == "Runpod"
    _change(folder / "config.json", lambda c: c.update(fp16=not c["fp16"]))
    result = vk.verify(folder, declaration)
    assert result["verdict"] == "FAILED" and any("fp16" in f for f in result["findings"])


@pytest.mark.parametrize("name, change, finding", [
    ("sessions.json", lambda s: s[0].update(gpu="Tesla T4"), "a session did not use the required RTX A5000"),
    ("run_summary.json", lambda s: s["runtime"].update(gpu="Tesla T4"), "is not the required RTX A5000"),
])
def test_a_run_on_another_kind_of_gpu_fails(tmp_path, perfect, val, manifest, name, change, finding):  # noqa: F811
    folder, declaration = sound_run(FIRST, tmp_path, perfect, val, manifest)
    _change(folder / name, change)
    result = vk.verify(folder, declaration)
    assert result["verdict"] == "FAILED" and any(finding in f for f in result["findings"])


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
