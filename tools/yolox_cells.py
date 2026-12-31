"""Cell sources for the YOLOX-L runs on split v2 (used by tools/build_notebook.py).

Everything that trains, saves, resumes, evaluates and exports is the six split v2 runs' own code
(tools/colab_cells.py). This module changes the wording and tells the driver to build YOLOX-L instead.
"""

from tools import colab_cells as cc
from tools.colab_cells import (  # noqa: F401  (the cells all split v2 runs share)
    CARRIER_SOURCE,
    DID_NOT_WORK,
    ENV_LOG_SOURCE,
    EVALUATE_SOURCE,
    EXPORT_SOURCE,
    FETCH_SOURCE,
    FIT_SOURCE,
    INFERENCE_SOURCE,
    RELOAD_SOURCE,
    RESUME_SOURCE,
    RUNTIME_SOURCE,
    SAVE_SOURCE,
    SUMMARY_SOURCE,
    VALIDATE_SOURCE,
    WORK,
    _swap,
    carried,
    drive,
    paths,
    problem,
    seed_stage_source,
)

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
"""), (_RECIPE, _RECIPE.replace("seed=SEED", "seed=SEED, fp16=edition['fp16']")))


def intro(ed: dict) -> str:
    return _swap(cc.intro(ed),
                 ("5. Fine-tunes `yolox-l` for", "5. Fine-tunes YOLOX-L from its COCO weights for"),
                 ("- Time: about 7 hours, by the time the 2026-11-14 seed runs took on a Kaggle T4. Not yet measured on Colab.",
                  "- Time: not measured before the first of these runs."))


def fit_text(ed: dict) -> str:
    return _swap(cc.fit_text(ed),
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
