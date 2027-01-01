"""Generate the training notebooks from the package sources (never hand-edit a notebook).

Colab variants write `notebooks/train_colab*.ipynb`; split v2 runs write
`notebooks/split-v2-runs/<variant>/`; Kaggle variants write `notebooks/kaggle/<slug>/` (the notebook,
`kernel-metadata.json` and `declaration.json`). `--check-all` rebuilds every committed notebook and compares.
"""

import argparse
import base64
import gzip
import hashlib
import io
import json
import pprint
import re
import sys
import tempfile
import textwrap
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]

# Every Colab notebook, Kaggle edition and 2026-11-14 seed run records a run on split v1, so they embed (Colab) or carry (Kaggle) the package
# and data files exactly as they were for those runs, frozen in notebooks/split-v1/ (commit 7b96426), not the live
# src/ and data/, which moved to split v2 on 2026-12-02. The split v2 runs (SPLIT2_VARIANTS) carry their own frozen
# copy, notebooks/split-v2/, and the labels in data/: see "Split v2 runs" in docs/evaluation-record.md.
# The Kaggle editions also carry tools/export_onnx.py as those runs used it (main 862442e, SHA-256 e384068f...,
# the value every declaration records), frozen in notebooks/split-v1/tools/, so a later fix to the live tool (F2)
# does not change a notebook that records a run.
FROZEN = ROOT / "notebooks" / "split-v1"
PACKAGE_DIR = FROZEN / "rice_pest_detector"
DATA_DIR = FROZEN / "data"
EXPORT_ONNX = FROZEN / "tools" / "export_onnx.py"
# The split v2 runs: the package and the export tool as they were on main at aff04ec, copied before any run so that a
# later change to src/ or tools/ cannot alter a notebook between the first run and the last. The labels are data/,
# which holds split v2. annotations_test.json is left out: these runs never evaluate the test split.
SPLIT2_FROZEN = ROOT / "notebooks" / "split-v2"
SPLIT2_DATA = tuple(ROOT / "data" / n for n in ("annotations_train.json", "annotations_val.json", "split_manifest.json"))
SPLIT2_SIZES = {"train": 4932, "val": 253, "test": 252}
# Declarations name the frozen export tool by the path it had when the runs were made.
DECLARED_AS = {EXPORT_ONNX: "tools/export_onnx.py"}

FETCH_SOURCE = """\
import sys, json, shutil, hashlib
sys.path.insert(0, '/content/rpd')
from pathlib import Path
from rice_pest_detector import fetch
dest = Path('/content/datasets.zip')
def _pins_ok(p):
    if not p.exists() or p.stat().st_size != fetch.ZENODO_BYTES:
        return False
    md5, sha = hashlib.md5(), hashlib.sha256()
    with p.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest() == fetch.ZENODO_MD5 and sha.hexdigest() == fetch.ZENODO_SHA256
drive_copy = Path('/content/drive/MyDrive/rice-pest-detector/datasets.zip')
if _pins_ok(dest):
    archive = dest
    print('verified archive present, skipping download')
elif drive_copy.exists():  # fallback copy, verified with the same pins
    archive = fetch.download(drive_copy.as_uri(), dest, fetch.ZENODO_BYTES, fetch.ZENODO_MD5, fetch.ZENODO_SHA256)
else:
    archive = fetch.download(fetch.ZENODO_URL, dest, fetch.ZENODO_BYTES, fetch.ZENODO_MD5, fetch.ZENODO_SHA256)
manifest = json.loads(Path('/content/rpd/data/split_manifest.json').read_text())
print(fetch.extract_members(archive, manifest, Path('/content/data')), 'images verified')
shutil.copy('/content/rpd/data/annotations_val.json', RUN_DIR)"""

DRIVE_SOURCE = """\
import os, shutil
from google.colab import drive
drive.mount('/content/drive')
RUN_DIR = '/content/drive/MyDrive/rice-pest-detector/run-r18'
os.makedirs(RUN_DIR, exist_ok=True)
free_gb = shutil.disk_usage('/content/drive').free / 1e9
print(f'Drive free space: {free_gb:.1f} GB')
if free_gb < 20:
    print('WARNING: less than 20 GB free on Drive; checkpoints may fail to save. Free space first.')"""

ENV_LOG_SOURCE = """\
import subprocess, sys, datetime
from pathlib import Path
import torch, transformers
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
def _run(*cmd):
    done = subprocess.run(cmd, capture_output=True, text=True)
    return done.stdout + done.stderr
log = '\\n'.join([
    f'utc: {stamp}',
    f'python: {sys.version}',
    f'torch: {torch.__version__} (cuda {torch.version.cuda})',
    f'transformers: {transformers.__version__}',
    '--- nvidia-smi ---', _run('nvidia-smi'),
    '--- pip freeze ---', _run(sys.executable, '-m', 'pip', 'freeze'),
])
Path(RUN_DIR, f'env-{stamp}.txt').write_text(log)
print('environment log written to', f'env-{stamp}.txt')"""
TEST_EVAL_SOURCE = """\
from rice_pest_detector.train import (ManifestDataset, build_model, check_cached_test, evaluate,
                                      evaluation_id, load_best)
THRESHOLD = 0.5
test_coco_path = Path('/content/rpd/data/annotations_test.json')
identity = evaluation_id(best, manifest, test_coco_path, THRESHOLD)
metrics_path = Path(RUN_DIR, 'test_metrics.json')
if metrics_path.exists():
    prior = json.loads(metrics_path.read_text())
    print(json.dumps(prior, indent=1))
    check_cached_test(prior, identity)
    print('test split already evaluated for this checkpoint and setup')
else:
    state, meta = load_best(best)
    model = build_model(cfg)
    model.load_state_dict(state)
    model = model.cuda()
    test_set = ManifestDataset(manifest, Path("/content/data"), split="test")
    metrics = evaluate(model, test_set, json.loads(test_coco_path.read_text()), threshold=THRESHOLD)
    metrics = {**metrics, 'best_pt_sha256': identity['best_pt_sha256'], 'epoch': meta['epoch'],
               'evaluation': identity}
    print(json.dumps(metrics, indent=1))
    metrics_path.write_text(json.dumps(metrics, indent=1))"""


def _cell(factory, cell_id: str, source: str):
    cell = factory(source)
    cell["id"] = cell_id  # fixed ids keep the generated file byte-reproducible for --check
    return cell


def _writefile(cell_id: str, target: str, path: Path):
    return _cell(new_code_cell, cell_id, f"%%writefile {target}\n" + path.read_text(encoding="utf-8"))


def _data_cell(cell_id: str, path: Path, root: str = "/content/rpd"):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(path.read_bytes())
    packed = bytearray(buf.getvalue())
    packed[9] = 255  # fixed OS byte: identical output on every platform
    b64 = "\n".join(textwrap.wrap(base64.b64encode(bytes(packed)).decode("ascii"), 100))
    source = (
        "import base64, gzip, pathlib\n"
        f'B64 = """\n{b64}\n"""\n'
        f"pathlib.Path('{root}/data/{path.name}').write_bytes("
        "gzip.decompress(base64.b64decode(''.join(B64.split()))))"
    )
    return _cell(new_code_cell, cell_id, source)


# Run variants. r18 is run r18-1 and must stay byte-identical (build_notebook --check).
# r50 is the spec's fallback (owner decision 2026-10-16): same contract at 640x640, batch 4 to fit
# a T4's 16 GB, 40 epochs (r18 peaked at epoch 3 of 60), and its own Drive folder.
VARIANTS = {
    "r18": {"model": "PekingU/rtdetr_r18vd", "title": "RT-DETR-r18vd", "run": "run-r18", "config": "",
            "revision": "ac77a11ff0170a41b771c03264987f8ce2b0d753"},
    "r50": {"model": "PekingU/rtdetr_r50vd", "title": "RT-DETR-r50vd", "run": "run-r50",
            "config": ", batch_size=4, epochs=40", "revision": "df939e661d8c52e80608d1ec566561aabd25a4e7"},
    # Wave 2 (owner, 2026-10-17): transformers >= 5.18 fixes the main loss being computed over the
    # denoising queries (PR #48528). Same recipe as r50-1 so the runs compare fairly.
    "r50v5": {"model": "PekingU/rtdetr_r50vd", "title": "RT-DETR-r50vd on transformers 5.20.1",
              "run": "run-r50v5", "config": ", batch_size=4, epochs=40", "transformers": "5.20.1",
              "revision": "df939e661d8c52e80608d1ec566561aabd25a4e7"},
    "dfine-l": {"model": "ustc-community/dfine-large-coco", "title": "D-FINE-L (COCO weights)",
                "run": "run-dfine-l", "config": ", batch_size=4, epochs=40", "transformers": "5.20.1",
                "revision": "aa8f8211545e4cff5adf52ea512f9ac74a9824ec"},
    # RF-DETR-M (Apache-2.0 for N/S/M/L) at its native 576 px; the 640 app contract changes only if it wins.
    "rfdetr-m": {"model": "Roboflow/rf-detr-medium", "title": "RF-DETR-M at 576 px", "run": "run-rfdetr-m",
                 "config": ", batch_size=4, epochs=40, input_size=576", "transformers": "5.20.1",
                 "input_size": 576, "revision": "1b5b672408f86dd38e05dd3cf3f2e0834e545a59"},
}

COLAB_VARIANTS = ("r18", "r50", "r50v5", "dfine-l", "rfdetr-m")

# The r50 test look is a one-time owner exception (docs/evaluation-record.md): it runs only after the
# checkpoint, threshold and calibration are fixed on validation, so the threshold must be set by hand.
TEST_GATE_SOURCE = """\
THRESHOLD = None  # set to the threshold chosen on VALIDATION (see docs/evaluation-record.md), then run
if THRESHOLD is None:
    raise RuntimeError('Test look not unlocked: choose the threshold on validation first, then set THRESHOLD.')
"""

# The notebook embeds labels derived from the dataset, so it carries the dataset's credit.
DATA_CREDIT = ("Data: Deleña, R.; Balleras, G.; Dequiña, B. J.; Jumawan, R.; Flores, C. *Annotated light-trap rice pest "
               "image dataset with detector-derived region-of-interest crops for species-sex recognition of rice black "
               "bug and white stemborer.* Version 1. Zenodo. "
               "[doi:10.5281/zenodo.20066074](https://doi.org/10.5281/zenodo.20066074). Licence: "
               "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The embedded labels are derived from it; "
               "changes are listed in `data/README.md`.")
# These variants were run, and their notebooks' SHA-256 values recorded, before the credit was added. They are
# built without it so that `--check` still matches the committed files. Every later variant carries the credit.
BUILT_BEFORE_CREDIT = {"r18", "r50", "r50v5", "dfine-l", "rfdetr-m"}
# The same variants installed pycocotools and scipy unpinned. Every later variant pins the versions all five
# recorded runs used (their env logs), so a new build installs what the evidence ran on.
BUILT_BEFORE_PINS = {"r18", "r50", "r50v5", "dfine-l", "rfdetr-m"}
COLAB_PINS = "pycocotools==2.0.11 scipy==1.16.3"

# Kaggle editions (spec 010): reference notebooks that run the published recipe end to end on a Kaggle T4. They reuse
# the Colab variant's model, revision and recipe; the threshold, review level and input size come from the manifest.
KAGGLE_OWNER = "kurtvalcorza"
KAGGLE_DIR = ROOT / "notebooks" / "kaggle"
LOCK_PATH = KAGGLE_DIR / "requirements-kaggle.lock.txt"  # for notebooks that have not run yet
# The list carried by the notebooks that have already run, kept as it was: they must not claim newer versions.
FINISHED_LOCK_PATH = ROOT / "notebooks" / "finished-runs" / "packages.lock"
D_FINE_WAIVER = ("owner waiver, 18 Oct 2026: ONNX scores differed from PyTorch by up to 2.95e-3 with identical kept "
                 "detections, classes and boxes; the score tolerance is reported, not enforced")
# The published model on Kaggle Models; each edition attaches its own variation, so the notebook and the model
# link to each other. Kaggle stays at model version 3.
KAGGLE_MODEL = "rice-pest-detector"
KAGGLE_MODEL_VERSION = 3
# Kaggle tags for the three editions: the names Kaggle accepted on 21 Oct 2026 (it drops any other name).
KAGGLE_KEYWORDS = ["agriculture", "deep-learning", "object-detection"]
KAGGLE_VARIANTS = {
    "r50v5-kaggle": {"source": "r50v5", "manifest": "rice-pest-r50-v5.manifest.json", "label": "r50-v5",
                     "architecture": "RT-DETR with a ResNet-50 backbone",
                     "slug": "rice-pest-detector-train-rt-detr-r50", "title": "Rice pest detector: train RT-DETR r50",
                     "colab_time": "6.2 h on a Colab T4 (22,268 s; run r50-v5, 17 Oct 2026)", "quota_hours": "7",
                     "recorded_date": "17 Oct 2026", "score_tolerance_enforced": True, "public": True,
                     "kaggle_model": "r50-v5"},
    "rfdetr-m-kaggle": {"source": "rfdetr-m", "manifest": "rice-pest-rfdetr-m.manifest.json", "label": "RF-DETR-M",
                        "architecture": "RF-DETR, medium size", "slug": "rice-pest-detector-train-rf-detr-m",
                        "title": "Rice pest detector: train RF-DETR-M",
                        "colab_time": "5.9 h on a Colab T4 (21,108 s; run RF-DETR-M, 17 Oct 2026)",
                        "quota_hours": "6.5", "recorded_date": "17 Oct 2026", "score_tolerance_enforced": True,
                        "public": True, "kaggle_model": "rf-detr-m"},
    "dfine-l-kaggle": {"source": "dfine-l", "manifest": "rice-pest-dfine-l.manifest.json", "label": "D-FINE-L",
                       "architecture": "D-FINE, large size", "slug": "rice-pest-detector-train-d-fine-l",
                       "title": "Rice pest detector: train D-FINE-L",
                       "colab_time": ("about 7.7 h on a Colab T4 (estimated: the resumed part of run D-FINE-L took "
                                      "25,617 s for epochs 3 to 39, 17 Oct 2026)"), "quota_hours": "8.5",
                       "recorded_date": "17 Oct 2026", "score_tolerance_enforced": False, "public": True,
                       "kaggle_model": "d-fine-l"},
}
for _name, _k in KAGGLE_VARIANTS.items():
    _src = VARIANTS[_k["source"]]
    VARIANTS[_name] = {**_k, "platform": "kaggle", "model": _src["model"], "revision": _src["revision"],
                       "run": _src["run"], "input_size": _src.get("input_size", 640),
                       "file": f"train_kaggle_{_k['source']}.ipynb"}


def build(out: Path, revision: str | None = None, variant: str = "r18") -> Path:
    v = VARIANTS[variant]
    revision = revision or v["revision"]
    if is_split2(variant):
        return build_split2(Path(out), variant, revision)
    if v.get("platform") == "kaggle":
        return build_kaggle(Path(out), variant, revision)
    test_source = TEST_EVAL_SOURCE
    if variant != "r18":  # review 2026-10-17 (m1, m2): check before showing numbers; write atomically
        for old, new in (
            ("THRESHOLD = 0.5\n", TEST_GATE_SOURCE),
            ("evaluation_id, load_best)", "evaluation_id, load_best, _atomic_write_text)"),
            ("    print(json.dumps(prior, indent=1))\n    check_cached_test(prior, identity)\n",
             "    check_cached_test(prior, identity)\n    print(json.dumps(prior, indent=1))\n"),
            ("    metrics_path.write_text(json.dumps(metrics, indent=1))",
             "    _atomic_write_text(metrics_path, json.dumps(metrics, indent=1))"),
        ):
            assert test_source.count(old) == 1, old
            test_source = test_source.replace(old, new)
    if "input_size" in v:  # non-640 models must see test images at their own input size
        old = 'split="test")'
        assert test_source.count(old) == 1, old
        test_source = test_source.replace(old, 'split="test", size=cfg.input_size)')
    drive_source = DRIVE_SOURCE.replace("/run-r18'", f"/{v['run']}'")
    if variant != "r18":  # headless runs mount Drive with `colab drivemount` first; don't sign in twice
        drive_source = drive_source.replace(
            "drive.mount('/content/drive')",
            "if not os.path.isdir('/content/drive/MyDrive'):\n    drive.mount('/content/drive')")
    intro = (f"# Rice-pest detector — {v['title']} fine-tune (Colab T4)\n"
             "Generated by `tools/build_notebook.py`. Runtime: T4 GPU. Run all; re-running "
             "after a disconnect resumes from Drive.")
    if variant not in BUILT_BEFORE_CREDIT:
        intro += "\n\n" + DATA_CREDIT
    cells = [
        _cell(new_markdown_cell, "intro", intro),
        _cell(new_code_cell, "drive", drive_source),
        _cell(new_code_cell, "env",
              "!nvidia-smi\nimport torch, sys\nprint(sys.version, torch.__version__, torch.version.cuda)\n"
              f"!pip -q install transformers=={v.get('transformers', '4.57.6')} "
              + ("pycocotools scipy" if variant in BUILT_BEFORE_PINS else COLAB_PINS)),
        _cell(new_code_cell, "versions",
              "import transformers\nprint('transformers', transformers.__version__)\n"
              "if not torch.cuda.is_available():\n"
              "    raise RuntimeError('No GPU: choose Runtime > Change runtime type > T4 GPU, then Run all')"),
        _cell(new_code_cell, "env-log", ENV_LOG_SOURCE),
        _cell(new_code_cell, "dirs",
              "import os\nos.makedirs('/content/rpd/rice_pest_detector', exist_ok=True)\n"
              "os.makedirs('/content/rpd/data', exist_ok=True)"),
    ]
    for i, module in enumerate(sorted(PACKAGE_DIR.glob("*.py"))):
        cells.append(_writefile(f"module-{i:02d}", f"/content/rpd/rice_pest_detector/{module.name}", module))
    for i, data in enumerate(sorted(DATA_DIR.glob("*.json"))):
        cells.append(_data_cell(f"data-{i:02d}", data))
    cells += [
        _cell(new_code_cell, "fetch", FETCH_SOURCE),
        _cell(new_code_cell, "fit",
              "from rice_pest_detector.train import TrainConfig, fit\n"
              f'cfg = TrainConfig(base_model="{v["model"]}", revision="{revision}"{v["config"]})\n'
              "best = fit(cfg, manifest, Path('/content/data'), Path(RUN_DIR))\nprint(best)"),
        _cell(new_code_cell, "test-eval", test_source),
    ]
    nb = new_notebook(cells=cells, metadata={"accelerator": "GPU", "colab": {"gpuType": "T4"}})
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        nbformat.write(nb, fh)
    return out


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


# Repeated-seed runs (2026-11-14): each published edition again with another training seed and deterministic CUDA
# settings, to measure run-to-run spread. Private on Kaggle, validation only (no test-look cell); the seeds were
# fixed before any run. The editions themselves keep seed 20261013.
SEEDS = (20261114, 20261115)
SEED_VARIANTS: dict[str, dict] = {}
for _base in KAGGLE_VARIANTS:
    _b = VARIANTS[_base]
    for _seed in SEEDS:
        _title = f"Rice pest seed {_seed}: {_b['label']}"
        SEED_VARIANTS[f"{_b['source']}-seed{_seed}"] = {
            **_b, "seed": _seed, "public": False, "title": _title, "slug": slugify(_title),
            "run": f"{_b['run']}-seed{_seed}", "file": f"train_kaggle_{_b['source']}_seed{_seed}.ipynb"}
VARIANTS.update(SEED_VARIANTS)

# Split v2 runs (fixed 2026-12-29, before any of them): the r50-v5 and RF-DETR-M recipes retrained on split v2 with
# the same three seeds. Validation only, with deterministic CUDA settings, like the seed runs above. They run on a
# Colab T4 (owner, 2026-12-29) with the editions' package lock and driver; tools/colab_cells.py holds what differs.
SPLIT2_RUNS = ROOT / "notebooks" / "split-v2-runs"
SPLIT2_SEEDS = (20261229, 20261230, 20261231)
SPLIT2_MODELS = ("r50v5-kaggle", "rfdetr-m-kaggle")
SPLIT2_VARIANTS: dict[str, dict] = {}
for _seed in SPLIT2_SEEDS:  # this order is the run order: both models finish a seed before the next one starts
    for _base in SPLIT2_MODELS:
        _b = VARIANTS[_base]
        _title = f"Rice pest v2 seed {_seed}: {_b['label']}"
        SPLIT2_VARIANTS[f"{_b['source']}-split2-seed{_seed}"] = {
            **_b, "platform": "colab", "seed": _seed, "split": 2, "public": False, "title": _title, "slug": slugify(_title),
            "run": f"{_b['run']}-split2-seed{_seed}", "file": f"train_colab_{_b['source']}_split2_seed{_seed}.ipynb"}
VARIANTS.update(SPLIT2_VARIANTS)

# YOLOX-L baseline (fixed 2027-01-01, before any of its runs): YOLOX-L trained with the r50-v5 recipe on split v2, with
# the seeds of the six runs above. They run on a rented RTX A5000 on Runpod (owner, 2027-01-01). The notebooks carry the same frozen package and driver as those runs, plus a frozen
# copy of the YOLOX adapter; tools/yolox_cells.py holds what differs. There is no published YOLOX model, so the
# settings stand here: the threshold and the review level are r50-v5's.
YOLOX_FROZEN = SPLIT2_FROZEN / "yolox" / "yolox.py"
YOLOX_VARIANTS: dict[str, dict] = {}
for _seed in SPLIT2_SEEDS:
    _title = f"Rice pest v2 seed {_seed}: YOLOX-L"
    YOLOX_VARIANTS[f"yolox-l-split2-seed{_seed}"] = {
        "source": "yolox-l", "label": "YOLOX-L", "architecture": "YOLOX, large size", "model": "yolox-l",
        "revision": "0.1.1rc0", "input_size": 640, "score_tolerance_enforced": True,
        "settings": {"id": "yolox-l", "input_size": 640, "threshold": 0.48, "review_below": 0.64},
        "fp16": True,  # False for all three runs if half precision fails (docs/evaluation-record.md)
        "platform": "runpod", "gpu": "RTX A5000", "seed": _seed, "split": 2, "public": False, "title": _title,
        "slug": slugify(_title),
        "run": f"run-yolox-l-split2-seed{_seed}", "file": f"train_runpod_yolox-l_split2_seed{_seed}.ipynb"}
VARIANTS.update(YOLOX_VARIANTS)


def is_split2(variant: str) -> bool:
    return VARIANTS[variant].get("split") == 2


def is_yolox(variant: str) -> bool:
    return variant in YOLOX_VARIANTS


def data_file(variant: str, name: str) -> Path:
    """The label or manifest file of the split that `variant` trains on."""
    return (ROOT / "data" if is_split2(variant) else DATA_DIR) / name


def _text_bytes(path: Path) -> bytes:
    """A text file as the notebook embeds it: read with universal newlines, so the bytes match on any checkout."""
    return path.read_text(encoding="utf-8").encode("utf-8")


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def kaggle_edition(variant: str, revision: str | None = None) -> dict:
    """Settings the notebook's `paths` cell writes to edition.json (read by tools/kaggle_driver.py)."""
    v = VARIANTS[variant]
    manifest = v.get("settings") or json.loads((ROOT / "models" / v["manifest"]).read_text(encoding="utf-8"))
    if manifest["input_size"] != v["input_size"]:
        raise ValueError(f"{variant}: manifest input size {manifest['input_size']} != recipe {v['input_size']}")
    return {"variant": variant, "model_id": manifest["id"], "base_model": v["model"],
            "revision": revision or v["revision"], "input_size": manifest["input_size"],
            "threshold": manifest["threshold"], "review_below": manifest["review_below"], "epochs": 40,
            "batch_size": 4, "score_tolerance_enforced": v["score_tolerance_enforced"],
            "score_waiver": None if v["score_tolerance_enforced"] else D_FINE_WAIVER,
            **({"seed": v["seed"]} if "seed" in v else {}),
            **({"split": 2, "split_sizes": SPLIT2_SIZES} if is_split2(variant) else {}),
            **({"fp16": v["fp16"]} if "fp16" in v else {})}


def lock_path(yolox: bool = False) -> Path:
    """The package list a notebook installs: the YOLOX-L runs are the only ones still to come."""
    return LOCK_PATH if yolox else FINISHED_LOCK_PATH


def carried_files(split: int = 1, yolox: bool = False) -> list[tuple[str, Path, bool]]:
    """(path under the work folder, repository file, is text) for everything an edition or run carries."""
    package, export, data = ((SPLIT2_FROZEN / "rice_pest_detector", SPLIT2_FROZEN / "tools" / "export_onnx.py",
                              SPLIT2_DATA) if split == 2 else
                             (PACKAGE_DIR, EXPORT_ONNX, sorted(DATA_DIR.glob("*.json"))))
    files = [(f"rice_pest_detector/{m.name}", m, True) for m in sorted(package.glob("*.py"))]
    files += [("rice_pest_detector/yolox.py", YOLOX_FROZEN, True)] if yolox else []
    files += [("rpd_tools/export_onnx.py", export, True),
              ("kaggle_driver.py", ROOT / "tools" / "kaggle_driver.py", True),
              ("requirements-kaggle.lock.txt", lock_path(yolox), True)]
    files += [(f"data/{d.name}", d, False) for d in data]
    return files


# Kaggle rejects a notebook source over 1 MB, so the Kaggle editions download the split and label files from the
# public repository at this commit instead of embedding them (Colab notebooks still embed them). Every file is
# checked for size and SHA-256 here and again by the `carried` cell.
DATA_COMMIT = "ea10632e6eea1e24665f40c36cfb5f38e45e10a3"
SPLIT2_DATA_COMMIT = "81fc06a46edd23e9bc9f36156ff845f8bd1a7c76"  # split v2, 2026-12-02
DATA_URL = "https://raw.githubusercontent.com/kurtvalcorza/rice-pest-detector/{commit}/data/{name}"


def _data_fetch_cell(paths: list[Path], work: str, commit: str = DATA_COMMIT):
    files = {p.name: (p.stat().st_size, _sha(p.read_bytes())) for p in paths}
    rows = "\n".join(f"    {name!r}: ({size}, {digest!r})," for name, (size, digest) in files.items())
    source = f"""\
# The split and label files, downloaded from the public repository at a fixed commit and checked before use.
import hashlib, pathlib, time, urllib.request
DATA_COMMIT = {commit!r}
DATA_FILES = {{
{rows}
}}
for name, (size, digest) in DATA_FILES.items():
    url = {DATA_URL!r}.format(commit=DATA_COMMIT, name=name)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                body = r.read()
            break
        except OSError as err:
            if attempt == 3:
                raise SystemExit(f'Could not download {{name}} ({{err}}). Check that internet is on in the notebook settings.')
            time.sleep(5 * (attempt + 1))
    if len(body) != size or hashlib.sha256(body).hexdigest() != digest:
        raise SystemExit(f'{{name}}: size or SHA-256 differs from the pinned file; refusing to train on it.')
    pathlib.Path('{work}/data', name).write_bytes(body)
    print(f'{{name}}: {{size:,}} bytes, SHA-256 ok')"""
    return _cell(new_code_cell, "data", source)


def _edition_cells(variant: str, revision: str) -> list:
    """The cells of a Kaggle edition or seed run, or of a split v2 run on Colab or Runpod."""
    if str(ROOT) not in sys.path:  # run as a script: make the `tools` package importable
        sys.path.insert(0, str(ROOT))
    if is_yolox(variant):
        from tools import yolox_cells as kc
    elif is_split2(variant):
        from tools import colab_cells as kc
    else:
        from tools import kaggle_cells as kc

    v = VARIANTS[variant]
    edition = kaggle_edition(variant, revision)
    ed = {**v, **edition, "revision": revision,
          "resize_note": ("the model reads them at 640 × 640." if edition["input_size"] == 640 else
                          f"{v['label']} resizes them to {edition['input_size']} × {edition['input_size']}, its "
                          "native input size.")}
    if "manifest" in v:  # the published model of this recipe
        recorded = json.loads((ROOT / "models" / v["manifest"]).read_text(encoding="utf-8"))["validation"]
        ed |= {"model_url": f"https://www.kaggle.com/models/{KAGGLE_OWNER}/{KAGGLE_MODEL}/onnx/{v['kaggle_model']}",
               "recorded_map50": f"{recorded['species_map50']:.3f}",
               "recorded_count": f"{recorded['count_accuracy']:.3f}"}
    md, code = new_markdown_cell, new_code_cell
    seed_run, split2 = "seed" in v, is_split2(variant)
    seed_note = kc.split2_text if split2 else kc.seed_text
    seed_driver = kc.SPLIT2_DRIVER_SOURCE if split2 else kc.SEED_DRIVER_SOURCE
    cells = [_cell(md, "intro", kc.intro(ed)), *([_cell(md, "seed-run", seed_note(ed))] if seed_run else []),
             _cell(md, "problem", kc.problem(ed, DATA_CREDIT)),
             _cell(code, "runtime", kc.RUNTIME_SOURCE),
             _cell(code, "paths", kc.paths(ed, pprint.pformat(edition, sort_dicts=False, width=100))),
             *([_cell(code, "drive", kc.drive(ed))] if split2 else [])]
    carried, modules, data_paths = {}, 0, []
    for target, path, is_text in carried_files(v.get("split", 1), is_yolox(variant)):
        if not is_text:
            data_paths.append(path)
            carried[target] = _sha(path.read_bytes())
            continue
        if target.endswith(".lock.txt"):
            cell_id = "lock"
        else:
            cell_id, modules = f"module-{modules:02d}", modules + 1
        cells.append(_cell(code, cell_id, f"%%writefile {kc.WORK}/{target}\n" + path.read_text(encoding="utf-8")))
        carried[target] = _sha(_text_bytes(path))
    cells.append(_data_fetch_cell(data_paths, kc.WORK, SPLIT2_DATA_COMMIT if split2 else DATA_COMMIT))
    cells += [
        _cell(code, "carried", kc.carried(carried)),
        _cell(code, "carrier", kc.CARRIER_SOURCE),
        *([_cell(code, "seed-driver", seed_driver), _cell(code, "seed-stage", kc.seed_stage_source())]
          if seed_run else []),
        _cell(code, "env-log", kc.ENV_LOG_SOURCE),
        _cell(code, "fetch", kc.FETCH_SOURCE),
        _cell(code, "validate", kc.VALIDATE_SOURCE),
        _cell(code, "resume", kc.RESUME_SOURCE),
        _cell(md, "fit-text", kc.fit_text(ed)),
        _cell(code, "fit", kc.FIT_SOURCE),
        _cell(code, "evaluate", kc.EVALUATE_SOURCE),
        _cell(code, "export", kc.EXPORT_SOURCE),
        _cell(code, "reload", kc.RELOAD_SOURCE),
        _cell(code, "inference", kc.INFERENCE_SOURCE),
        *([] if seed_run else [_cell(code, "test-look", kc.TEST_LOOK_SOURCE)]),
        _cell(code, "summary", kc.SUMMARY_SOURCE),
        *([_cell(code, "save", kc.SAVE_SOURCE)] if split2 else []),
        _cell(md, "interpret", kc.interpret(ed)),
        _cell(md, "did-not-work", kc.DID_NOT_WORK),
        _cell(md, "references", kc.REFERENCES),
    ]
    return cells


def kernel_metadata(variant: str) -> dict:
    v = VARIANTS[variant]
    return {"id": f"{KAGGLE_OWNER}/{v['slug']}", "title": v["title"], "code_file": v["file"], "language": "python",
            "kernel_type": "notebook", "is_private": not v["public"], "enable_gpu": True, "enable_tpu": False,
            "enable_internet": True, "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
            "model_sources": [f"{KAGGLE_OWNER}/{KAGGLE_MODEL}/onnx/{v['kaggle_model']}/{KAGGLE_MODEL_VERSION}"],
            "keywords": KAGGLE_KEYWORDS}


def cell_sources_sha256(nb: dict) -> str:
    """SHA-256 of the cell sources joined with "\\n\\0" in order (Kaggle rewrites notebook metadata, not sources)."""
    sources = ["".join(c["source"]) if isinstance(c["source"], list) else c["source"] for c in nb["cells"]]
    return _sha("\n\0".join(sources).encode("utf-8"))


def declaration(variant: str, revision: str, notebook: Path) -> dict:
    v = VARIANTS[variant]
    edition = kaggle_edition(variant, revision)
    split2 = is_split2(variant)
    meta = {} if split2 else kernel_metadata(variant)
    data = notebook.read_bytes()
    lock = lock_path(is_yolox(variant))
    embedded = {DECLARED_AS.get(path, path.relative_to(ROOT).as_posix()): _sha(_text_bytes(path) if is_text else path.read_bytes())
                for _, path, is_text in carried_files(v.get("split", 1), is_yolox(variant))}
    return {
        "variant": variant,
        "notebook_sha256": _sha(data),
        "cell_sources_sha256": cell_sources_sha256(json.loads(data)),
        "embedded": embedded,
        "lock": {"path": lock.relative_to(ROOT).as_posix(), "sha256": _sha(_text_bytes(lock)),
                 "uv": "0.12.15", "python": "3.12.12", "platform": "x86_64-manylinux_2_28"},
        "generator": {f"tools/{n}": _git_blob(_text_bytes(ROOT / "tools" / n))
                      for n in ("build_notebook.py", "kaggle_cells.py", *(["colab_cells.py"] if split2 else []),
                                *(["yolox_cells.py"] if is_yolox(variant) else []))},
        "model": {"base_model": v["model"], "revision": revision, **({"manifest": f"models/{v['manifest']}"} if "manifest" in v else {}),
                  "threshold": edition["threshold"], "input_size": edition["input_size"]},
        **({v["platform"]: {"accelerator": v.get("gpu", "T4")}} if split2 else
           {"kaggle": {"id": meta["id"], "is_private": meta["is_private"], "accelerator": "NvidiaTeslaT4",
                       "enable_internet": True}}),
    }


def _write_json(path: Path, obj) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def build_kaggle(out: Path, variant: str, revision: str) -> Path:
    """Write the notebook to `out`, and kernel-metadata.json and declaration.json beside it."""
    v = VARIANTS[variant]
    if len(v["title"]) >= 40 or slugify(v["title"]) != v["slug"]:
        raise ValueError(f"{variant}: the Kaggle title must be under 40 characters and slugify to its id")
    nb = new_notebook(cells=_edition_cells(variant, revision), metadata={
        # Kaggle runs notebooks with papermill, which stops at once without a kernel name.
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "accelerator": "GPU",
        "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "language": "python"},
        "notebook_standard": {"spec": "NOTEBOOK_SPEC 2.5", "profile": "E2E", "mode": "REFERENCE", "kind": "TUTORIAL"},
    })
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        nbformat.write(nb, fh)
    _write_json(out.parent / "kernel-metadata.json", kernel_metadata(variant))
    _write_json(out.parent / "declaration.json", declaration(variant, revision, out))
    return out


def build_split2(out: Path, variant: str, revision: str) -> Path:
    """Write a split v2 run's Colab or Runpod notebook to `out`, and declaration.json beside it."""
    nb = new_notebook(cells=_edition_cells(variant, revision), metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "accelerator": "GPU", **({"colab": {"gpuType": "T4"}} if VARIANTS[variant]["platform"] == "colab" else {})})
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        nbformat.write(nb, fh)
    _write_json(out.parent / "declaration.json", declaration(variant, revision, out))
    return out


def committed_path(variant: str) -> Path:
    v = VARIANTS[variant]
    if is_split2(variant):
        return SPLIT2_RUNS / variant / v["file"]
    if v.get("platform") == "kaggle":
        folder = "seed-runs" if "seed" in v else ""
        return KAGGLE_DIR / folder / v["slug"] / v["file"]
    return ROOT / "notebooks" / ("train_colab.ipynb" if variant == "r18" else f"train_colab_{variant}.ipynb")


def check(variant: str, revision: str | None = None) -> list[str]:
    """Rebuild one variant in a temporary folder; return the committed files that differ (empty: all equal)."""
    target = committed_path(variant)
    names = [target.name]
    if VARIANTS[variant].get("platform") == "kaggle":
        names += ["kernel-metadata.json", "declaration.json"]
    elif is_split2(variant):
        names += ["declaration.json"]
    with tempfile.TemporaryDirectory() as tmp:
        fresh = build(Path(tmp) / target.name, revision, variant)
        return [n for n in names if not (target.parent / n).is_file()
                or (fresh.parent / n).read_bytes() != (target.parent / n).read_bytes()]


def check_all() -> int:
    variants = [*COLAB_VARIANTS, *KAGGLE_VARIANTS, *SEED_VARIANTS, *SPLIT2_VARIANTS, *YOLOX_VARIANTS]
    failed = 0
    for variant in variants:
        diff = check(variant)
        failed += bool(diff)
        status = "OK  " if not diff else "DIFF"
        target = committed_path(variant)
        shown = target.relative_to(ROOT).as_posix() if target.is_relative_to(ROOT) else str(target)
        print(f"{status} {variant}: {shown}"
              + (f" ({', '.join(diff)})" if diff else ""))
    print(f"{len(variants) - failed} of {len(variants)} notebooks match a fresh build")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", help="base-model revision (default: the variant's own)")
    parser.add_argument("--variant", choices=sorted(VARIANTS), default="r18")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--check-all", action="store_true", help="check every committed notebook; exit 1 on any difference")
    args = parser.parse_args()
    if args.check_all:
        sys.exit(check_all())
    if args.check:
        sys.exit(1 if check(args.variant, args.revision) else 0)
    print(build(committed_path(args.variant), args.revision, args.variant))


if __name__ == "__main__":
    main()
