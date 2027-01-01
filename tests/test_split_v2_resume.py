"""A split v2 run that is cut off and continued must end as the same run without the interruption.

The notebook's own cells and driver train a tiny model on synthetic photos, once straight through and once killed in
the middle and continued in a new session from the copy on (a stand-in for) Google Drive.
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

pytest.importorskip("pycocotools")

from synthetic_detection import make_dataset

import tools.verify_kaggle_run as vk
from rice_pest_detector.manifest import prepare
from tools import build_notebook as bn
from tools import kaggle_cells as kc

VARIANT = "r50v5-split2-seed20261229"
EPOCHS = 6
AFTER_THE_COPY = '{"epoch": 2,'  # printed when one more epoch has been trained than the copy holds


@pytest.fixture(scope="module")
def cells():
    nb = json.loads(bn.committed_path(VARIANT).read_bytes())
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def _write_modules(cells, work):
    """The package, export tool and driver, from the notebook's own %%writefile cells."""
    for name, source in cells.items():
        if name.startswith("module-"):
            head, body = source.split("\n", 1)
            target = work / head.removeprefix(f"%%writefile {kc.WORK}/")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")


def _session(cells, root, photos, model="'PekingU/rtdetr_r50vd'", tiny="'__tiny__'"):
    """A new machine with the same storage: run the cells before training, then put the data where fetch would."""
    shutil.rmtree(root / "content" / "runs", ignore_errors=True)
    shutil.rmtree(root / "tmp", ignore_errors=True)
    (root / "workspace").mkdir(parents=True, exist_ok=True)
    shutil.rmtree(root / "work", ignore_errors=True)
    (root / "content" / "drive" / "MyDrive").mkdir(parents=True, exist_ok=True)
    scope = {"GPUS": ["Tesla T4"], "shutil": shutil}

    def run(cell, *swaps):
        source = cells[cell].replace("/content/", f"{root.as_posix()}/content/").replace(
            f"'{kc.WORK}'", f"'{root.as_posix()}/work'").replace("'/tmp/runs/", f"'{root.as_posix()}/tmp/runs/").replace(
            "'/workspace", f"'{root.as_posix()}/workspace")
        for old, new in swaps:
            assert source.count(old) == 1, old
            source = source.replace(old, new)
        exec(source, scope)  # noqa: S102  (the notebook's own cell)

    run("paths", (f"'base_model': {model}", f"'base_model': {tiny}"), ("'epochs': 40", f"'epochs': {EPOCHS}"),
        ("'input_size': 640", "'input_size': 64"))
    run("drive", ("'every': 5", "'every': 2"))
    work = root / "work"
    _write_modules(cells, work)
    (work / "seed_driver.py").write_text(cells["seed-driver"].split("\n", 1)[1], encoding="utf-8")
    for name in ("split_manifest.json", "annotations_val.json"):
        shutil.copy(photos / "out" / name, work / "data")
    shutil.rmtree(work / "images")
    shutil.copytree(photos / "data", work / "images")
    shutil.copy(photos / "out" / "annotations_val.json", scope["RUN_DIR"])
    run("resume")
    return scope


# The package has no tiny model of its own, so the child process gets the smoke test's before the driver starts.
LAUNCH = """import runpy, sys
work, tests = sys.argv.pop(1), sys.argv.pop(1)
sys.path[:0] = [work, tests]
from rice_pest_detector import train
import test_pipeline_smoke
assert train.__file__.startswith(work), train.__file__
train._tiny_config = test_pipeline_smoke._tiny_config
loader = train.DataLoader
train.DataLoader = lambda *args, **kwargs: loader(*args, **{**kwargs, "num_workers": 0})  # no worker processes
runpy.run_path(work + "/seed_driver.py", run_name="__main__")
"""


def _train(root, scope, kill_at=None, stage="fit"):
    launch = root / "launch.py"
    launch.write_text(LAUNCH, encoding="utf-8")
    command = [sys.executable, "-u", str(launch), str(root / "work"), str(bn.ROOT / "tests"), "--stage", stage,
               "--work", str(root / "work"), "--run-dir", scope["RUN_DIR"]]
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1", "OMP_NUM_THREADS": "2",
           "PYTHONPATH": os.environ.get("PYTHONPATH", "")}
    child = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    output = []
    for line in child.stdout:
        output.append(line)
        if kill_at and kill_at in line:
            child.kill()
    child.wait()
    text = "".join(output)
    assert kill_at or child.returncode == 0, text
    return text


@pytest.fixture(scope="module")
def photos(tmp_path_factory):
    folder = tmp_path_factory.mktemp("photos")
    make_dataset(folder / "data", seed=3, per_class=8, size=64, box=(0.6, 0.9))
    prepare(folder / "data", folder / "out")
    return folder


@pytest.fixture(scope="module")
def whole(cells, photos, tmp_path_factory):
    """The run without an interruption."""
    pytest.importorskip("transformers")
    root = tmp_path_factory.mktemp("whole")
    scope = _session(cells, root, photos)
    assert "resumed at epoch" not in _train(root, scope)
    return scope


def _assert_same_training(scope, other):
    torch = pytest.importorskip("torch")
    ends = []
    for folder in (scope["Path"](s["RUN_DIR"]) for s in (scope, other)):
        history = [json.loads(line) for line in (folder / "history.jsonl").read_text().splitlines()]
        ends.append((history, *(torch.load(folder / n, map_location="cpu", weights_only=True)
                                for n in ("best.pt", "last.pt"))))
    (history, best, last), (history2, best2, last2) = ends
    assert [row["epoch"] for row in history] == list(range(EPOCHS)) and history == history2
    assert (best["epoch"], best["map50_species"]) == (best2["epoch"], best2["map50_species"])
    for a, b in ((best["model"], best2["model"]), (last["model"], last2["model"])):
        assert a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)


@pytest.mark.torch
def test_a_run_cut_off_and_continued_ends_as_the_uninterrupted_run(cells, photos, whole, tmp_path):
    cut = _session(cells, tmp_path, photos)
    assert AFTER_THE_COPY in _train(tmp_path, cut, kill_at=AFTER_THE_COPY)
    again = _session(cells, tmp_path, photos)
    assert again["ATTEMPT_DIR"] == cut["ATTEMPT_DIR"] and again["SESSIONS"][-1]["first_epoch"] == 2
    assert "resumed at epoch 2" in _train(tmp_path, again)
    _assert_same_training(whole, again)
    copies = sorted(p.name for p in (again["ATTEMPT_DIR"] / "resume").iterdir())
    assert copies == ["epoch-03", "epoch-05"]  # the two newest

    # The session ends again, after the last epoch: nothing is trained twice and the evaluation is the same.
    last = _session(cells, tmp_path, photos)
    assert [s["first_epoch"] for s in last["SESSIONS"]] == [0, 2, EPOCHS]
    for stage in ("fit", "evaluate", "summary"):
        _train(tmp_path, last, stage=stage)
    _assert_same_training(whole, last)
    _train(whole["Path"](whole["WORK"]).parent, whole, stage="evaluate")
    detections = [json.loads((s["Path"](s["RUN_DIR"]) / "val_detections.json").read_text()) for s in (whole, last)]
    assert detections[0] == detections[1]
    summary = json.loads((last["Path"](last["RUN_DIR"]) / "run_summary.json").read_text())
    assert summary["training"]["resumed"] is True
    edition = {"variant": VARIANT, "seed": 20261229, "epochs": EPOCHS}
    assert vk.session_problems(last["Path"](last["RUN_DIR"]), summary, edition) == []


@pytest.mark.torch
def test_a_copy_that_fails_does_not_stop_training(cells, photos, whole, tmp_path):
    scope = _session(cells, tmp_path, photos)
    (scope["ATTEMPT_DIR"] / "resume").write_text("a file where the folder should be")
    assert _train(tmp_path, scope).count("NOT copied to Drive") == EPOCHS // 2
    _assert_same_training(whole, scope)
