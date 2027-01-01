"""The six split v2 runs: their notebooks, the checker's extra rules and the one-time comparison. No torch, no GPU."""

import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import types
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("pycocotools")

import tools.compare_split_v2 as cs
import tools.verify_kaggle_run as vk
from tools import build_notebook as bn
from tools import colab_cells as cc
from tools import kaggle_cells as kc
from tools import kaggle_driver as kd

FIRST = "r50v5-split2-seed20261229"


@pytest.fixture(scope="module")
def manifest():
    return json.loads((bn.ROOT / "data" / "split_manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def val(manifest):
    return [r for r in manifest["images"] if r["split"] == "val"]


@pytest.fixture(scope="module")
def notebooks():
    return {v: json.loads(bn.committed_path(v).read_bytes()) for v in bn.SPLIT2_VARIANTS}


def _cells(nb):
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


# ---------------------------------------------------------------- notebooks


def test_three_fixed_seeds_for_each_of_two_models_in_run_order():
    assert bn.SPLIT2_SEEDS == (20261229, 20261230, 20261231)
    assert list(bn.SPLIT2_VARIANTS) == [f"{m}-split2-seed{s}" for s in bn.SPLIT2_SEEDS for m in ("r50v5", "rfdetr-m")]
    used = {20261013, *bn.SEEDS}
    assert not used & set(bn.SPLIT2_SEEDS)  # no seed whose result is already known
    everything = bn.VARIANTS.values()
    for key in ("title", "slug", "run", "file"):
        counts = Counter(v[key] for v in everything if key in v)
        assert all(counts[v[key]] == 1 for v in bn.SPLIT2_VARIANTS.values()), key


def test_a_split_v2_run_changes_only_the_seed_and_the_split():
    for name, v in bn.SPLIT2_VARIANTS.items():
        edition, base = bn.kaggle_edition(name), bn.kaggle_edition(f"{v['source']}-kaggle")
        assert (edition.pop("seed"), edition.pop("split")) == (v["seed"], 2)
        assert edition.pop("split_sizes") == bn.SPLIT2_SIZES
        assert {**edition, "variant": None} == {**base, "variant": None}
        assert edition["threshold"] == 0.48


def test_the_notebooks_train_on_split_v2_and_never_evaluate_the_test_split(notebooks):
    for name, nb in notebooks.items():
        cells = _cells(nb)
        assert "test-look" not in cells and "annotations_test" not in cells["data"]
        assert bn.SPLIT2_DATA_COMMIT in cells["data"] and bn.DATA_COMMIT not in cells["data"]
        for path in bn.SPLIT2_DATA:
            assert hashlib.sha256(path.read_bytes()).hexdigest() in cells["data"], path.name
        assert "'split_sizes': {'train': 4932, 'val': 253, 'test': 252}" in cells["paths"]
        assert f"training seed {bn.VARIANTS[name]['seed']} and a per-epoch" in cells["fit-text"]
        assert "no capture session is in two splits" in cells["problem"]
        assert "embedded labels" not in cells["problem"]
        assert "families are independent" not in cells["problem"] and "split v2" in cells["interpret"]
        table = json.loads((bn.committed_path(name).parent / "declaration.json").read_text(encoding="utf-8"))["embedded"]
        assert not any("split-v1" in p or p == "tools/export_onnx.py" for p in table)


def test_the_runs_are_colab_notebooks_with_the_editions_training_side(notebooks):
    for name, nb in notebooks.items():
        cells, base = _cells(nb), _cells(json.loads(bn.committed_path(f"{bn.VARIANTS[name]['source']}-kaggle").read_bytes()))
        code = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"
                         and not c["id"].startswith(("module-", "lock")))
        assert "/kaggle/" not in code and "phone-verified" not in code and "Settings > Accelerator" not in code
        assert "on Kaggle" not in cells["runtime"] and nb["metadata"]["colab"] == {"gpuType": "T4"}
        for same in ("lock", "env-log", "validate", "fit", "evaluate", "export", "reload", "inference", "summary"):
            assert cells[same] == base[same], same  # the locked packages and every stage call
        assert cells["carrier"] == base["carrier"].replace("Kaggle\\'s own", "Colab\\'s own")
        order = [c["id"] for c in nb["cells"]]
        assert order.index("runtime") < order.index("paths") < order.index("drive") < order.index("carrier")
        assert order.index("validate") < order.index("resume") < order.index("fit")
        assert order.index("summary") < order.index("save")
        folder = bn.committed_path(name).parent
        assert sorted(p.name for p in folder.iterdir()) == ["declaration.json", bn.VARIANTS[name]["file"]]
        declared = json.loads((folder / "declaration.json").read_text(encoding="utf-8"))
        assert declared["colab"] == {"accelerator": "T4"} and "kaggle" not in declared
        assert "tools/colab_cells.py" in declared["generator"]


def test_a_changed_shared_text_cannot_pass_unnoticed():
    assert cc._swap("a b", ("a", "c")) == "c b"
    for text in ("b", "a a"):
        with pytest.raises(ValueError, match="expected once"):
            cc._swap(text, ("a", "c"))


def _run_cell(source, scope):
    exec(source, scope)  # noqa: S102  (the notebook's own cell)


def _redirect(source, tmp_path):
    """A cell's source with the runtime's folders moved under tmp_path."""
    root = tmp_path.as_posix()
    return source.replace("/content/", f"{root}/content/").replace(f"'{kc.WORK}'", f"'{root}/work'")


def test_the_notebook_runs_only_with_an_empty_run_folder(notebooks, tmp_path):
    source = _redirect(_cells(notebooks[FIRST])["paths"], tmp_path)
    scope = {}
    _run_cell(source, scope)
    _run_cell(source, {})  # nothing has been written yet, so running the cell twice is harmless
    (tmp_path / "content" / "runs" / bn.VARIANTS[FIRST]["run"] / "last.pt").write_text("checkpoint")
    with pytest.raises(RuntimeError, match="new session"):
        _run_cell(source, {})
    assert scope["EDITION"] == bn.kaggle_edition(FIRST)


def test_every_attempt_gets_its_own_drive_folder_before_training(notebooks, tmp_path):
    cells = _cells(notebooks[FIRST])
    (tmp_path / "content" / "drive" / "MyDrive").mkdir(parents=True)
    scope = {"GPUS": ["Tesla T4"]}
    _run_cell(_redirect(cells["paths"], tmp_path), scope)
    _run_cell(_redirect(cells["drive"], tmp_path), scope)
    [started] = json.loads((scope["ATTEMPT_DIR"] / "sessions.json").read_text())
    assert (started["variant"], started["seed"], started["gpu"]) == (FIRST, 20261229, "Tesla T4")
    assert started["first_epoch"] == 0 and scope["RESUME_COPY"] is None
    assert scope["ATTEMPT_DIR"].parent == tmp_path / "content/drive/MyDrive/rice-pest-detector/split-v2-runs" / \
        bn.VARIANTS[FIRST]["run"]


def _session(cells, tmp_path):
    """The cells before training, in a new session: an empty machine and the same Drive."""
    shutil.rmtree(tmp_path / "content" / "runs", ignore_errors=True)
    (tmp_path / "content" / "drive" / "MyDrive").mkdir(parents=True, exist_ok=True)
    scope = {"GPUS": ["Tesla T4"], "shutil": shutil}
    for cell in ("paths", "drive", "resume"):
        _run_cell(_redirect(cells[cell], tmp_path), scope)
    return scope


def _copy(attempt, epoch, broken=False):
    folder = attempt / "resume" / f"epoch-{epoch:02d}"
    folder.mkdir(parents=True)
    for name in kd.RESUME_FILES:
        (folder / name).write_text(f"{name} after epoch {epoch}")
    (folder / "sessions.json").write_text(json.dumps([{"first_epoch": 0, "kept with": epoch}]))
    hashes = {name: kd.sha256_file(folder / name) for name in (*kd.RESUME_FILES, "sessions.json")}
    (folder / "complete.json").write_text(json.dumps(hashes))
    if broken:
        (folder / "last.pt").write_text("cut short")


def test_an_unfinished_attempt_continues_from_its_newest_complete_copy(notebooks, tmp_path, monkeypatch):
    cells, clock = _cells(notebooks[FIRST]), iter(range(10, 60))
    real = datetime.datetime

    class Clock(real):
        @classmethod
        def now(cls, tz=None):
            return real(2026, 12, 30, 1, 0, next(clock), tzinfo=tz)

    monkeypatch.setattr(datetime, "datetime", Clock)
    run_dir = tmp_path / "content" / "runs" / bn.VARIANTS[FIRST]["run"]
    first = _session(cells, tmp_path)["ATTEMPT_DIR"]
    second = _session(cells, tmp_path)["ATTEMPT_DIR"]
    assert second != first  # it stopped before any copy: a new attempt, from the beginning
    _copy(second, 4)
    _copy(second, 9, broken=True)
    scope = _session(cells, tmp_path)
    assert scope["ATTEMPT_DIR"] == second and scope["RESUME_COPY"].name == "epoch-04"
    assert (run_dir / "last.pt").read_text() == "last.pt after epoch 4"
    assert json.loads((run_dir / "resume.json").read_text())["resumed"] is True
    assert [s["first_epoch"] for s in json.loads((run_dir / "sessions.json").read_text())] == [0, 5]
    (second / "sessions.json").write_text("[{cut sh")
    assert _session(cells, tmp_path)["SESSIONS"][0] == {"first_epoch": 0, "kept with": 4}
    kept = second / "resume" / "epoch-04"
    longer = [{"first_epoch": 0}, {"first_epoch": 5}]  # the copy reached Drive before the attempt's own list
    (kept / "sessions.json").write_text(json.dumps(longer))
    hashes = json.loads((kept / "complete.json").read_text())
    (kept / "complete.json").write_text(json.dumps({**hashes, "sessions.json": kd.sha256_file(kept / "sessions.json")}))
    (second / "sessions.json").write_text(json.dumps(longer[:1]))
    assert _session(cells, tmp_path)["SESSIONS"][:-1] == longer
    (kept / "complete.json").write_text("5")
    (second / "run_summary.json").write_text("{}")
    (second / "saved.json").write_text(json.dumps({"run_summary.json": "hash of the whole file"}))
    _copy(second, 39)  # it stopped while the results were being uploaded
    scope = _session(cells, tmp_path)
    assert scope["ATTEMPT_DIR"] == second and scope["SESSIONS"][-1]["first_epoch"] == 40
    (second / "saved.json").write_text(json.dumps({"run_summary.json": kd.sha256_file(second / "run_summary.json")}))
    assert _session(cells, tmp_path)["ATTEMPT_DIR"] not in (first, second)  # a finished attempt is never continued
    assert not (run_dir / "last.pt").exists()


def _save(tmp_path, attempt):
    scope = {"json": json, "Path": Path, "RUN_DIR": str(tmp_path / "run"), "ATTEMPT_DIR": attempt,
             "shutil": shutil, "_sha256": kd.sha256_file}
    _run_cell(cc.SAVE_SOURCE, scope)


def test_the_outputs_are_copied_to_drive_and_a_failed_copy_does_not_stop_the_run(tmp_path, capsys, monkeypatch):
    run, attempt = tmp_path / "run", tmp_path / "attempt"
    run.mkdir()
    attempt.mkdir()
    calls = []
    colab = types.ModuleType("google.colab")
    colab.drive = types.SimpleNamespace(flush_and_unmount=lambda timeout_ms: calls.append(timeout_ms))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    required = re.search(r"REQUIRED = (\([^)]*\))", cc.SAVE_SOURCE).group(1)
    required = set(re.findall(r"'([^']+)'", required))
    assert required == set(vk.EXPECTED_OUTPUTS) - set(vk.ONNX_OUTPUTS) | {"config.json", "sessions.json"}  # what the checker needs
    for name in (required | {"last.pt"}) - {"val_detections.json"}:
        (run / name).write_text(name)
    _save(tmp_path, attempt)
    assert "NOT SAVED TO DRIVE" in (out := capsys.readouterr().out) and "val_detections.json" in out
    assert not calls and not list(attempt.iterdir())  # an incomplete run is not marked as saved
    (run / "val_detections.json").write_text("{}")
    _copy(attempt, 39)
    (attempt / "model.onnx").write_text("from a session that ended while saving")
    _save(tmp_path, attempt)
    assert "8 files copied" in capsys.readouterr().out and calls == [1_800_000]
    assert {p.name for p in attempt.iterdir()} == required | {"saved.json", "resume"}
    assert json.loads((attempt / "saved.json").read_text())["best.pt"] == kd.sha256_file(run / "best.pt")
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the folder should be")
    _save(tmp_path, blocked)  # no exception: an error output would fail a finished run
    assert "NOT SAVED TO DRIVE" in capsys.readouterr().out


def test_the_dataset_is_taken_from_drive_when_it_is_there(tmp_path):
    calls = []
    _run_cell(cc.FETCH_SOURCE, {"run_stage": lambda *a: calls.append(a)})
    assert calls == [("fetch", "--input-root", "/content/drive/MyDrive/rice-pest-detector")]


def test_the_frozen_package_is_the_whole_package(notebooks):
    frozen = {p.name for p in (bn.SPLIT2_FROZEN / "rice_pest_detector").glob("*.py")}
    assert {"train.py", "metrics.py", "infer.py", "sessions.py", "__init__.py"} <= frozen
    written = "\n".join(_cells(notebooks[FIRST]).values())
    assert all(f"%%writefile {kc.WORK}/rice_pest_detector/{n}\n" in written for n in frozen)


def test_the_driver_accepts_split_v2_only_with_the_wrapper(manifest, monkeypatch, tmp_path):
    assert any("split sizes" in p for p in kd.validation_problems(manifest)[1])
    monkeypatch.setattr(kd, "SPLIT_SIZES", bn.SPLIT2_SIZES)
    assert kd.validation_problems(manifest)[1] == []

    pytest.importorskip("torch")
    (tmp_path / "edition.json").write_text(json.dumps({"seed": 20261229, "split_sizes": bn.SPLIT2_SIZES}))
    (tmp_path / "kaggle_driver.py").write_text(
        "import dataclasses\nSPLIT_SIZES = {'train': 4948}\nSTAGES = dict.fromkeys(('export', 'reload', 'inference', 'summary'))\n"
        "@dataclasses.dataclass\nclass Cfg:\n    seed: int = 20261013\n"
        "def train_config(edition):\n    return Cfg()\n"
        "def main():\n    print('ran with', train_config({}).seed, SPLIT_SIZES['train'])\n    return 0\n")
    (tmp_path / "seed_driver.py").write_text(kc.SPLIT2_DRIVER_SOURCE.split("\n", 1)[1])
    out = subprocess.run([sys.executable, str(tmp_path / "seed_driver.py")], check=False, capture_output=True,
                         text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert "ran with 20261229 4932" in out.stdout


# ---------------------------------------------------------------- checker


@pytest.fixture(scope="module")
def perfect(val):
    """Detections equal to the labels, and the numbers the metric code gives for them on split v2."""
    coco = json.loads((bn.ROOT / "data" / "annotations_val.json").read_text(encoding="utf-8"))
    images = {i["id"]: {"image_id": i["id"], "file": i["file_name"], "detections": []} for i in coco["images"]}
    for a in coco["annotations"]:
        images[a["image_id"]]["detections"].append({"category_id": a["category_id"], "score": 0.9, "bbox": a["bbox"]})
    dets = {"threshold": 0.48, "score_floor": 0.0, "images": list(images.values())}
    return dets, vk.recompute(dets, {"images": val}, coco)


def sound_run(variant, tmp_path, perfect, val, manifest):
    """A complete, sound split v2 run folder as a finished session leaves it."""
    dets, numbers = perfect
    gpu = "NVIDIA RTX A5000" if bn.is_yolox(variant) else "Tesla T4"
    decl = json.loads((bn.committed_path(variant).parent / "declaration.json").read_text(encoding="utf-8"))
    edition = bn.kaggle_edition(variant)
    folder = tmp_path / "runs" / variant
    folder.mkdir(parents=True)
    shutil.copy(bn.committed_path(variant), folder / "executed.ipynb")
    reload_check = {"photos": kd.RELOAD_PHOTOS, "detections_compared": 400, "max_score_diff": 1e-4, "min_iou": 0.999,
                    **vk.RELOAD_TOLERANCES, "score_tolerance_enforced": True, "failures": [], "verdict": "PASS",
                    "threshold": 0.48, "files": [r["file"] for r in val[:kd.RELOAD_PHOTOS]]}
    experiment = {"manifest_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
                  "annotations_val_sha256": kd.sha256_file(bn.ROOT / "data" / "annotations_val.json")}
    files = {"val_detections.json": dets, "reload_check.json": reload_check, "val_metrics.json": {}, "best.json": {},
             "export_record.json": {}, "reload_onnx_detections.json": {}, "predictions_val_sample.csv": {},
             "best.pt": {}, "model.onnx": {},
             "sessions.json": [{"variant": variant, "seed": 20261229, "gpu": gpu, "first_epoch": 0,
                                "started_utc": "20261230T010000Z"}],
             "config.json": {**{k: edition[k] for k in ("base_model", "revision", "epochs", "batch_size",
                                                        "input_size", "seed", "fp16") if k in edition}, "experiment": experiment}}
    for name, body in files.items():
        (folder / name).write_text(json.dumps(body), encoding="utf-8")
    (folder / "history.jsonl").write_text("".join(json.dumps({"epoch": e}) + "\n" for e in range(40)))
    summary = {"status": "PASS", "environment": {"lock_sha256": decl["lock"]["sha256"]},
               "runtime": {"gpu": gpu}, "durations_s": {"total": 25000}, "validation": numbers,
               "training": {"best_epoch": 2, "best_val_map50_species": numbers["map50_species"], "resumed": False},
               "artifacts": {n: {"sha256": kd.sha256_file(folder / n)} for n in vk.REQUIRED_ARTIFACTS},
               "reload_check": {k: reload_check[k] for k in ("photos", "detections_compared", "verdict")},
               "test_look": "skipped"}
    (folder / "run_summary.json").write_text(json.dumps(summary))
    return folder, decl


@pytest.fixture
def run(tmp_path, perfect, val, manifest):
    return sound_run(FIRST, tmp_path, perfect, val, manifest)


def _change(path, change):
    body = json.loads(path.read_text(encoding="utf-8"))
    change(body)
    path.write_text(json.dumps(body), encoding="utf-8")


def test_a_sound_run_is_verified_and_its_figures_are_withheld(run, perfect):
    folder, decl = run
    result = vk.verify(folder, decl)
    assert result["verdict"] == "VERIFIED-REMOTE", result["findings"]
    assert result["seed"] == 20261229 and result["split_v2_check"] == [] and result["comparisons"] == []
    assert result["val_detections_sha256"] == kd.sha256_file(folder / "val_detections.json")
    assert result["platform"] == "colab" and "kernel" not in result
    text = json.dumps(result)
    assert "withheld" in text and "count_accuracy" not in text and "map50" not in text


@pytest.mark.parametrize("name, change, finding", [
    ("config.json", lambda c: c.update(seed=20261013), "seed 20261013"),
    ("config.json", lambda c: c.update(epochs=30), "epochs 30"),
    ("config.json", lambda c: c["experiment"].update(manifest_sha256="0"), "another split manifest"),
    ("config.json", lambda c: c["experiment"].update(annotations_val_sha256="0"), "other validation annotations"),
    ("config.json", lambda c: c.pop("experiment"), "unreadable"),
    ("run_summary.json", lambda s: s["training"].update(resumed=True), "resumed"),
    ("sessions.json", lambda s: s.append({**s[0], "first_epoch": 5}), "resumed is False"),
    ("sessions.json", lambda s: s[0].update(first_epoch=5), "start at epochs [5]"),
    ("sessions.json", lambda s: s[0].update(first_epoch=False), "start at epochs [False]"),
    ("sessions.json", lambda s: s[0].update(started_utc=None), "session start times"),
    ("sessions.json", lambda s: s[0].update(gpu="Tesla L4"), "did not use the required T4"),
    ("sessions.json", lambda s: s[0].update(seed=20261230), "another run"),
    ("sessions.json", lambda s: s.clear(), "sessions.json unreadable"),
    ("run_summary.json", lambda s: s.update(test_look="ran (reproduction)"), "test look"),
    ("val_detections.json", lambda d: d.update(score_floor=0.3), "every detection"),
    ("val_detections.json", lambda d: d["images"].pop(), "each validation photo once"),
    ("val_detections.json", lambda d: d["images"].append(d["images"][0]), "each validation photo once"),
])
def test_an_unsound_run_fails(run, name, change, finding):
    folder, decl = run
    _change(folder / name, change)
    result = vk.verify(folder, decl)
    assert result["verdict"] == "FAILED" and any(finding in f for f in result["findings"]), result["findings"]


def test_a_continued_run_is_verified_and_its_sessions_are_recorded(run):
    folder, decl = run
    _change(folder / "sessions.json", lambda s: s.extend({**s[0], "first_epoch": e} for e in (15, 15, 40)))
    _change(folder / "run_summary.json", lambda s: s["training"].update(resumed=True))
    result = vk.verify(folder, decl)
    assert result["verdict"] == "VERIFIED-REMOTE", result["findings"]
    assert [s["first_epoch"] for s in result["sessions"]] == [0, 15, 15, 40]
    (folder / "sessions.json").unlink()
    assert "sessions.json unreadable" in " ".join(vk.verify(folder, decl)["findings"])
    (folder / "config.json").unlink()
    result = vk.verify(folder, decl)
    assert result["verdict"] == "FAILED" and result["sessions"] is None


def test_a_run_that_stopped_early_or_used_another_threshold_fails(run):
    folder, decl = run
    lines = (folder / "history.jsonl").read_text().splitlines(keepends=True)
    (folder / "history.jsonl").write_text("".join(lines[:-1]))
    _change(folder / "val_detections.json", lambda d: d.update(threshold=0.5))
    findings = " ".join(vk.verify(folder, decl)["findings"])
    assert "epochs 0 to 39" in findings and "threshold 0.5, declared 0.48" in findings


def _failed_export(folder):
    """What the notebook leaves when the export stops: no ONNX files, a FAIL reload report, a FAIL summary."""
    for name in vk.ONNX_OUTPUTS:
        (folder / name).unlink()
    report = {"photos": 0, "detections_compared": 0, "max_score_diff": None, "min_iou": None,
              "score_tolerance_enforced": None, "verdict": "FAIL"}
    (folder / "reload_check.json").write_text(json.dumps(report))
    _change(folder / "run_summary.json", lambda s: s.update(
        status="FAIL", reload_check=report, artifacts={**s["artifacts"], "model.onnx": None}))


def test_an_onnx_problem_is_recorded_and_does_not_fail_the_run(run):
    folder, decl = run
    _failed_export(folder)
    result = vk.verify(folder, decl)
    assert result["verdict"] == "VERIFIED-REMOTE", result["findings"]
    assert "missing output: model.onnx" in result["onnx_problems"]
    assert any(p.startswith("reload check") for p in result["onnx_problems"])
    _change(folder / "config.json", lambda c: c.update(seed=1))  # a real failure still fails it
    assert vk.verify(folder, decl)["verdict"] == "FAILED"


def test_a_recorded_onnx_file_that_is_not_in_the_folder_is_reported(run):
    folder, decl = run
    (folder / "model.onnx").unlink()
    result = vk.verify(folder, decl)
    assert result["verdict"] == "VERIFIED-REMOTE" and result["artifacts"]["model.onnx"] == "missing"
    assert result["onnx_problems"] == ["missing output: model.onnx"]


@pytest.mark.parametrize("spoil", [
    lambda f: (f / "model.onnx").write_text("changed"),  # a file that is not the recorded one
    lambda f: (f / "best.pt").unlink(),
    lambda f: (f / "val_detections.json").unlink(),
    lambda f: _change(f / "run_summary.json", lambda s: s.update(status="STOPPED")),
])
def test_other_file_problems_still_fail_the_run(run, spoil):
    folder, decl = run
    spoil(folder)
    if not (folder / "best.pt").exists():
        assert "missing outputs: best.pt" in vk.verify(folder, decl)["findings"]
    else:
        assert vk.verify(folder, decl)["verdict"] == "FAILED"


def test_the_wrapper_records_an_onnx_problem_and_finishes(tmp_path):
    pytest.importorskip("torch")
    (tmp_path / "edition.json").write_text(json.dumps({"seed": 1, "split_sizes": bn.SPLIT2_SIZES}))
    (tmp_path / "kaggle_driver.py").write_text(
        "import json, pathlib, sys\nSPLIT_SIZES = {}\n"
        "class Ctx:\n    run_dir = pathlib.Path(sys.argv[2])\n"
        "def train_config(edition):\n    return None\n"
        "def boom(ctx):\n    raise RuntimeError('no kernel')\n"
        "def fit(ctx):\n    raise RuntimeError('out of memory')\n"
        "def summary(ctx):\n"
        "    report = json.loads((ctx.run_dir / 'reload_check.json').read_text())\n"
        "    (ctx.run_dir / 'run_summary.json').write_text(json.dumps({'status': report['verdict']}))\n"
        "    raise SystemExit('status FAIL')\n"
        "STAGES = {'fit': fit, 'export': boom, 'reload': boom, 'inference': boom, 'summary': summary}\n"
        "def main():\n    STAGES[sys.argv[1]](Ctx())\n    return 0\n")
    (tmp_path / "seed_driver.py").write_text(kc.SPLIT2_DRIVER_SOURCE.split("\n", 1)[1])
    code = {s: subprocess.run([sys.executable, str(tmp_path / "seed_driver.py"), s, str(tmp_path)], check=False,
                              capture_output=True, text=True, timeout=300).returncode
            for s in ("fit", "export", "reload", "summary")}
    assert code["fit"] != 0 and (code["export"], code["reload"], code["summary"]) == (0, 0, 0)
    assert [p["stage"] for p in json.loads((tmp_path / "onnx_problems.json").read_text())] == ["export", "reload"]
    assert json.loads((tmp_path / "run_summary.json").read_text()) == {"status": "FAIL"}


def test_the_record_goes_to_the_split_v2_folder_by_default(run, tmp_path, monkeypatch):
    folder, _ = run
    monkeypatch.setattr(vk, "SPLIT2_RECORDS", tmp_path / "records")
    ledger = tmp_path / "LEDGER.md"
    ledger.write_text(vk.LEDGER_HEADER + "\n")
    assert vk.main([str(folder), "--declaration", str(bn.committed_path(FIRST).parent / "declaration.json"),
                    "--ledger", str(ledger)]) == 0
    row = vk.ledger_rows(ledger.read_text(encoding="utf-8"))[0]
    assert (row["version"], row["evidence"]) == ("Colab", f"../split-v2-runs/{FIRST}-verification.json")
    assert json.loads(vk.split2_record(FIRST).read_text())["variant"] == FIRST


# ---------------------------------------------------------------- comparison


@pytest.fixture
def six(tmp_path, perfect, monkeypatch):
    """Six run folders with the same perfect detections, each with a passing record."""
    monkeypatch.setattr(vk, "SPLIT2_RECORDS", tmp_path / "records")
    (tmp_path / "records").mkdir()
    for variant, v in bn.SPLIT2_VARIANTS.items():
        path = tmp_path / "runs" / variant / "val_detections.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(perfect[0]))
        vk.split2_record(variant).write_text(json.dumps(
            {"variant": variant, "seed": v["seed"], "verdict": "VERIFIED", "val_detections_sha256": kd.sha256_file(path)}))
    return tmp_path


def test_nothing_is_shown_until_all_six_runs_are_verified(six, capsys):
    args = ["--runs", str(six / "runs"), "--out", str(six / "comparison.json")]
    last, first = list(bn.SPLIT2_VARIANTS)[-1], FIRST
    record, detections = vk.split2_record(last), six / "runs" / first / "val_detections.json"
    good_record, good_detections = record.read_text(), detections.read_text()
    for spoil in (lambda: record.unlink(), lambda: _change(record, lambda r: r.update(verdict="FAILED")),
                  lambda: _change(record, lambda r: r.update(seed=1)),
                  lambda: detections.write_text(good_detections + " ")):
        spoil()
        with pytest.raises(SystemExit, match="no figure is shown"):
            cs.main(args)
        assert capsys.readouterr().out == "" and not (six / "comparison.json").exists()
        record.write_text(good_record)
        detections.write_text(good_detections)
    assert cs.main(args) == 0
    result = json.loads((six / "comparison.json").read_text())
    assert [r["variant"] for r in result["runs"]] == list(bn.SPLIT2_VARIANTS)
    assert result["j1"]["mean_count_accuracy"] == 1.0 and result["j5"]["mean"] == 0.0
    assert (result["photos"], result["sessions"], result["j5"]["df"]) == (253, 45, 44)
    assert ".jpg" not in json.dumps(result)  # no photo names in the public record


def test_out_of_fold_keeps_a_session_in_one_fold_and_never_uses_a_photo_to_choose_its_own_threshold(monkeypatch):
    sessions = [f"s{i // 3}" for i in range(30)]
    images = [{"refs": {"RBB": 1, "WSB": 0}, "dets": [{"class_id": 0, "score": 0.4}], "id": i} for i in range(30)]
    seen = []
    monkeypatch.setattr(cs, "choose_threshold", lambda train, grid: seen.append({im["id"] for im in train}) or (0.3, []))
    right, thresholds = cs.out_of_fold(images, sessions)
    assert right.tolist() == [1.0] * 30 and thresholds == [0.3] * 5
    held = [set(range(30)) - s for s in seen]
    assert sorted(i for h in held for i in h) == list(range(30))
    assert all(len({sessions[i] for i in h} & {sessions[i] for i in s}) == 0 for h, s in zip(held, seen, strict=True))


def test_the_wider_search_is_a_separate_reading_that_only_extends_the_grid():
    assert cs.WIDE_GRID[:len(cs.GRID)].tolist() == pytest.approx(list(cs.GRID)) and max(cs.WIDE_GRID) == 0.8
    # One real insect at 0.9 and one false one at 0.6 a photo: only a threshold above 0.50 counts right.
    images = [{"refs": {"RBB": 1, "WSB": 0}, "dets": [{"class_id": 0, "score": 0.9}, *[{"class_id": 0, "score": 0.6}] * 3]}
              for _ in range(20)]
    sessions = [f"s{i}" for i in range(20)]
    assert cs.out_of_fold(images, sessions)[0].mean() == 0.0
    right, thresholds = cs.out_of_fold(images, sessions, cs.WIDE_GRID)
    assert right.mean() == 1.0 and min(thresholds) > 0.5


def test_the_interval_is_the_paired_t_interval_when_every_photo_is_its_own_session():
    from scipy.stats import t

    diff = np.array([0.0, 1.0, -1 / 3, 1 / 3, 0.0, 2 / 3])
    got = cs.clustered_interval(diff, [f"s{i}" for i in range(6)])
    half = t.ppf(0.975, 5) * diff.std(ddof=1) / 6 ** 0.5
    assert got["df"] == 5 and got["low"] == pytest.approx(diff.mean() - half) and got["high"] == pytest.approx(diff.mean() + half)
    wide = cs.clustered_interval(np.repeat(diff, 4), [f"s{i}" for i in range(6) for _ in range(4)])
    assert wide["high"] == pytest.approx(got["high"])  # four copies of a photo in one session add no information


@pytest.mark.parametrize("mean, reading", [(0.79, "as predicted"), (0.804, "as predicted"), (0.807, "undecided"),
                                           (0.81, "refuted"), (0.9, "refuted")])
def test_j1_is_read_by_the_rule_written_before_the_runs(mean, reading):
    assert cs.j1_reading(mean) == reading


def test_j5_never_reads_an_interval_with_zero_as_equal():
    assert "not shown to differ" in cs.j5_reading({"low": -0.02, "high": 0.03})
    assert cs.j5_reading({"low": 0.01, "high": 0.03}).startswith("r50-v5")
    assert cs.j5_reading({"low": -0.03, "high": -0.01}).startswith("RF-DETR-M")
