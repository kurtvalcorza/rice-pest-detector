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
from synthetic_detection import make_dataset

from rice_pest_detector.manifest import prepare
from tools import build_notebook as bn
from tools import kaggle_cells as kc
from tools import kaggle_driver as kd

VARIANT = "r50v5-split2-seed20261229"
EPOCHS = 6
KEPT = "training state after epoch 1 copied to Drive"


@pytest.fixture(scope="module")
def cells():
    nb = json.loads(bn.committed_path(VARIANT).read_bytes())
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def _session(cells, root, photos):
    """A new machine with the same Drive: run the cells before training, then put the data where fetch would."""
    shutil.rmtree(root / "content" / "runs", ignore_errors=True)
    shutil.rmtree(root / "work", ignore_errors=True)
    (root / "content" / "drive" / "MyDrive").mkdir(parents=True, exist_ok=True)
    scope = {"GPUS": ["Tesla T4"], "shutil": shutil}

    def run(cell, *swaps):
        source = cells[cell].replace("/content/", f"{root.as_posix()}/content/").replace(
            f"'{kc.WORK}'", f"'{root.as_posix()}/work'")
        for old, new in swaps:
            assert source.count(old) == 1, old
            source = source.replace(old, new)
        exec(source, scope)  # noqa: S102  (the notebook's own cell)

    run("paths", ("'PekingU/rtdetr_r50vd'", "'__tiny__'"), ("'epochs': 40", f"'epochs': {EPOCHS}"),
        ("'input_size': 640", "'input_size': 64"))
    run("drive", ("'every': 5", "'every': 2"))
    work = root / "work"
    package = bn.SPLIT2_FROZEN / "rice_pest_detector"
    shutil.copytree(package, work / "rice_pest_detector", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(bn.ROOT / "tools" / "kaggle_driver.py", work)
    (work / "seed_driver.py").write_text(cells["seed-driver"].split("\n", 1)[1], encoding="utf-8")
    shutil.copy(photos / "out" / "split_manifest.json", work / "data")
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


def _train(root, scope, kill_at=None):
    launch = root / "launch.py"
    launch.write_text(LAUNCH, encoding="utf-8")
    command = [sys.executable, "-u", str(launch), str(root / "work"), str(bn.ROOT / "tests"), "--stage", "fit", "--work",
               str(root / "work"), "--run-dir", scope["RUN_DIR"]]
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


@pytest.mark.torch
def test_a_run_cut_off_and_continued_ends_as_the_uninterrupted_run(cells, tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    photos = tmp_path / "photos"
    make_dataset(photos / "data", seed=3, per_class=8, size=64, box=(0.6, 0.9))
    prepare(photos / "data", photos / "out")

    whole = _session(cells, tmp_path / "whole", photos)
    assert "resumed at epoch" not in _train(tmp_path / "whole", whole)
    copies = sorted(p.name for p in (whole["ATTEMPT_DIR"] / "resume").iterdir())
    assert copies == ["epoch-03", "epoch-05"]  # the two newest

    cut = _session(cells, tmp_path / "cut", photos)
    assert KEPT in _train(tmp_path / "cut", cut, kill_at=KEPT)
    again = _session(cells, tmp_path / "cut", photos)
    assert again["ATTEMPT_DIR"] == cut["ATTEMPT_DIR"] and again["SESSIONS"][-1]["first_epoch"] == 2
    assert "resumed at epoch 2" in _train(tmp_path / "cut", again)

    ends = []
    for scope in (whole, again):
        folder = scope["Path"](scope["RUN_DIR"])
        history = [json.loads(line) for line in (folder / "history.jsonl").read_text().splitlines()]
        ends.append((history, *(torch.load(folder / n, map_location="cpu", weights_only=True)
                                for n in ("best.pt", "last.pt"))))
    (history, best, last), (history2, best2, last2) = ends
    assert [row["epoch"] for row in history] == list(range(EPOCHS)) and history == history2
    assert (best["epoch"], best["map50_species"]) == (best2["epoch"], best2["map50_species"])
    for a, b in ((best["model"], best2["model"]), (last["model"], last2["model"])):
        assert a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)


def test_a_copy_that_fails_does_not_stop_training(cells, tmp_path, capsys):
    source = cells["seed-driver"].split("\n", 1)[1]
    scope = {"kaggle_driver": kd, "shutil": shutil, "json": json, "Path": type(tmp_path)}
    exec(source[source.index("def keep_state("):source.index("def fit(")], scope)  # noqa: S102
    scope["keep_state"](tmp_path, 4, tmp_path / "drive")  # the run folder is empty
    assert "NOT copied to Drive" in capsys.readouterr().out
    assert not (tmp_path / "drive" / "epoch-04" / "complete.json").exists()
