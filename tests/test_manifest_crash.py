"""I5: a crash while manifest.prepare writes its outputs must not leave a set a later reader would trust.

The rule, stated without the code: after prepare() dies at its k-th file write, the output folder holds either
the previous complete output or nothing a reader can parse as current: no truncated JSON, and no
split_manifest.json whose splits disagree with the annotations_<split>.json files beside it. The scenario is
a rerun with a new seed over a folder that already holds a complete earlier output (the usual `data/`).
"""

import json
import pathlib
import socket
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from rice_pest_detector.manifest import prepare

OUTPUTS = ("split_manifest.json", "exclusions.json", "annotations_train.json", "annotations_val.json",
           "annotations_test.json")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture(scope="module")
def dataset(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("crash") / "datasets"
    img_dir = root / "02_detection_dataset" / "train" / "images"
    lbl_dir = root / "02_detection_dataset" / "train" / "labels"
    img_dir.mkdir(parents=True)
    lbl_dir.mkdir(parents=True)
    for i in range(30):
        pixels = np.random.default_rng(7000 + i).integers(0, 255, (64, 64, 3), dtype=np.uint8)
        name = f"tray_{i}_jpg.rf.{i:04x}.jpg"
        Image.fromarray(pixels).save(img_dir / name)
        (lbl_dir / f"tray_{i}_jpg.rf.{i:04x}.txt").write_text(f"{i % 4} 0.5 0.5 0.1 0.1", encoding="utf-8")
    return root


def _problems(out: Path) -> list[str]:
    """What a reader of `out` would be misled by: unparseable files, or annotations that disagree with the
    manifest's split of each file."""
    parsed, problems = {}, []
    for name in OUTPUTS:
        path = out / name
        if path.exists():
            try:
                parsed[name] = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                problems.append(f"{name} is truncated")
    manifest = parsed.get("split_manifest.json")
    if manifest is None:
        return problems
    for split in ("train", "val", "test"):
        coco = parsed.get(f"annotations_{split}.json")
        if coco is None:
            continue
        in_manifest = sorted(r["file"] for r in manifest["images"] if r["split"] == split)
        in_coco = sorted(i["file_name"] for i in coco["images"])
        if in_manifest != in_coco:
            problems.append(f"annotations_{split}.json disagrees with split_manifest.json (seed {manifest['seed']})")
    return problems


def _crash_at(monkeypatch, out: Path, k: int, truncate: bool) -> None:
    real = pathlib.Path.write_text
    count = {"n": 0}

    def write_text(self, data, *args, **kwargs):
        if Path(self).parent == out:
            count["n"] += 1
            if count["n"] == k:
                if truncate:
                    real(self, data[: len(data) // 2], *args, **kwargs)
                raise OSError(f"simulated crash at write {k}")
        return real(self, data, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "write_text", write_text)


def test_previous_output_is_consistent_and_seeds_differ(dataset, tmp_path):
    """Preconditions, so the crash tests can tell old output from new."""
    prepare(dataset, tmp_path / "a", seed=1)
    prepare(dataset, tmp_path / "b", seed=2)
    assert _problems(tmp_path / "a") == []
    a = json.loads((tmp_path / "a" / "annotations_val.json").read_text())["images"]
    b = json.loads((tmp_path / "b" / "annotations_val.json").read_text())["images"]
    assert {i["file_name"] for i in a} != {i["file_name"] for i in b}


_PLAIN_WRITES = "I5: manifest.prepare writes its five outputs in place one after another (manifest.py:123-130)"


@pytest.mark.parametrize(("k", "truncate"), [
    pytest.param(1, False, id="k1-before-write"),
    *[pytest.param(k, False, id=f"k{k}-before-write",
                   marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=_PLAIN_WRITES))
      for k in range(2, 6)],
    *[pytest.param(k, True, id=f"k{k}-truncated",
                   marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=_PLAIN_WRITES))
      for k in range(1, 6)],
])
def test_crash_at_kth_write_leaves_nothing_misleading(dataset, tmp_path, monkeypatch, k, truncate):
    out = tmp_path / "out"
    prepare(dataset, out, seed=1)
    _crash_at(monkeypatch, out, k, truncate)
    with pytest.raises(OSError, match="simulated crash"):
        prepare(dataset, out, seed=2)
    monkeypatch.undo()
    assert _problems(out) == []
