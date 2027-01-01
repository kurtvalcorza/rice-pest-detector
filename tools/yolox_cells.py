"""Cell sources for the YOLOX-L runs on split v2 (used by tools/build_notebook.py).

Everything that trains, saves, resumes, evaluates and exports is the six split v2 runs' own code
(tools/colab_cells.py). This module tells the driver to build YOLOX-L instead, and changes what differs on a rented
Runpod machine: the GPU, the wording, and the storage at /workspace that takes the place of Google Drive.
"""

from tools import colab_cells as cc
from tools.colab_cells import (  # noqa: F401  (the cells all split v2 runs share)
    DID_NOT_WORK,
    ENV_LOG_SOURCE,
    EVALUATE_SOURCE,
    EXPORT_SOURCE,
    FIT_SOURCE,
    INFERENCE_SOURCE,
    RELOAD_SOURCE,
    SUMMARY_SOURCE,
    VALIDATE_SOURCE,
    WORK,
    _swap,
    carried,
    problem,
    seed_stage_source,
)

STORAGE = "/workspace"  # where Runpod attaches storage that outlives a stopped machine
SAVE_ROOT = f"{STORAGE}/rice-pest-detector"

RUNTIME_SOURCE = _swap(
    cc.RUNTIME_SOURCE,
    ("a Colab notebook on Linux x86_64 with a T4 GPU.", "a Runpod machine on Linux x86_64 with an RTX A5000 GPU."),
    ("Run this notebook on Colab with a T4 GPU.", "Run this notebook on a Runpod machine with an RTX A5000 GPU."),
    ("No GPU found. Choose Runtime > Change runtime type > T4 GPU, then Run all.",
     "No GPU found. Rent a machine with an RTX A5000 GPU, then run all cells."),
    ("if 'T4' not in GPUS[0]:", "if 'RTX A5000' not in GPUS[0]:"),
    ("not a T4. Choose Runtime > Change runtime type > T4 GPU, then Run all.",
     "not an RTX A5000. All three runs use the same kind of GPU."),
    ("for _folder in ('/tmp', '/content'):", f"""\
if not os.path.ismount('{STORAGE}'):  # without it, everything would be lost when the machine is deleted
    raise RuntimeError('No storage is attached at {STORAGE}. Rent a machine with storage there, then run all cells.')
for _folder in ('/tmp', '{STORAGE}'):"""),
)


def paths(ed: dict, edition_literal: str) -> str:
    return _swap(cc.paths(ed, edition_literal),
                 (f"'{cc.RUNS_DIR}/{ed['run']}'  # copied to Drive by", f"'/tmp/runs/{ed['run']}'  # copied to {STORAGE} by"))


def drive(ed: dict) -> str:
    return _swap(cc.drive(ed),
                 ("# Each attempt has its own Drive folder.", "# Each attempt has its own folder."),
                 ("""\
if not os.path.isdir('/content/drive/MyDrive'):  # a headless run mounts Drive first
    from google.colab import drive
    drive.mount('/content/drive')
""", ""),
                 ("# Drive uploads in the background, so a listed file can be absent or cut short: every hash is checked.",
                  "# A session can end in the middle of a copy, so a file can be absent or cut short: every hash is checked."),
                 (cc.SAVED_TO, f"{SAVE_ROOT}/split-v2-runs"),
                 ("or older when it was not uploaded in time;", "or older when a session ended while writing it;"))


CARRIER_SOURCE = _swap(cc.CARRIER_SOURCE, ("Colab\\'s own packages", "the machine\\'s own packages"))
FETCH_SOURCE = _swap(cc.FETCH_SOURCE, (cc.DRIVE_ROOT, SAVE_ROOT))
RESUME_SOURCE = _swap(cc.RESUME_SOURCE, ("# the drive cell has", "# an earlier cell has"),
                      ("the copy from Drive differs.", f"the copy from {STORAGE} differs."))
SAVE_SOURCE = _swap(
    cc.SAVE_SOURCE,
    ("""\
    from google.colab import drive
    drive.flush_and_unmount(timeout_ms=30 * 60 * 1000)  # Drive uploads in the background: wait until it is done
""", """\
    os.sync()  # everything is written to the storage before the machine is deleted
"""),
    ("files copied, checked (SHA-256) and uploaded:", "files copied and checked (SHA-256):"),
    ("NOT SAVED TO DRIVE: {exc!r}. Download {RUN_DIR} before ending the session.",
     f"NOT SAVED TO {STORAGE}: {{exc!r}}. Download {{RUN_DIR}} before deleting the machine."))

# After the driver is imported: the same stages, with another model behind the two functions that build one. The
# edition also says whether to train in half precision, as all six earlier runs did.
_IMPORTED = "import kaggle_driver  # noqa: E402\n"
_RECIPE = "dataclasses.replace(_published(edition), seed=SEED)"
SPLIT2_DRIVER_SOURCE = _swap(cc.SPLIT2_DRIVER_SOURCE, (_IMPORTED, _IMPORTED + """\
from rice_pest_detector import train as _train  # noqa: E402
from rice_pest_detector import yolox  # noqa: E402

os.environ.setdefault('RPD_WEIGHTS', str(Path(__file__).parent))  # scratch: the COCO weights are not an output
_train.build_model = yolox.build_model
kaggle_driver.export_module().load_trained = yolox.load_trained
"""), (_RECIPE, _RECIPE.replace("seed=SEED", "seed=SEED, fp16=edition['fp16']")),
   ("torch.backends.cudnn.benchmark = False\n", """\
torch.backends.cudnn.benchmark = False
# A T4 computes float32 exactly as float32. This GPU would use the shorter TF32 format for some of it by default.
torch.backends.cudnn.allow_tf32 = False
torch.backends.cuda.matmul.allow_tf32 = False
"""),
   ("# Drive may still be uploading the newest", "# the newest can be cut short"),
   ("{epoch} copied to Drive'", f"{{epoch}} copied to {STORAGE}'"),
   ("NOT copied to Drive:", f"NOT copied to {STORAGE}:"))


def intro(ed: dict) -> str:
    return _swap(cc.intro(ed),
                 ("(Colab T4)", "(Runpod, RTX A5000)"),
                 ("your own Colab compute units", "your own Runpod credit"),
                 ("one T4 GPU, Internet)", f"one RTX A5000 GPU, Internet, storage attached at `{STORAGE}`)"),
                 ("2. Mounts Google Drive and opens a folder for this attempt,",
                  f"2. Opens a folder on `{STORAGE}` for this attempt,"),
                 ("without touching Colab's preinstalled", "without touching the machine's preinstalled"),
                 ("archive from Drive if a matching", f"archive from `{SAVE_ROOT}` if a matching"),
                 ("is copied to Drive every", f"is copied to `{STORAGE}` every"),
                 ("8. Copies the outputs to Drive.", f"8. Copies the outputs to `{STORAGE}`."),
                 ("- Runtime: **T4 GPU**. Start from a new session and choose **Run all** once.",
                  (f"- Machine: a Runpod Pod with one **RTX A5000**, an NVIDIA driver for CUDA 13.0 or later, a 50 GB "
                   f"container disk and at least 20 GB of storage at `{STORAGE}`. Run all cells once, from a new session. Runpod charges for the "
                   "machine until you delete it, and for the storage until you delete that too.")),
                 ("- If the session ends early, make sure it is closed, then choose **Run all** in a new one.",
                  ("- If the session ends early, make sure it is closed, then run all cells in a new one with the same "
                   "storage.")),
                 ("last complete copy on Drive,", f"last complete copy on `{STORAGE}`,"),
                 ("5. Fine-tunes `yolox-l` for", "5. Fine-tunes YOLOX-L from its COCO weights for"),
                 ("- Time: about 7 hours, by the time the 2026-11-14 seed runs took on a Kaggle T4. Not yet measured on Colab.",
                  "- Time: not measured before the first of these runs."))


def fit_text(ed: dict) -> str:
    return _swap(cc.fit_text(ed),
                 ("it is copied to Drive with", f"it is copied to `{STORAGE}` with"),
                 ("fp16 autocast, with the Hungarian matcher and the losses in float32",
                  "fp16 autocast, with the label assignment (SimOTA) and the losses in float32" if ed["fp16"] else
                  "full precision (float32)"),
                 ("pixels; 300 queries.",
                  ("pixels, 0 to 255 in BGR order inside the model. Overlapping boxes of one species are removed after "
                   "the network (overlap limit 0.65); at most 300 boxes a photo.")),
                 ("These are the published recipe's values, not tutorial values:",
                  ("These are the r50-v5 recipe's values, not the YOLOX authors': their method also mixes and distorts "
                   "photos, trains for 300 epochs with another optimiser and averages the weights, so YOLOX-L may do "
                   "better with it than it does here. Also:")))


def interpret(ed: dict) -> str:
    return f"""## How to read the results

- **One run decides nothing.** The results are read once, after all three YOLOX-L runs are finished and checked.
- **The threshold is not YOLOX's own.** The evaluation above counts at {ed['threshold']}, the threshold published for \
r50-v5. It is a second reading: the figure the project judges chooses the threshold again on split v2, out of fold.
- **What the comparison can say.** It compares the two models trained with one recipe. It does not show how well \
YOLOX-L can do with its authors' own training method.
- **What the evaluation does not show.** It uses validation photos from the same dataset; it says nothing about other \
traps, cameras or regions. YOLOX-L was pretrained on COCO, which cannot be shown to exclude similar images. Scores are \
not calibrated probabilities; the review flag (`review_below` = {ed['review_below']}) is r50-v5's.
- **Counting rule.** A detection is counted when its score is at least the threshold."""


def split2_text(ed: dict) -> str:
    return f"""\
## YOLOX-L baseline on split v2, training seed {ed['seed']}

This is **one of three runs**, not a published edition. It trains YOLOX-L (54 million parameters, Apache-2.0) with \
the r50-v5 recipe on **split version 2**, which keeps every capture session in one split, with training seed \
**{ed['seed']}** and PyTorch's deterministic CUDA settings on. The three runs ask whether r50-v5 or YOLOX-L counts \
better when both are trained the same way. The rules were written before any run, in "YOLOX-L baseline" of the \
repository's `docs/evaluation-record.md`.

The figures come from the trained model's own detections. If the ONNX export or its reload check fails, the \
problem is written to `onnx_problems.json` and the notebook goes on.

The test split is not evaluated: this notebook has no test-look cell and does not download the test annotations \
file. The section "What did not work" is about earlier models on split version 1."""


REFERENCES = _swap(cc.REFERENCES, ("5. COCO evaluation", """\
5. Z. Ge et al., "YOLOX: Exceeding YOLO Series in 2021". [arXiv:2107.08430](https://arxiv.org/abs/2107.08430). \
Code and weights: [github.com/Megvii-BaseDetection/YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), Apache-2.0
6. COCO evaluation"""), ("\n6. Rice pest detector, the project", "\n7. Rice pest detector, the project"),
                   ("\n7. Rice pest detector, the published", "\n8. Rice pest detector, the published"))
