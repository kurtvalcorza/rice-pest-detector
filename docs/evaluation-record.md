# Evaluation record

## Data preparation

Date: 2026-10-13. Command: `python -m rice_pest_detector.manifest --dataset-root <riceprotek-insects-v28/datasets> --out data`. YOLO-seg polygon label rows are converted to min/max boxes.

### Near-duplicate threshold (diagnostic)

dHash on one representative per family (published valid/test original, else first non-grayscale variant, else first), 1,684 families:

| Hashed images | max_distance | Groups | Largest group (families) | Largest % | Multi-family groups |
| :-- | --: | --: | --: | --: | --: |
| representatives | 0 | 1,676 | 3 | 0.18% | 7 |
| representatives | 1 | 1,600 | 21 | 1.25% | 37 |
| representatives | 2 | 1,330 | 281 | 16.69% | 42 |
| representatives | 3 | 1,105 | 563 | 33.43% | 17 |
| representatives | 4 | 978 | 699 | 41.51% | 8 |
| all variants (first attempt) | 4 | 905 | 779 | 46.26% | 2 |

Rule: the largest d whose largest group holds at most 2% of families. Chosen **DEDUP_MAX_DISTANCE = 1**. Hashing all variants at d=4 chained 779 families into one group, which the split sent to val (634/914/136 families).

### Cross-split nearest-neighbour check (diagnostic)

The dedup rule fixes d=1 so that no group exceeds 2% of families; it does not claim that families at larger distances are different scenes. `tools/nn_leakage_check.py` reports, for each val/test family, the Hamming distance from its representative to the nearest train representative (same representative rule as the split):

```
python -m tools.nn_leakage_check --dataset-root <riceprotek-insects-v28/datasets>
```

| Split | Families | Min distance | Within d<=2 | Within d<=4 |
| :-- | --: | --: | --: | --: |
| val | 253 | 2 | 51 | 106 |
| test | 252 | 2 | 42 | 103 |

Manual inspection of the close pairs: all inspected pairs were single-insect photos with different IMG numbers, pixel correlation 0.74-0.97. Three test pairs above 0.95 were inspected by eye on 2026-11-14: `img_2657` / `img_1918`, `img_2427` / `img_2267`, `img_2569` / `img_2308`. Each is a different single rice black bug on a plain white background (different leg and antenna positions; in the second pair the test photo shows the underside and the training variants the back). The high correlation comes from the shared background and one dark body, not a shared scene. No pair is a duplicate, so no test figure changes.

The 2% rule protects the split; it is not a definition of a duplicate.

### Reporting note for later gates

Count accuracy will also be reported split by reference count (1 vs 5 or more). About 46% of val/test images contain exactly one insect, so a pooled count accuracy overstates counting skill on crowded scenes.

### Result

```json
{"images": {"train": 4948, "val": 253, "test": 252}, "families": 1684, "groups": 1600, "excluded_families": 1}
```

Checks (script over `data/split_manifest.json`):
- Families per split: train 1,179 / val 253 / test 252 (70.0 / 15.0 / 15.0%). Groups: 1,122 / 239 / 239.
- Leakage: 0 families and 0 groups appear in more than one split.
- Exclusions: 1 family, `img_2002` (missing label). No malformed-row exclusions.
- Eval selection rule: val 56 published-original + 197 first-colour; test 38 + 214.
- Images with polygon-derived boxes: 516 of 5,453 manifest images (12,149 polygon rows).
- Build environment: Pillow 12.3.0, numpy 2.5.4 (venv used to build `data/`; dHash and the image-grey test depend on them).
- JSON size: 19.4 MB total (split_manifest 9.6 MB, annotations_train 9.0 MB, val 0.4 MB, test 0.5 MB).

## Training module

- Base checkpoint: `PekingU/rtdetr_r18vd` pinned at revision `ac77a11ff0170a41b771c03264987f8ce2b0d753` (resolved 2026-10-13 via HfApi.model_info).
- Environment for module tests and CPU smoke run: torch 2.14.1+cpu, transformers 4.57.6, scipy 1.18.1 (required by `RTDetrHungarianMatcher`; added to the `train` extra).
- Tests: `pytest tests/test_train.py -m torch` passes (collate; checkpoint round trip restores epoch, best metric, optimiser and scheduler state under `torch.load(weights_only=True)`).
- CPU smoke run (8 train images, 4 val images, 1 epoch, batch 2, fp16 off): completed; `history.jsonl` has 1 line, `last.pt` and `best.pt` written to `runs/smoke/` (gitignored). Val mAP50 on 4 images was 0.0025 after one epoch, which is noise; only completion is claimed. Not a training result.

## Colab data path

Evidence for the archive layout and digest, checked 2026-10-13:

- **Member prefix (`datasets/`).** An earlier audit of the archive lists 200 records whose `zip_member.name` values are real archive members, for example `datasets/02_detection_dataset/train/images/IMG_1187_JPG.rf.38552e3f914b5b17b7d012228e5380c6.jpg`. That file was built from the real archive with CRC checks, so the `datasets/` prefix in `archive_member` is consistent with the archive.
- **Archive SHA-256.** An earlier audit of the dataset records `f4a0409977e0615e34f3cf2b936a5ca9dd3a91b153d239e314334ea40c2537f7` for the 1,005,857,218-byte archive, measured 2026-09-28 on a local copy whose size and MD5 matched Zenodo. This is the value in `ZENODO_SHA256`.
- **Zenodo record.** `https://zenodo.org/api/records/20066074` (fetched 2026-10-13, 4.7 KB JSON; the archive was not downloaded) lists one file, `datasets.zip`, with `md5:24960c245a3a21b63be95314cc7467da`. It gives no member names and no SHA-256, so it corroborates size and MD5 only.

Final end-to-end check: the first Colab run is the last verification of the prefix and digests together.

Contingency: if the first run raises `KeyError` naming a member, `extract_members` has found the member missing. Correct the `archive_member` prefix in `manifest.py`, regenerate `data/` and update this section with the observed layout.

## Colab run instructions

1. In a browser, open colab.research.google.com, File > Upload notebook, pick `notebooks/train_colab.ipynb`, set Runtime > Change runtime type to T4 GPU, then Run all and accept the Drive consent popup. Use the browser, not an editor connected to a Colab runtime: on 2026-10-13 `drive.mount` failed from an editor with `credential-propagation:enable failed, reason: read ECONNRESET`.
2. If the Zenodo download fails, copy the local `datasets.zip` to Drive `rice-pest-detector/datasets.zip` and Run all again. The notebook prefers that copy and verifies it against the same size, MD5 and SHA-256 pins.
3. After a disconnect, Run all again; training resumes from the last checkpoint on Drive.
4. Check Drive Trash after epoch 2: overwritten checkpoints may land in Trash and count against quota. Empty it if free space falls under 20 GB (the drive cell prints free space at start and warns below 20 GB).
5. Wait for Drive sync to finish before closing the session.
6. When finished: File > Download > .ipynb, and copy `best.pt`, `history.jsonl`, `test_metrics.json` and the `env-<UTC timestamp>.txt` log from Drive `rice-pest-detector/run-r18/` to the local repo's `runs/run-r18/` (gitignored).
7. The agent then keeps the executed notebook in the maintainers' records (not in this repository), confirms its source matches the committed notebook, and records `test_metrics.json` and the `best.pt` SHA-256 here, labelled **hosted-executed**.

## Run r18-1 (2026-10-13), hosted-executed

Evidence: the executed notebook `train_colab.executed.ipynb`, kept in the maintainers' records and not distributed with this repository (SHA-256 `44c0c5d98345ef81200670ff0e7d67bbf2ab58a63fc75f4b011a170e7dd34a86`). Its 24 cell sources match the committed `notebooks/train_colab.ipynb` of that run, ignoring the `# @title` lines Colab added.

- Runtime: **NVIDIA A100-SXM4-40GB**, not the planned T4. Python 3.13.15, torch 2.11.0+cu130, transformers 4.57.6.
- The export is a later session: the fit cell printed `resumed at epoch 60, best val mAP50 0.8287`, and the test cell printed an existing `test_metrics.json`. Training and the test evaluation ran in earlier sessions whose outputs are not in this file.
- Selected checkpoint: **epoch 3 of 60**, `best.pt` SHA-256 `d970154fe242143813ef453afbe0a12a702258b3197fcf620e2922569185afa3`.
- The test split has been evaluated once, on this checkpoint.

| Test metric (threshold 0.5) | Value | Gate |
| :-- | --: | :-- |
| Species-grouped mAP50 | 0.835 | >= 0.80: met |
| Four-class mAP50 | 0.720 (RBB_F 0.852, RBB_M 0.638, WSB_F 0.618, WSB_M 0.770) | each sex class >= 0.70: not met (2 of 4 below) |
| Count accuracy | 0.456 | >= 0.80: **not met** |
| Detections kept at 0.5 | **0** (confusion lists all 3,320 test insects as missed) | |

**Finding: the model keeps no detections at the 0.5 threshold.** mAP is computed from all detections (threshold 0.0) and only needs correct ranking, so it is unaffected; counts and confusion use detections scoring >= 0.5. Count accuracy 0.456 equals the no-detection baseline exactly (115/252, recomputed 2026-10-14 with `metrics.count_accuracy` on all-zero predictions; val baseline 0.474). `infer.postprocess` scores are standard (sigmoid, max over classes), so the scores themselves are low. Likely contributors, not yet confirmed: an early (epoch 3) checkpoint whose scores are still low, and whatever kept validation mAP from improving after epoch 3. Diagnosis needs `history.jsonl` and `best.pt` from Drive.

Not yet known: the training curve, the validation score distribution and a validation-chosen threshold. Any threshold change is chosen on validation only; the test result above stays the recorded one.

## Review fixes (2026-10-14)

An external review of the notebook (2026-10-14) was triaged with the owner. Built and CPU-tested (86 tests pass); not yet hosted-executed.

- **fp16 matching.** `build_model` wraps the model's loss so the Hungarian matcher and all losses (final, auxiliary, encoder) run in float32 with autocast off. In float16 the matcher's `log(p + 1e-8)` can produce inf costs that scipy rejects before the finite-loss check runs. CPU torch cannot run the matcher in half precision, so the test pins the contract: under autocast every tensor reaching the loss is float32.
- **Skipped updates.** An update is skipped when the clipped gradient norm is non-finite. History rows now log `updates`, `skipped_updates`, `nonfinite_loss_steps` and `grad_scale`.
- **Best checkpoint.** `best.pt` now holds weights, score, epoch and experiment fingerprint in one atomic file; `best.json` is a readable copy only. `load_best` still reads the r18-1 bare state_dict.
- **Resume identity.** `last.pt` stores an experiment fingerprint (config except `num_workers`, manifest hash, val annotations hash). A mismatch stops with the changed fields and asks for a new `RUN_DIR`. Python, NumPy, torch and CUDA RNG state are restored on resume.
- **History.** A truncated final `history.jsonl` line is dropped with a warning; corruption anywhere else still raises.
- **Cached test result.** `test_metrics.json` records the full evaluation identity (best.pt, manifest, annotations, threshold, evaluator version) and `check_cached_test` refuses any mismatch. The r18-1 record predates this and is checked on the weights hash only.
- **Count metrics.** Per the owner (2026-10-14), the count-accuracy gate stays at >= 80% but is always reported beside the no-detection baseline, per-species MAE, signed bias, exact-count rate, presence recall and MAE by density (1-9, 10-29, 30+). `evaluate` also reports detections kept and per-image top-score quantiles.
- **Labels.** NaN and inf coordinates are rejected.
- **GPU.** The notebook stops at the versions cell if no GPU is attached.
- **EXIF.** Scanned all 5,453 manifest images in the local archive copy: every image is 640x640, none has a rotation tag, all sizes match the manifest. No issue. From 2026-11-03 calibration (`tools/calibrate_scores.py`, `require_upright`) refuses a validation photo that carries an EXIF rotation tag or whose size differs from the manifest, because the manifest's boxes are in the stored frame and `preprocess` turns the pixels upright. Training and its evaluation (`train.py`) are not guarded: the notebooks embed that source and stay byte-identical to their 2026-10-20 baseline, so a rotated photo added later would still be mis-boxed there. A known limitation, harmless on the current data.
- **Line endings.** `.gitattributes` forces LF for `data/*.json`; with `core.autocrlf=true` they had been checked out as CRLF, which made `build_notebook.py --check` fail on this machine.

Deferred to the model card: the holdout is a family-grouped re-split (most val/test images are first-colour export variants, 197/253 and 214/252), there are no pest-free images, and no field-readiness claim is made.
## Base vs fine-tuned (2026-10-16), validation only

Question: how much did fine-tuning add over the starting checkpoint? `PekingU/rtdetr_r18vd` is COCO-pretrained and COCO has no rice-pest classes, so the base model cannot be scored as-is. "Base" here is the pinned checkpoint with the freshly initialised 4-class head, which is the model at the start of training. The head is random, so it was scored under three seeds (20261013 = training seed, 1, 2). Both models go through `train.evaluate` (evaluator v2) on the 253 validation images; the test split was not read.

Command: `python -m tools.compare_base_vs_finetuned --best runs/run-r18/best.pt --image-root <riceprotek-insects-v28>/datasets --out runs/run-r18/base_vs_finetuned_val.json` (CPU). Check: the fine-tuned species mAP50 (0.829) and four-class values reproduce the training log's epoch-3 row exactly.

| Validation metric | Base, untrained head (3 seeds) | Fine-tuned r18-1 (best.pt) |
| :-- | --: | --: |
| Species-grouped mAP50 | 0.001-0.007 | **0.829** |
| Four-class mAP50 | 0.001-0.003 | **0.704** |
| RBB_FEMALE / RBB_MALE | <= 0.008 / <= 0.004 | 0.850 / 0.667 |
| WSB_FEMALE / WSB_MALE | 0.000 / <= 0.001 | 0.519 / 0.780 |
| Count accuracy at 0.5 (baseline 0.474) | 0.004-0.423 | 0.474 (0 detections kept) |
| Count accuracy at 0.04 demo threshold | 0.000 (all 300 queries kept per image) | **0.632** |
| Count MAE at 0.04, RBB / WSB | 111-246 / 44-178 | **1.09 / 2.75** |
| Per-image top score, max | 0.71-0.82 | 0.25 |

Reading:

- **Fine-tuning is where all detection skill comes from.** The base model's mAP50 is effectively zero; the fine-tuned model reaches 0.829 (species) and 0.704 (four classes). Most of that arrives in the first epoch (0.728 species mAP50 after epoch 0 in `history.jsonl`), peaks at epoch 3 (0.829), then plateaus near 0.80 for the remaining 56 epochs.
- **The untrained head is not "low-scoring"; it is randomly confident.** Its top scores reach 0.71-0.82, so at 0.5 it keeps hundreds to thousands of wrong boxes, and its count accuracy swings with the seed (0.004-0.423), always at or below the do-nothing baseline. Fine-tuning taught the model *where* insects are (high mAP) but pushed every score below 0.25. The low scores are produced by training, which supports the calibration diagnosis rather than an undertrained head.
- **Counts at the demo threshold** (chosen on this same split, so optimistic): fine-tuned MAE is about 1 insect per image for rice black bug and about 3 for white stemborer, worsening with density (WSB 30+ per image: MAE 15.8). Both species are found on 97-99% of the images where they occur (presence recall).

### Outside reference: the dataset's own detector benchmark

The dataset ships detector results (`06_benchmark_tables/yolo/yolo_comparison_outputs/`): YOLO11s, YOLO12s and YOLO26s, 20 epochs, four-class mAP50 **0.860-0.872** on the authors' validation split (per class: RBB_F 0.93-0.95, RBB_M 0.90-0.93, WSB_F 0.69-0.72, WSB_M 0.90-0.91). This is a reference, not a like-for-like comparison: the authors' split is not our family-grouped, near-duplicate-free split, which removes export variants of the same tray from the holdout and is expected to score lower. Two things transfer anyway. WSB_FEMALE is the weakest class in every model, theirs and ours. And r18-1's four-class 0.704 sits well below their 0.86-0.87, so a larger backbone (r50) or YOLO-class baseline on our split is worth a run before concluding RT-DETR-r18 is the right model. The `transformer/` tables (Swin-T 0.918, ViT-B/16 0.897 accuracy) are single-insect crop classifiers, not detectors, and are not comparable.

## Score calibration (2026-10-16), validation only

Owner decision (2026-10-16): calibrate r18-1 before retraining. `tools/calibrate_scores.py` runs the exported ONNX model (`models/rice-pest-r18-1.onnx`, sha 8ffc7841…) on the 253 validation images and keeps detections scoring >= 0.01. Each detection is labelled true if it claims an unclaimed same-species truth box at IoU >= 0.5 (greedy, score order). The tool then fits Platt scaling, p = sigmoid(a * logit(score) + b). Calibration is monotone, so in the app it is exactly a threshold change: no code change, no contract change. To keep the estimate honest, every count result is also reported out-of-fold: 5 folds with images grouped by family, as the splits are, and the count-optimal (MAE) threshold re-chosen inside the same folds. The test split was not read.

Command: `python -m tools.calibrate_scores --onnx models/rice-pest-r18-1.onnx --dataset-root <riceprotek-insects-v28> --out runs/run-r18/calibration_val.json --cache runs/run-r18/val_dets_onnx.json`.

Fit: a = 4.15, b = 12.63 on 24,831 detections (2,837 true; 2,913 truth insects). A calibrated probability of 0.5 corresponds to **raw score 0.046**. Per-fold refits give a 3.96-4.32 and a raw threshold of 0.044-0.048, so the fit is stable. Expected calibration error falls from 0.092 (raw scores) to 0.019 (out-of-fold). Observed precision by raw score: 0.3% at 0.01-0.02, 14% at 0.02-0.04, 65% at 0.04-0.06, 81% at 0.06-0.10, 94% at 0.10-0.15.

| Validation counting rule | Count accuracy (gate 0.80) | MAE RBB / WSB | Bias RBB / WSB | WSB MAE, 30+ per image |
| :-- | --: | --: | --: | --: |
| No detections (baseline) | 0.474 | 4.77 / 6.75 | -4.77 / -6.75 | 44.4 |
| Specified threshold 0.5 | 0.474 | 4.77 / 6.75 | -4.77 / -6.75 | 44.4 |
| Calibrated p >= 0.5 (raw 0.046), out-of-fold | 0.597 | 1.36 / 2.87 | -0.84 / -0.53 | 17.9 |
| Count-optimal threshold (raw 0.04), out-of-fold | **0.632** | 1.09 / 2.75 | -0.45 / +0.87 | 15.8 |
| Expected count (sum of calibrated p), out-of-fold | 0.549 | 1.40 / 2.72 | -0.67 / +0.22 | 15.7 |

Reading:

- **Calibration fixes what the scores mean, not how well the model counts.** After calibration a score is an honest probability, and the 0.5 rule keeps detections again. But every counting rule tops out at 0.60-0.63 count accuracy on validation, well short of the 0.80 gate.
- **The 0.04 demo threshold holds up out-of-fold.** It was re-chosen as 0.04 in all 5 folds, so its out-of-fold result equals the in-sample one (0.632). Its sitting just below the calibrated 0.046 is consistent: counting is best when a few doubtful detections are kept.
- **Density is the remaining failure.** White stemborer trays with 30+ insects are miscounted by about 16-18 per image under every rule. That is a detection-recall limit, which calibration cannot move.
- **Solver note.** Plain Newton oscillated and overflowed on these scores (a = -7.6e7 on the first run). The fit now halves each step until the penalised likelihood improves, and a regression test runs on the cached real detections.

**Test split not run.** This step was planned with a second test look, which needs an explicit owner exception; none was requested, because the best validation result (0.632) is already below the 0.80 gate: a test run could only confirm a failure and would spend the holdout's second and last look. Recommended next step: retrain (r50 backbone, or a YOLO baseline on this split for comparison) aimed at dense-tray recall, then calibrate the new model on validation and spend the test look on that. For the app's demo mode, either 0.04 or the calibrated 0.046 is defensible; 0.04 stays, as it counts best.


## Figures used in the teaching decks (2026-10-16)

The HTML decks in `docs/presentations/` quote figures that were computed from run files but not yet written here. They are recorded now, generated from the files named, so every deck number has a source. Dataset facts on the decks (6,760 published training images, 1,353 families, 0 pest-free images, 0 of 7,098 metadata rows with capture date, place or trap, trays of up to 106 insects) come from the dataset facts checked on 2026-10-13, now recorded in `specs/001-model-training/research.md`, R0.

**Training curve** (`runs/run-r18/history.jsonl`, 60 rows, epochs numbered from 0). Training loss 10.40 at epoch 0 to 3.39 at epoch 59. Validation count accuracy at threshold 0.5 took one value in all 60 epochs: 0.4743 (the no-detection baseline). Validation species mAP50 by epoch: 0.728, 0.687, 0.795, 0.829, 0.772, 0.786, 0.690, 0.775, 0.803, 0.796, 0.761, 0.752, 0.785, 0.782, 0.779, 0.709, 0.702, 0.785, 0.814, 0.806, 0.786, 0.796, 0.811, 0.738, 0.804, 0.732, 0.796, 0.786, 0.761, 0.794, 0.796, 0.789, 0.824, 0.807, 0.801, 0.806, 0.801, 0.787, 0.803, 0.796, 0.801, 0.791, 0.804, 0.800, 0.794, 0.797, 0.799, 0.799, 0.799, 0.792, 0.800, 0.798, 0.796, 0.796, 0.800, 0.798, 0.800, 0.799, 0.802, 0.799.

**Precision by raw score** (`runs/run-r18/val_dets_onnx.json`, from `tools/calibrate_scores.py`; validation, detections >= 0.01, labelled by greedy same-species IoU >= 0.5 matching):

| Raw score | Detections | Share that hit a real insect |
| :-- | --: | --: |
| 0.01-0.02 | 18,354 | 0.3% |
| 0.02-0.04 | 3,458 | 13.7% |
| 0.04-0.06 | 1,329 | 64.8% |
| 0.06-0.10 | 1,065 | 81.0% |
| 0.10-0.15 | 534 | 94.4% |
| 0.15-0.20 | 85 | 90.6% |
| 0.20-0.30 | 6 | 100.0% |

**Count error by density** (`runs/run-r18/base_vs_finetuned_val.json`, fine-tuned model, threshold 0.04, validation):

| Insects per photo (that species) | RBB photos | RBB MAE | WSB photos | WSB MAE |
| :-- | --: | --: | --: | --: |
| 1-9 | 148 | 0.77 | 42 | 2.33 |
| 10-29 | 38 | 2.66 | 47 | 6.32 |
| 30+ | 11 | 5.45 | 18 | 15.78 |

**ONNX export** (`models/rice-pest-r18-1.onnx`, 80,750,650 bytes = 80.75 MB; parity in `runs/run-r18/parity_val10.json`). Parity on 10 validation images at threshold 0.04: 126 detections compared, minimum box IoU 0.99999, maximum score difference 3.5e-07, 0 failures. Development note (2026-10-16, observed during development, not kept as an artefact): the first export traced the model in training mode and 0 of its 300 output rows matched PyTorch; exporting under `eval()` and `torch.no_grad()` fixed it, and `tests/test_export_onnx.py` guards the regression. Parity on the full test split, as the spec asks, has not been run. CPU latency on the reference laptop has not been measured.

## Run r50-1 plan (2026-10-16), not yet executed

Owner decisions (2026-10-16): the next run is the spec's fallback, RT-DETR-r50vd, at the same 640×640 contract, on a Colab **T4**.

- Base checkpoint: `PekingU/rtdetr_r50vd` pinned at revision `df939e661d8c52e80608d1ec566561aabd25a4e7` (resolved 2026-10-16 via HfApi.model_info; Apache-2.0).
- Notebook: `notebooks/train_colab_r50.ipynb`, generated by `python tools/build_notebook.py --revision df939e66… --variant r50` (has a `--check` mode). Run folder on Drive: `rice-pest-detector/run-r50`, so run r18-1's files are untouched.
- Changes from r18-1: batch 4 (r50 at batch 8 risks running out of a T4's 16 GB), 40 epochs (r18-1 peaked at epoch 3 of 60). Other settings are unchanged: learning rates, seed, fp16 with the float32 loss fix and the experiment fingerprint and resume checks. This is the first GPU run of the 2026-10-14 review fixes.
- Why r50 first: it keeps the whole pipeline, the ONNX contract, the app and the workshop's teaching CLI. A check on 2026-10-16 found that merging female and male scores into species scores barely moves r18-1 (highest score 0.251 → 0.266; validation count accuracy 0.632 → 0.648), so the low scores are not mainly the sex classes splitting the score. If r50 does not clearly cut the validation crowded-tray error (WSB 30+ MAE 15.8 for r18-1 at 0.04), the next lever is input resolution or a different detector family, both of which change the contract.

**Test-split exception (owner, 2026-10-16).** Run r18-1 used the spec's single test evaluation. The owner allows **one** further test look, for the chosen next model only, after its checkpoint, counting threshold and calibration have all been fixed on validation. The r50 notebook enforces this: its test cell refuses to run until `THRESHOLD` is set by hand to the validation-chosen value. After that look the test split has been seen twice; any public claim must say so.

Order after training: export r50 to ONNX with parity → validation analysis (`tools/compare_base_vs_finetuned.py`-style evaluation, `tools/calibrate_scores.py`, demo-threshold sweep) → decide on validation → set `THRESHOLD` → one test look → record here.

### Run r50-1: review corrections (2026-10-17)

A code and peer review of the r50 notebook (2026-10-17, static) was triaged:

- **Not a single-variable run.** Against r18-1, run r50-1 changes the backbone (r18 → r50), the batch (8 → 4 at the same learning rates, so twice the optimiser steps per epoch) and the schedule (60 → 40 epochs, with cosine annealing over 40). Any difference between r18 and r50 reflects all three. The plan above said "changes one thing"; that was wrong.
- **Training data repeats.** Train holds 1,179 photo families, many with several augmented copies, and there is no online augmentation, so each epoch passes over the same content several times. This fits both runs peaking early (r18-1 at epoch 3 of 60; r50-1 at epoch 4, counting from 0). The run was already in progress and the owner chose to let it finish; `best.pt` is selected on validation either way. For the next run: online augmentation, one copy per family per epoch, early-stopping patience, a learning-rate warmup and no weight decay on norms and biases.
- **Low raw scores are probably structural.** RT-DETR's class loss targets the matched box IoU, so small insects pull scores down whatever the backbone (inferred from the library design, not measured). r50-1 is judged on calibrated counts and crowded-tray error, never on raw counts at 0.5.
- **Test cell fixed before the test look** (r50 notebook only; r18 unchanged): the protocol check now runs before any cached test numbers are printed, and the result is written atomically.

### Run r50-1: prospectively documented decision rules (owner, 2026-10-17)

Fixed before any calibrated or count-threshold r50-1 result was computed. While training, the per-epoch logs show only mAP and counts at 0.5, where neither model keeps any detection.

Both models are measured the same way on the 253 validation images. Each uses its own count-optimal threshold, the lowest total MAE on the `tools/choose_demo_threshold.py` grid, chosen inside 5 family-grouped folds (`tools/calibrate_scores.py`). Results are out-of-fold. r18-1's reference values are already recorded: count accuracy 0.632, WSB 30+ MAE 15.8.

1. **Test look (the owner's one exception).** Spend it on r50-1 only if r50-1's out-of-fold validation count accuracy is **≥ 0.80**, the count gate. Otherwise keep the look for the next recipe, and report r50-1 on validation only.
2. **Replacing r18-1 as the demo and workshop model.** Replace only if both hold:
   - (a) on the 18 validation images with 30 or more white stemborers (one image per family), a paired bootstrap shows r50-1's absolute WSB count error is lower: 10,000 resamples of images, seed 20261017, and the 95% interval of mean(r50 error − r18 error) lies entirely below 0;
   - (b) r50-1's out-of-fold count accuracy is not below r18-1's 0.632.

   A replacement re-runs the app fixtures and the emulator steps.

## Run r50-1 (2026-10-17), hosted-executed, validation only

Executed with the Colab CLI on a Colab **T4**. Session started 2026-10-16 17:53 UTC; the notebook ran for 27,055 s (7.5 h): about 20 min of data download and verification, then 40 epochs at about 11 min each. The notebook was the committed `notebooks/train_colab_r50.ipynb` (SHA-256 `b70038cb…`), run unchanged. Its last cell stopped at the locked test look, as designed. Executed copy and CLI log: `runs/run-r50/` (not tracked).

- **Checkpoint:** best validation species mAP50 **0.906 at epoch 4** (counting from 0). `best.pt` SHA-256 `80145a85f9731201b6effdc14e8079a5b512ba5ec2c1c1f2bcaecbde0c7599b7`.
- **Training curve:** epoch 0 0.857, epoch 2 0.883, epoch 4 0.906; then a decline to 0.68–0.75 from epoch 15 and a plateau at 0.72–0.74 through epoch 39, while training loss fell from 19.1 to 4.75. As with r18-1, this is an early peak followed by overfitting (see the review corrections above).
- **Four-class mAP50 at the best epoch:** 0.798 (r18-1 best: 0.704). Per class at epoch 4 (`runs/run-r50/history.jsonl`): RBB_FEMALE 0.820, RBB_MALE 0.836, WSB_FEMALE 0.661, WSB_MALE 0.874, so 1 of 4 classes is below the 0.70 sex-class bar. WSB_FEMALE stays the weakest class. Its best epoch was a different one (0.737 at epoch 8).
- **ONNX:** `models/rice-pest-r50-1.onnx`, 171,753,457 bytes, SHA-256 `fc0b2cf4a23f9c6ca2436f15433b78ff437881be38d6c32b189e5d6383cb886f`, opset 17, same contract. Parity on 10 validation images at 0.04: 112 detections compared, minimum box IoU 0.99998, maximum score difference 7.8e-7, 0 failures (`runs/run-r50/parity_val10.json`).

**Validation counts** (`tools/calibrate_scores.py`, 5 family-grouped folds, out-of-fold):

| Rule | r18-1 count accuracy | r50-1 count accuracy | r50-1 MAE RBB / WSB | r50-1 WSB 30+ MAE |
| :-- | --: | --: | --: | --: |
| Count-optimal threshold (0.04 in every fold, both models) | 0.632 | **0.751** | 0.80 / 1.94 | 11.9 |
| Calibrated p ≥ 0.5 (raw 0.043) | 0.597 | 0.727 | 1.00 / 1.86 | 11.4 |
| Expected count | 0.549 | 0.684 | 1.21 / 2.09 | 13.9 |

Calibration error falls from 0.288 to 0.028 out-of-fold with Platt scaling (a = 3.07, b = 9.50). Raw scores remain low, as the review expected: the highest validation score on any image is 0.3149 for r50-1 and 0.2514 for r18-1 (the maximum over the 253 images of each image's top score, from `runs/run-r50/val_dets_onnx.json` and `runs/run-r18/val_dets_onnx.json`). The wave-2 entry below traces the low scores to a training-library bug.

**Prospectively documented rules, applied:**

1. **Test look: not spent.** r50-1's out-of-fold count accuracy is 0.751, below the 0.80 gate. The owner's one test exception stays unused for the next recipe.
2. **Replacing r18-1: both conditions met.** (a) On the 18 validation images with 30 or more white stemborers (18 families), the WSB absolute error falls from 15.78 (r18-1) to 11.89 (r50-1). The mean paired difference is −3.89, with a 95% bootstrap interval of [−7.56, −0.44] (10,000 resamples, seed 20261017), entirely below 0. r50-1 is better on 12 images and worse on 4. Signed bias: r18-1 +2.44, r50-1 +0.78. (b) Count accuracy 0.751 ≥ 0.632. Data: `runs/run-r50/dense_wsb_bootstrap.json`. (Rechecked 2026-12-29: the advantage holds when photos are grouped by session, but not quite by photo; see "Crowded-tray comparisons rechecked".)

**r50-1 therefore replaces r18-1 as the demo and workshop model.** It is still exploratory and still below the count gate. The demo threshold stays 0.04, so the workshop's 0.04 wording does not change. The "count accuracy 0.632" caveat becomes 0.751. Raw 0.06 maps to about 74% calibrated probability for r50-1 (77% for r18-1), so the 0.06 review flag stands. Swap done on 2026-10-17: the workshop's sample photos and reference counts were re-run on validation photos, and the emulator steps and quoted numbers were updated. The app pins no model yet; its demo runs r50-1 placed with `demo.json` until a wave-2 model is chosen and released.

## Wave 2 (2026-10-17): the denoising-loss fix and two challengers. Prospectively documented; all three results in

**Why.** Runs r18-1 and r50-1 were trained on transformers 4.57.6. In that version the main RT-DETR loss is computed over all decoder queries, including the 100 denoising queries: `modeling_rt_detr.py` sets `logits = outputs_class[:, -1]` and `loss_rt_detr.py` passes it to the criterion unsplit. Only the auxiliary outputs are split by `dn_num_split`; this was checked in the installed source on 2026-10-17. Both base configs set `num_denoising=100` and `auxiliary_loss=True`, so the bug was active. transformers v5.18.0 fixed it (PR #48528, "Fix D-FINE / RT-DETR main loss being computed over the denoising queries"). Inferred, not measured: Hungarian matching on the main loss can assign targets to noised ground-truth queries, which could explain the persistently low raw scores.

**Runs** (owner, 2026-10-17). All use the same family-grouped split, are judged on validation only and keep the r50-1 recipe unless stated otherwise:
1. **r50-v5**: RT-DETR-r50vd retrained on transformers ≥ 5.18 with the r50-1 recipe otherwise unchanged. This is the fair baseline.
2. **D-FINE-L**: `DFineForObjectDetection` from `ustc-community/dfine-large-coco` (COCO-only weights; the Objects365-pretrained variants may carry that dataset's terms), at 640 px with 300 queries.
3. **RF-DETR-M**: Apache-2.0 (N/S/M/L only), at its native 576 px. It starts after its preprocessing path is built and tested; runs 1 and 2 go first, in parallel.

**Prospectively documented rules** (owner-approved 2026-10-17, before any wave-2 result). Every comparison uses out-of-fold validation counts at each model's validation-chosen threshold (`tools/calibrate_scores.py`, 5 family-grouped folds) and the paired bootstrap on the 18 validation images with 30 or more white stemborers (10,000 resamples, seed 20261017):

- **A. r50-v5 vs the current demo (r50-1).** r50-v5 replaces r50-1 only if the 95% interval of mean(r50-v5 error − r50-1 error) lies entirely below 0 and its count accuracy is not below r50-1's 0.751.
- **B. Challengers vs r50-v5.** D-FINE-L or RF-DETR-M replaces the demo model only if its count accuracy beats r50-v5's and the 95% interval of mean(challenger error − r50-v5 error) lies entirely below 0.
- **C. Test look.** It stays unspent unless a model reaches out-of-fold validation count accuracy ≥ 0.80; then only the best such model gets it, once.
- **D. Ship gates.** No model ships without ONNX ≤ 200 MB, parity on 10 validation images and a measured CPU latency ≤ 5 s per photo on the reference laptop.

### Wave 2 results as of 2026-10-17 (r50-v5 and RF-DETR-M), validation only

Both runs were executed with the Colab CLI on Colab **T4**s, 40 epochs each, with the committed notebooks run unchanged; their last cell stopped at the locked test look. r50-v5 ran 22,268 s (6.2 h) and RF-DETR-M 21,108 s (5.9 h), in parallel sessions. D-FINE-L was still training at the time; its first attempt was interrupted when the laptop driving the CLI restarted, and it resumed from the Drive checkpoint on 2026-10-17 at 10:40 UTC (its results follow below).

| | r50-1 (current demo) | **r50-v5** | RF-DETR-M |
| :-- | --: | --: | --: |
| Best epoch (from 0) / species mAP50 | 4 / 0.906 | 1 / **0.937** | 3 / 0.933 |
| Four-class mAP50 at the best epoch | 0.798 | **0.861** | 0.837 |
| RBB_F / RBB_M / WSB_F / WSB_M | 0.820 / 0.836 / 0.661 / 0.874 | 0.927 / 0.829 / 0.826 / 0.863 | 0.900 / 0.787 / 0.785 / 0.876 |
| Highest validation score on any image | 0.3149 | 0.9359 | 0.9485 |
| Calibration error, raw scores | 0.288 | 0.046 | 0.035 |
| Count-optimal threshold (per fold) | 0.04 (all) | 0.48 (4 folds), 0.50 (1) | 0.44–0.48 |
| **Count accuracy, out-of-fold** | 0.751 | **0.834** | **0.846** |
| MAE RBB / WSB | 0.80 / 1.94 | 0.23 / 1.40 | 0.28 / 1.38 |
| WSB 30+ MAE (18 images) | 11.89 | **8.67** | 9.56 |
| `best.pt` SHA-256 | `80145a85…` | `e0ae635d…` | `5122c68a…` |

- **The denoising-loss fix explains the low scores.** With the same recipe and backbone, r50-v5's top score rises from 0.31 to 0.94, its raw scores are far better calibrated (error 0.046 over all detections, 0.120 over the counted ones; see "Calibration audit (2026-11-07)"), and its count-optimal threshold moves from 0.04 to 0.48. All four sex classes now clear the 0.70 bar on validation, for both new models.
- **Threshold grid edge.** The count-optimal search grid stops at 0.50 (`tools/choose_demo_threshold.py`). One r50-v5 fold chose 0.50, so its threshold may be capped by the grid. Recorded, not changed: the grid was fixed before these results.
- **Early peaks again.** Both runs reach their best validation species mAP50 within the first four epochs and then drift down slowly (r50-v5 0.908 and RF-DETR-M 0.891 at epoch 39), much less steeply than r50-1.

**Prospectively documented rules, applied:**

- **A. r50-v5 vs r50-1: both conditions met.** On the 18 dense white-stemborer images, the WSB error falls from 11.89 to 8.67. The mean paired difference is −3.22, with a 95% bootstrap interval of [−7.17, −0.17] (10,000 resamples, seed 20261017), entirely below 0. r50-v5 is better on 12 images and worse on 5. Signed bias: r50-1 +0.78, r50-v5 −4.56 (r50-v5 undercounts dense trays). Count accuracy 0.834 ≥ 0.751. **r50-v5 qualifies to replace r50-1.** Data: `runs/run-r50v5/dense_wsb_bootstrap_vs_r50-1.json`. The bootstrap code reproduces the r50-1 vs r18-1 interval above exactly. **Correction, 2026-12-29:** the rule was met as written, but the crowded-tray advantage is not clear: a paired t interval on the same 18 differences is [−7.11, +0.67], which includes 0. See "Crowded-tray comparisons rechecked".
- **B. RF-DETR-M vs r50-v5: not met.** Count accuracy is higher (0.846 > 0.834), but the dense-tray interval is not below 0: WSB 30+ error 9.56 vs 8.67, mean paired difference +0.89, 95% interval [−0.72, +3.11]; better on 6 images, worse on 7. Data: `runs/run-rfdetr-m/dense_wsb_bootstrap_vs_r50-v5.json`.
- **C. Test look: not yet spent.** Both models clear 0.80 out-of-fold count accuracy, so the look becomes available, for one model, once, after D-FINE-L is judged.
- **D. Ship gates: both models pass.**

| Gate | r50-v5 | RF-DETR-M |
| :-- | --: | --: |
| ONNX size (≤ 200 MB) | 171.7 MB (`rice-pest-r50-v5.onnx`, SHA-256 `dc3927ae…`) | 122.0 MB (`rice-pest-rfdetr-m.onnx`, SHA-256 `07161f11…`), input 576×576 |
| Parity, 10 validation images at the operating threshold 0.48 | 145 detections, max score diff 4.9e-6, min IoU 0.99999, 0 failures | 127 detections, max score diff 5.1e-6, min IoU 0.99999, 0 failures |
| CPU latency per photo, median of 10 (≤ 5 s) | 1.14 s | 0.33 s |

Parity at 0.04, compared query by query: RF-DETR-M matched on all 717 queries. r50-v5 matched on 9 of 10 images; on one image a single query near the 0.04 cut held a different proposal in each runtime (score difference 0.059). The kept counts were equal on every image, and the check at the operating threshold is clean. The repo's sort-order parity check reports this as a failure at 0.04, because many near-equal low scores swap order; the query-aligned comparison is in `runs/run-r50v5/parity_query_val10.json`.

**Demo swap to r50-v5 (owner, 2026-10-17), before D-FINE-L is judged.** r50-v5 replaces r50-1 as the demo and workshop model now; if D-FINE-L wins under rule B, a second swap follows. The demo threshold changes from 0.04 to **0.48**, the count-optimal threshold chosen in four of five folds. The low-confidence review flag keeps its meaning (a counted detection under about 75% likely to be real) and moves from raw 0.06 to **0.64**: Platt scaling (a = 2.30, b = −0.26) maps 0.64 to 0.74, and observed precision is 71% at raw 0.60–0.64 and 80% at 0.64–0.70 (`runs/run-r50v5/val_dets_onnx.json`). At 0.48 / 0.64 the flag marks 100 of the 253 validation photos, against 101 for r50-1 at 0.04 / 0.06.

### D-FINE-L (2026-10-18), validation only

Executed with the Colab CLI on a Colab **T4**, 40 epochs, with the committed notebook `notebooks/train_colab_dfine-l.ipynb` run unchanged. Its first attempt was interrupted when the computer driving the CLI restarted; the run resumed from its Drive checkpoint at epoch 3 (counting from 0) and finished on 2026-10-17 at 17:47 UTC (25,617 s for the resumed part). Its last cell stopped at the locked test look, as designed.

| | r50-v5 (demo) | **D-FINE-L** |
| :-- | --: | --: |
| Best epoch (from 0) / species mAP50 | 1 / 0.937 | 3 / **0.940** |
| Four-class mAP50 at the best epoch | 0.861 | 0.848 |
| RBB_F / RBB_M / WSB_F / WSB_M | 0.927 / 0.829 / 0.826 / 0.863 | 0.933 / 0.777 / 0.819 / 0.864 |
| Highest validation score on any image | 0.9359 | 0.9590 |
| Calibration error, raw scores | 0.046 | 0.048 |
| Count-optimal threshold (per fold) | 0.48 (4 folds), 0.50 (1) | 0.50 (4 folds), 0.48 (1) |
| **Count accuracy, out-of-fold** | **0.834** | 0.822 |
| MAE RBB / WSB | 0.23 / 1.40 | 0.28 / 1.38 |
| WSB 30+ MAE (18 images) | 8.67 | 8.56 |
| `best.pt` SHA-256 | `e0ae635d…` | `758e2d12…` |

- **B. D-FINE-L vs r50-v5: not met.** Count accuracy is lower (0.822 < 0.834), which alone fails the rule. On the 18 dense white-stemborer images the error is a tie: 8.56 vs 8.67, mean paired difference −0.11, 95% interval [−0.89, +0.72] (10,000 resamples, seed 20261017); better on 8 images, worse on 5. Data: `runs/run-dfine-l/dense_wsb_bootstrap_vs_r50-v5.json`.
- **Threshold grid edge.** Four of five folds chose 0.50, the top of the prospectively documented grid (`tools/choose_demo_threshold.py`), so D-FINE-L's count-optimal threshold may lie above it and its count accuracy may be understated. Recorded, not changed: the grid was fixed before any wave-2 result.
- **D. Ship gates: size and speed met; parity not met at the prospectively documented tolerance.** ONNX `rice-pest-dfine-l.onnx` 125.2 MB (SHA-256 `c823f5d8…`); CPU 0.14 s per photo (median of 10). At threshold 0.48 on the 10 parity images (D-FINE-L counts at 0.50; parity was not run there), the kept detections and classes are identical and box IoU is 1.000, but scores differ by up to 2.95e-3, above the spec's 1e-3. At 0.04, query by query, the largest score difference is 7.5e-3 (minimum IoU 0.989) and two images differ by one or two detections near the cut. Data: `runs/run-dfine-l/parity_val10_t048.json`, `runs/run-dfine-l/parity_query_val10.json`.

**Result of wave 2.** r50-v5 stays the demo model: it met rule A (on an interval later found too narrow; see "Crowded-tray comparisons rechecked"), and neither challenger met rule B. Three models clear the 0.80 out-of-fold count-accuracy line (RF-DETR-M 0.846, r50-v5 0.834, D-FINE-L 0.822), so the single test look (rule C) is now available, for one model, once.

### Test look (rule C), 2026-10-18: r50-v5 at 0.48

**Owner decision (2026-10-18):** the single test look goes to r50-v5, the model the rules chose and the app ships, at its validation-chosen threshold 0.48. Run once, locally on CPU, with the repository's own evaluation code: the same `evaluation_id`, `check_cached_test`, `evaluate` and atomic write as the notebook's locked test cell; the model was rebuilt from the base config and `best.pt` loaded. The result is bound to the weights, manifest, annotations, threshold and evaluator version (`runs/run-r50v5/test_metrics.json`: `best.pt` `e0ae635d…`, manifest `d505f2d6…`, annotations `d602a8d8…`, threshold 0.48, evaluator version 2).

| Gate (`specs/001-model-training`, SC-002 to SC-006) | Test, 252 images | Validation, out-of-fold |
| :-- | --: | --: |
| Species mAP50 ≥ 0.80 | **0.943**: met | 0.937 |
| Count accuracy ≥ 0.80 | **0.849**: met (no-detection baseline 0.456) | 0.834 |
| Each sex class mAP50 ≥ 0.70 | **met**: RBB_F 0.894, RBB_M 0.798, WSB_F 0.874, WSB_M 0.876 (four-class 0.860) | all ≥ 0.826 |

- **Counts.** MAE RBB 0.47, WSB 1.01; signed bias +0.27 and +0.40 (a slight overcount on average); exact counts on 84% and 74% of images; presence recall 0.985 and 0.991.
- **Crowded trays.** WSB MAE by density: 1–9 insects 1.62, 10–29 1.68, 30+ 4.87 (23 images). RBB 30+: 3.65 (17 images). Crowded trays stay the weakest case, but less so than on validation (8.67 on 18 images); with this few images the difference may be the photos, not the model.
- **Confusion.** Most errors are within a species: RBB male read as female 86 times, WSB male as female 60 times. Cross-species errors are rare (8 in total). Missed insects: 180 of 3,320; spurious detections: 349.
- **Scores.** The median image's top score is 0.85 (p90 0.91, max 0.94): the scores carry over from validation.
- **Protocol note.** The test split has now had both looks the prospectively documented rules allow: once by r18-1 (13 Oct) and once by r50-v5 (this look). The two challengers were also scored on it afterwards, by owner exception, post-hoc and for comparison only (next paragraph). No further test looks remain under the prospectively documented rules; a later model needs a new held-out set, such as field photos. One more read happened outside the rules: see "Notebook audit (2026-11-07)".

**Post-hoc test evaluation of the two challengers (owner exception, 2026-10-18).** After r50-v5's look, the owner asked for RF-DETR-M and D-FINE-L to be evaluated on the same test split, each at its own validation-chosen threshold, with the same code (local CPU). This goes beyond rule C. It is reported for comparison only and was **not** used to choose a model: the demo model was fixed by rules A and B on validation before any test look. Files: `runs/run-rfdetr-m/test_metrics.json`, `runs/run-dfine-l/test_metrics.json` (each marked as a post-hoc exception).

| Test split, 252 images | r50-v5 (0.48) | RF-DETR-M (0.48, 576 px) | D-FINE-L (0.50) |
| :-- | --: | --: | --: |
| Species mAP50 | 0.943 | 0.944 | 0.946 |
| Four-class mAP50 | 0.860 | 0.853 | 0.845 |
| RBB_F / RBB_M / WSB_F / WSB_M | 0.894 / 0.798 / 0.874 / 0.876 | 0.891 / 0.783 / 0.852 / 0.887 | 0.868 / 0.748 / 0.883 / 0.882 |
| **Count accuracy** | **0.849** | 0.806 | 0.833 |
| MAE RBB / WSB | 0.47 / 1.01 | 0.58 / 1.08 | 0.55 / 1.07 |
| Signed bias RBB / WSB | +0.27 / +0.40 | +0.44 / −0.04 | +0.48 / +0.45 |
| WSB 30+ MAE (23 images) / RBB 30+ MAE (17) | 4.87 / 3.65 | 4.57 / 5.00 | 5.26 / 3.47 |
| Exact count, RBB / WSB | 84% / 74% | 84% / 68% | 84% / 71% |

All three meet the three model gates on test. The test results agree with the validation decision: mAP is level (0.943–0.946), and r50-v5 counts best. RF-DETR-M, the best counter on validation (0.846), is the weakest on test (0.806), a reminder that differences of a few points between these models may be sensitive to the training run and the split, a variance that has not been measured.

**Status after wave 2.** r50-v5 meets all three model quality gates on the held-out test split. The weights are published on Kaggle as a teaching demo (owner, 2026-10-18), so that gate is met. The release gates that remain (field validation on phone photos, a wording review of the English text and its Filipino draft, a data-protection review and a phone latency target) are still open, so the model stays a demo model. Every model carries a "Not validated" tag in the app (owner decision): none has been validated in the field or by experts.

### Parity check pairs detections (2026-10-18)

**What happened.** The first CI run on the public repository (Linux, transformers 5.20.1) failed two ONNX export tests that pass on Windows. Both compared ONNX Runtime and PyTorch outputs query by query, in order. The tests' tiny untrained RT-DETR gives every anchor the same encoder score under transformers 5.20.1 (its default initialisation, 0.01, lets each conv and eval-mode BatchNorm shrink the signal), so which 300 queries are selected, and in what order, came down to tie-breaking, which differs between the two runtimes on Linux. The export was not at fault. The local test runs had used a virtual environment still on transformers 4.57.6, so they did not exercise the pinned version.

**What changed (owner decision).** `tools/export_onnx.parity()` now pairs detections by class and highest box IoU instead of by list position; the tolerances (same kept detections, IoU ≥ 0.99, score difference ≤ 1e-3) are unchanged. The export regression test matches output rows one to one in the same way, and its tiny model uses `initializer_range=0.2`, so its outputs depend on the input (only 138–145 of 300 selected queries are shared between a blank image and a random one; the 300th/301st score gap on the test inputs is 1.2e-4 or more). A check confirmed the matcher accepts the same outputs in shuffled order and rejects outputs from a different input. Full suite on transformers 5.20.1: 128 passed.

**Effect on recorded results.** The parity figures above were computed with the order-based check and are not re-run. Pairing can only remove order-swap failures; the single r50-v5 query near the 0.04 cut that held a different proposal is a real difference and would still be reported.

### D-FINE-L parity at 0.50 and owner waiver (2026-10-18)

**Re-run.** Parity for D-FINE-L had been run only at 0.48, while the model counts at 0.50. It was re-run on the same 10 validation photos at 0.50 (and again at 0.48), with the ONNX file `rice-pest-dfine-l.onnx` (SHA-256 `c823f5d8…`) against the PyTorch checkpoint, using `parity()` after it was corrected to judge each photo on its own pairs (it had been comparing every photo after the first miss against the running maximum, so the earlier report listed images 5–9 where only 5 and 6 miss).

| Threshold | Detections compared | Kept detections and classes | Min box IoU | Max score difference | Photos over 1e-3 |
| :-- | --: | :-- | --: | --: | :-- |
| 0.50 | 149 | identical on all 10 | 0.99999 | 2.95e-3 | 2 of 10 (images 5 and 6) |
| 0.48 | 153 | identical on all 10 | 0.99999 | 2.95e-3 | 2 of 10 (images 5 and 6) |

Data: `runs/run-dfine-l/parity_val10_t050_rerun.json`, `runs/run-dfine-l/parity_val10_t048_rerun.json`.

**Owner decision (2026-10-18): waiver.** Because the kept detections, classes and boxes match at the counting threshold, and only scores differ (by at most 2.95e-3, which does not change any count), the owner waived the 1e-3 score tolerance for D-FINE-L as a teaching-demo comparison model. It stays on Kaggle and in the app's download list, with its "Not validated" tag. The tolerance itself is unchanged for any future model.

## Kaggle editions (2026-10-20 to 2026-10-22): reproduction runs, validation only

Each model was retrained once from its Kaggle edition (`notebooks/kaggle/`), the full 40-epoch recipe on a Kaggle Tesla T4, in an environment built from the hash-locked package list `notebooks/kaggle/requirements-kaggle.lock.txt` (SHA-256 `c1321d4b…`: Python 3.12.12, torch 2.14.1 with CUDA 13, transformers 5.20.1). `tools/verify_kaggle_run.py` then checked each run independently: the notebook source and the lock match the build declaration, the GPU was a T4, the numbers recomputed with `metrics.py` from `val_detections.json` equal the printed ones and each is within the tolerance fixed in the spec before the first run. The test split was not used (the test cell is off by default). The run log, with the evidence for each row, is `docs/kaggle-runs/LEDGER.md`.

| Measure (validation) | Tolerance | r50-v5: Kaggle / recorded | RF-DETR-M: Kaggle / recorded | D-FINE-L: Kaggle / recorded |
| :-- | :-- | :-- | :-- | :-- |
| Species mAP50, best checkpoint | ±0.02 | 0.935 / 0.937 | 0.933 / 0.933 | 0.933 / 0.940 |
| Four-class mAP50 | ±0.03 | 0.859 / 0.861 | 0.841 / 0.837 | 0.851 / 0.848 |
| Count accuracy | ±0.04 | 0.810 / 0.834 | 0.834 / 0.846 | 0.814 / 0.822 |
| White stemborer error, trays with 30+ | ±2.0 | 8.61 / 8.67 | 8.67 / 9.56 | 8.28 / 8.56 |
| ONNX size (bytes) | ±1% | 171,744,970 / same | 121,956,743 / same | 125,213,572 / same |
| Best epoch (counting from 0) | recorded only | 3 / 1 | 8 / 3 | 6 / 3 |
| Kaggle version, code commit | | 2, `debb28d` | 1, `debb28d` | 1, `7a2d240` |
| Training time | | 6.8 h | 5.7 h | 6.9 h |
| Verdict | | VERIFIED | VERIFIED | VERIFIED |

**Reading it.** All three runs reproduce the recorded figures within tolerance. Count accuracy is lower on Kaggle for all three (by 0.008 to 0.024), and the best checkpoint came from a later epoch each time: GPU training is not bit-for-bit repeatable, so a rerun picks a different checkpoint. The published models are unchanged; these runs show the recipe reproduces them, not that they were replaced.

**Deviations, owner-accepted (spec 010).** The editions run the full 40-epoch recipe, so they are reference notebooks rather than release-grade tutorials. The Linux lock-coverage check (T036) was skipped by owner decision; the three Kaggle runs built the environment from the lock and stand in for it. The local ONNX re-check against the validation images was skipped for all three (no images in the verification environment); each run's own fresh-process reload check passed in the notebook (10 photos; largest score difference 2.2e-6, 2.9e-5 and 1.8e-5. D-FINE-L ran under its 18 Oct score waiver, but stayed inside the 1e-3 tolerance on Kaggle).

## Pillow 13.0.0 (2026-10-23): model inputs unchanged

Pillow moved from 12.3.0 to 13.0.0 (spec 011). Pillow 13 runs its two bilinear passes in a different order (vertical first) when the height shrinks by more than twice as many pixels as the width; the order changes the 8-bit rounding by at most 1 level. Checked on the full dataset archive (Zenodo, size, MD5 and SHA-256 verified), in clean environments with each Pillow version:

| Check | Pillow 12.3.0 | Pillow 13.0.0 |
| :-- | :-- | :-- |
| `data/` rebuilt with `rice_pest_detector.manifest` (5 files) | byte-identical to the committed files | byte-identical |
| `infer.preprocess` on all 5,453 images (train, validation and test), at 640 and 576 | reference | 10,906 of 10,906 tensors byte-identical |

Training (`train.py`) and evaluation use the same `preprocess`, so no model input changes: the published models, their evaluation and the three Kaggle reproduction runs are unaffected. The dataset's photos are all shapes that keep the horizontal-first order. The difference shows only in the app's synthetic resize fixtures for tall shapes (1080 x 1920 and 1000 x 4000): those fixtures were regenerated and the app's Dart resampler now follows Pillow 13's order (the contract test fails with the old order).

## D-FINE-L ONNX version 4 (2026-10-25): loads on the app's runtime

**Problem.** Downloading D-FINE-L in the app failed with "The downloaded model failed its checks". Size and
checksum passed; the ONNX session never opened. The app runs models on the ONNX Runtime that `flutter_onnxruntime`
1.9.0 bundles, 1.28.0, which has no float64 kernel for `Cos` (and `Sin`). The exported graph computes the encoder
position embedding (`aifi.0/position_embedding`: 2 Einsum, 2 Sin, 2 Cos) in float64. This repository's tests use
ONNX Runtime 1.31, which has those kernels, so every check here passed. r50-v5 and RF-DETR-M have no float64 tensors
and load on 1.28.

**Fix.** At the fixed 640 × 640 input the float64 part depends on the input only through its shape, so it is a
constant. `python -m tools.app_runtime fold` computes it once and stores the result as initializers (5 tensors);
nothing else in the graph changes. The result, `3cf578df…` (125,611,873 bytes), is Kaggle version 4 of the
`d-fine-l` ONNX variation, and the app catalogue points at it. Version 3 stays on Kaggle.

**Checks.**

| Check | Result |
| :-- | :-- |
| Version 4 opens and runs on ONNX Runtime 1.28.0 for Windows x64 (the app's version, not its Android build) | yes; outputs `[1,300,4]`, finite |
| Version 3 vs version 4 on the 253 validation photos, ONNX Runtime 1.31.0 | largest output difference 0.0 (logits), 0.0 (boxes) |
| Count accuracy at 0.50, version 3 / version 4 | 0.822 / 0.822 |
| Version 4 on ONNX Runtime 1.28.0 vs 1.31.0, validation photos | identical species counts on 253 of 253 photos at 0.50 and at 0.48; top-20 scores within 0.0048 |
| r50-v5 on 1.28.0 vs 1.31.0, the same photos (reference) | identical species counts on 253 of 253 at 0.48; top-20 scores within 0.0013 |

None of these checks ran on a phone: every ONNX Runtime 1.28.0 row used the Windows x64 build (wording corrected
2026-12-22). The validation photos came from the pinned Zenodo archive (bytes, MD5 and SHA-256 checked). The test split was not
read. The numbers are in [`kaggle-runs/dfine-l/onnx-v4-app-runtime.json`](kaggle-runs/dfine-l/onnx-v4-app-runtime.json).

**Open observation (not investigated, owner 2026-10-25).** In the reference row, r50-v5 counted 212 of 253 validation photos within tolerance at 0.48 (0.838) on both runtimes, against 211 of 253 (0.834) recorded for r50-v5 in its manifest and card. The one-photo difference was not traced; the recorded 0.834 is unchanged.

**Resolved (2026-11-01): the two figures measure different things.** 212 of 253 (0.838) is one fixed threshold, 0.48, applied to every validation photo. 211 of 253 (0.834) is out-of-fold: the threshold is re-chosen inside each of the 5 family folds (0.48 in four, 0.50 in one) and applied to the held-out fold. Recounting the saved validation detections (`runs/run-r50v5/val_dets_onnx.json`, the cache `calibration_val.json` was computed from) gives 212 at the fixed 0.48, and that report's out-of-fold count is 211. So this is not a runtime difference, and the recorded out-of-fold 0.834 is unchanged. The runtime reference row is a fixed-threshold count and should be compared with fixed-threshold figures only.

**Guard.** `tools/app_runtime.py check` lists anything the app's runtime would refuse (today: float64 tensors), and
`tests/test_app_runtime.py` ties that runtime version to the `flutter_onnxruntime` version in `app/pubspec.lock`, so
a plugin upgrade has to restate it. `tools/export_onnx.py` itself is unchanged, because the verified Kaggle notebooks
carry a byte copy of it; the fold is a separate step between export and publication.

## Notebook audit (2026-11-07)

An adversarial review of the training notebooks and their generator, with no GPU or hosted runs. It found no wrong published number: the test figures reproduce from the saved run files. Corrections and open items:

- **A test-split read outside the rules.** On 2026-10-16, r18-1 was run on all 252 test photos at threshold 0.04 to pick sample photos for the workshop. It was not a prospectively documented look and was not recorded here at the time. It chose no model, threshold or calibration: r18-1 was already fixed and was later replaced on validation-only rules. On 2026-10-17 the sample photos moved to validation. The split has therefore been evaluated five times, not four.
- **Which build ran.** r50-v5 and D-FINE-L started at about 03:20 UTC on 2026-10-17 on the notebooks of commit `665e7a4`; the committed notebooks are a rebuild from `820c298` (04:09 UTC) that adds an input-size option and changes nothing at 640 px. "Run unchanged" above should be read with that in mind. RF-DETR-M first appears in `820c298`.
- **Kaggle run summary.** `run_summary.json` said PASS whatever the reload report said, if the summary cell was re-run after a failed reload. It now follows the report, and `tools/verify_kaggle_run.py` caught this case before and still does. A Kaggle resume now refuses a `last.pt` without an experiment fingerprint. The editions' source hashes change again. The public Kaggle notebooks keep their verified code; each got one new no-run version on 2026-11-07 that corrects the paragraph on where the labels come from (ledger), and the verified runs stay in their version history.
- **Known limitations, not changed.** `train.py` stays as the notebooks embed it, so: a disconnect between saving `best.pt` and `last.pt` re-runs that epoch on resume, keeping the higher score; a Colab resume accepts a `last.pt` without a fingerprint, with a printed warning; the Colab notebooks pin `transformers` and take torch and Python from the runtime. Three test/train near-duplicate pairs flagged in the data audit have not been inspected by eye. (Inspected 2026-11-14: different insects; see the cross-split check above.)

## Calibration audit (2026-11-07)

An adversarial review of `tools/calibrate_scores.py` and `tools/choose_demo_threshold.py`, recomputing 24 published figures across 5 runs from the saved detections with separate code. Every figure reproduced; no threshold, count or gate changes. The corrections are to what the figures were said to mean:

- **Raw calibration error.** The errors of 0.046 (r50-v5), 0.035 (RF-DETR-M) and 0.048 (D-FINE-L) cover every detection down to the 0.01 score floor, and 81 to 84% of those score below 0.1, where a low score is nearly always right. Over the detections the app counts, the errors are 0.120, 0.096 and 0.087. "Close to calibrated" was wrong in that region: above 0.6, scores understate how often a detection is real. Earlier sections keep their figures.
- **The review level is pooled.** One Platt fit covers both species. Within 0.04 of each model's `review_below`, detections were real this share of the time: rice black bug 91%, 95%, 95%; white stemborer 67%, 62%, 65% (r50-v5, RF-DETR-M, D-FINE-L). "About 74%" is the pooled figure, and it overstates white stemborer, the species on dense trays.
- **"Count-optimal" in this record** means the lowest summed count MAE, not the highest count accuracy. On a wider grid the rule's preference for the higher threshold on ties would choose 0.54 over 0.48 for r50-v5, at count accuracy 0.810 rather than 0.838; the published grid stops at 0.50, so no published choice is affected.
- **Tools.** The dense-tray bootstrap was a one-off with no code; `tools/dense_tray_bootstrap.py` now reproduces all four saved intervals exactly. `choose_demo_threshold.py` had its own inference loop without the photo guard, and now uses the one in `calibrate_scores.py`. A calibration fit with no real or no false detections now stops instead of writing NaN.
- **D-FINE-L.** Its validation figures were measured on Kaggle version 3. On version 4, which the app uses, the count accuracy was checked again (0.822 on both), but the calibration was not run again.

## Detection metrics beyond AP50 (2026-11-14): validation only

`tools/validation_detection_report.py` adds the stricter COCO measures and the operating-point figures that AP50 and count accuracy leave out. Inputs are fresh validation caches from `tools/calibrate_scores.py --cache` (all 253 validation photos, score floor 0.01) for the ONNX files the app uses: r50-v5 `dc3927ae…`, RF-DETR-M `07161f11…`, D-FINE-L version 4 `3cf578df…`. The test split was not read.

**Checks against published figures.** Species AP50 from these caches is 0.937, 0.934 and 0.940, against the recorded PyTorch validation mAP50 of 0.937, 0.933 and 0.940. Raw calibration error is 0.046, 0.035 and 0.048, and the counting threshold 0.48, 0.48 and 0.50, as published. For D-FINE-L this is the first calibration run on version 4 (see Calibration audit); it agrees with version 3.

| Validation, 253 photos | r50-v5 | RF-DETR-M | D-FINE-L |
| :-- | :-- | :-- | :-- |
| Species AP50:95 / AP50 / AP75 | 0.658 / 0.937 / 0.768 | 0.638 / 0.934 / 0.736 | 0.669 / 0.940 / 0.766 |
| Rice black bug AP50:95 / AP75 | 0.755 / 0.912 | 0.737 / 0.891 | 0.771 / 0.916 |
| White stemborer AP50:95 / AP75 | 0.561 / 0.624 | 0.538 / 0.581 | 0.567 / 0.616 |
| Four-class AP50:95 / AP50 | 0.609 / 0.861 | 0.576 / 0.836 | 0.607 / 0.848 |
| At the counting threshold: precision / recall | 0.899 / 0.919 | 0.911 / 0.900 | 0.897 / 0.919 |
| False positives per photo, RBB / WSB | 0.23 / 0.96 | 0.26 / 0.75 | 0.28 / 0.93 |
| White stemborer recall on photos with 1–9 / 10–29 / 30+ of them | 0.906 / 0.920 / 0.834 | 0.863 / 0.896 / 0.800 | 0.893 / 0.917 / 0.834 |
| Rice black bug recall, same bins | 0.976 / 0.968 / 0.991 | 0.959 / 0.978 / 0.987 | 0.969 / 0.978 / 0.993 |

Truth boxes: 1,206 rice black bug and 1,707 white stemborer. Precision and recall use the same labels as calibration: a detection is real when it claims an unclaimed same-species truth box at IoU ≥ 0.5.

**What this shows.**

- **Localisation is the weak part for white stemborer.** Its AP drops from about 0.90 at IoU 0.50 to about 0.60 at 0.75, while rice black bug keeps about 0.90. White-stemborer boxes are found but drawn loosely, which fits the elongated, often overlapping moths.
- **Counting errors on crowded trays are mostly missed white stemborers.** On photos with 30 or more of them, 17 to 20% are not found at the counting threshold; rice black bug recall stays near 0.99 at every density.
- **Spurious detections are mostly white stemborer too:** about one false white stemborer per photo, against a quarter of one for rice black bug.
- **The three models remain within a few hundredths of each other.** One training run each is not enough to rank them; that needs repeated seeds.

Reproduce: `python -m tools.calibrate_scores --onnx <model.onnx> --dataset-root <dataset> --out <calibration.json> --cache <val-dets.json>`, then `python -m tools.validation_detection_report --cache <val-dets.json> --threshold <0.48 or 0.50> --out <report.json>`.

## Repeated-seed runs (from 2026-11-14): validation only

Each published Kaggle edition is run again with training seeds 20261114 and 20261115, fixed before any run (the published runs used 20261013). The seed notebooks (`notebooks/kaggle/seed-runs/`) carry the editions' code unchanged plus a wrapper that sets the seed and turns on PyTorch's deterministic CUDA settings in warn-only mode. They are private on Kaggle and have no test-look cell. Each run is checked for integrity (executed source and lock match the declaration, no errors, artifact hashes, recomputed metrics) but not against the reference figures, since a different seed is expected to land elsewhere. Verification records: `docs/kaggle-runs/seed-runs/`.

**Not bit-reproducible.** Two operations these models use have no deterministic CUDA version and only warned: the backward pass of `grid_sampler_2d` (deformable attention) and memory-efficient attention. The runs are seeded, not exactly repeatable. **Run time** (corrected 2026-11-15; an earlier note here and in a commit message said 5.7%, comparing one run's training time with another's whole-run time): whole runs took 7–17% longer than the published Kaggle runs (r50-v5: 27,358 s and 26,308 s against 24,520 s; RF-DETR-M: 23,497 s and 23,594 s against 20,644 s; D-FINE-L: 27,339 s and 29,092 s against 24,845 s). The published runs recorded only whole-run times, and the data download alone varied from 104 s to 1,173 s, so the cost of the deterministic settings is not separated out.

| r50-v5, validation | Colab, seed 20261013 | Kaggle, seed 20261013 | Kaggle, seed 20261114 | Kaggle, seed 20261115 |
| :-- | :-- | :-- | :-- | :-- |
| Best epoch | 1 | 3 | 4 | 6 |
| Species mAP50 | 0.937 | 0.935 | 0.936 | 0.935 |
| Four-class mAP50 | 0.861 | 0.859 | 0.851 | 0.846 |
| Count accuracy at 0.48 | 0.834 (out-of-fold) | 0.810 | 0.846 | 0.814 |
| White stemborer MAE, 30+ trays (18 photos) | 8.67 | 8.61 | 8.44 | 8.39 |

The Kaggle count accuracies use the fixed 0.48 threshold on all 253 photos; the Colab figure re-chose the threshold inside each of five folds, so it is not directly comparable. Seed 20261115 trained in 25,806 s.

**r50-v5 across its three Kaggle seeds** (20261013 without the deterministic settings, 20261114 and 20261115 with them):

| Validation | Mean | Standard deviation | Range |
| :-- | :-- | :-- | :-- |
| Species mAP50 | 0.935 | 0.0006 | 0.001 |
| Four-class mAP50 | 0.852 | 0.007 | 0.014 |
| Count accuracy at 0.48 | 0.823 | 0.020 | 0.036 (0.810–0.846) |
| White stemborer MAE, 30+ trays | 8.48 | 0.12 | 0.22 |

- **mAP50 hardly moves with the seed; count accuracy does.** Three seeds of one recipe spread count accuracy over 3.6 points, more than the 2.4-point spread between the three architectures' validation figures (0.822–0.846). On this evidence the differences in count accuracy between r50-v5, RF-DETR-M and D-FINE-L cannot be attributed to the architecture.
- **The best epoch moves too** (1, 3, 4, 6 across the four runs), so the checkpoint picked by validation mAP50 is itself a source of variation in counts.
- Three seeds give a rough spread, not a confidence interval.
- Corrected 2026-12-22: the mean count accuracy is 0.823 (625 of 759 photo counts), not 0.824, here and in the comparisons below. No conclusion changes.

| RF-DETR-M, validation | Colab, seed 20261013 | Kaggle, seed 20261013 | Kaggle, seed 20261114 | Kaggle, seed 20261115 |
| :-- | :-- | :-- | :-- | :-- |
| Best epoch | 3 | 8 | 6 | 4 |
| Species mAP50 | 0.933 | 0.933 | 0.935 | 0.935 |
| Four-class mAP50 | 0.837 | 0.841 | 0.833 | 0.839 |
| Count accuracy at 0.48 | 0.846 (out-of-fold) | 0.834 | 0.830 | 0.822 |
| White stemborer MAE, 30+ trays (18 photos) | 9.56 | 8.67 | 9.56 | 9.44 |

**Two models, three Kaggle seeds each** (validation):

| | r50-v5 mean (SD, range) | RF-DETR-M mean (SD, range) |
| :-- | :-- | :-- |
| Species mAP50 | 0.935 (0.0006, 0.001) | 0.935 (0.0011, 0.002) |
| Four-class mAP50 | 0.852 (0.007, 0.014) | 0.838 (0.004, 0.008) |
| Count accuracy at 0.48 | 0.823 (0.020, 0.036) | 0.829 (0.006, 0.012) |
| White stemborer MAE, 30+ trays | 8.48 (0.12, 0.22) | 9.22 (0.48, 0.89) |

- **Count accuracy does not separate the two models.** Their means differ by half a point (0.829 against 0.823), well inside r50-v5's own seed range of 3.6 points.
- **Species mAP50 is the same to three places.** Four-class mAP50 is the one measure where r50-v5 is ahead (0.852 against 0.838) with ranges that do not overlap, and white stemborer error on crowded trays is lower for r50-v5 (8.48 against 9.22), with three seeds each.
- **RF-DETR-M varies less from seed to seed** on count accuracy (range 1.2 points against 3.6).

| D-FINE-L, validation | Colab, seed 20261013 | Kaggle, seed 20261013 | Kaggle, seed 20261114 | Kaggle, seed 20261115 |
| :-- | :-- | :-- | :-- | :-- |
| Best epoch | 3 | 6 | 7 | 3 |
| Species mAP50 | 0.940 | 0.933 | 0.936 | 0.932 |
| Four-class mAP50 | 0.848 | 0.851 | 0.847 | 0.855 |
| Count accuracy at 0.50 | 0.822 (out-of-fold) | 0.814 | 0.814 | 0.814 |
| White stemborer MAE, 30+ trays (18 photos) | 8.56 | 8.28 | 7.00 | 8.22 |

D-FINE-L counts at its own threshold, 0.50. Its three Kaggle runs each counted 206 of the 253 photos within tolerance. This is a coincidence of totals, not a repeated result: the two new seeds have different detection files and disagree on 22 photos (each passes 11 the other fails).

**Three models, three Kaggle seeds each** (validation; mean, then sample standard deviation and range):

| | r50-v5 | RF-DETR-M | D-FINE-L |
| :-- | :-- | :-- | :-- |
| Species mAP50 | 0.935 (0.0006, 0.001) | 0.935 (0.0011, 0.002) | 0.934 (0.0021, 0.004) |
| Four-class mAP50 | 0.852 (0.007, 0.014) | 0.838 (0.004, 0.008) | 0.851 (0.004, 0.008) |
| Count accuracy (0.48, 0.48, 0.50) | 0.823 (0.020, 0.036) | 0.829 (0.006, 0.012) | 0.814 (0.000, 0.000) |
| White stemborer MAE, 30+ trays | 8.48 (0.12, 0.22) | 9.22 (0.48, 0.89) | 7.83 (0.72, 1.28) |

- **Count accuracy does not separate the three models.** The means span 1.5 points (0.814 to 0.829), less than r50-v5's own seed range of 3.6 points. RF-DETR-M's three runs are all above D-FINE-L's, by 0.8 to 2.0 points, but r50-v5's seeds alone cover that gap. D-FINE-L's threshold sits at the top of the prospectively documented grid, so its count accuracy may be understated (see D-FINE-L, 2026-10-18).
- **Species mAP50 is level** (0.934 to 0.935).
- **Four-class mAP50:** r50-v5 and D-FINE-L are level (0.852 and 0.851); both are above RF-DETR-M (0.838). D-FINE-L's range (0.847–0.855) does not overlap RF-DETR-M's (0.833–0.841).
- **White stemborer error on crowded trays orders the models** D-FINE-L (7.00–8.28), r50-v5 (8.39–8.61), RF-DETR-M (8.67–9.56), with ranges that do not overlap. It rests on 18 photos and three seeds; D-FINE-L also varies most from seed to seed (1.28). The earlier paired comparison of single runs (D-FINE-L against r50-v5, 95% interval [−0.89, +0.72]) found a tie.
- **No model leads on every measure.** These are validation reruns; they do not reopen the wave-2 choice of r50-v5 as the demo model, which was made under rules A and B before the test look. Three seeds give a rough spread, not a confidence interval.


## Split v2 (2026-12-02): capture sessions kept in one split

**Why.** Split v1 grouped families by dHash only, and the review of 2026-12-02 found it leaking across capture sessions. The dataset's metadata is blank, but its filenames carry capture order: camera sequence numbers (`img_0725`), 19-digit sequential IDs, and timestamps (`img_20260110_145527`, `20251107_142740`). In v1, burst frames `img_20260110_145527_burst001_cover` (test) and `_burst002` (train) were split apart, and 701 pairs of photos taken one after another straddled splits: 568 by camera number (`img_N` / `img_N+1`), 93 by consecutive 19-digit ID and 40 by timestamp at most 60 s apart, that burst among them. (Corrected 2026-12-22: this record first gave 568, for camera numbers and IDs together.) Consecutive shots show the same tray, so every v1 validation and test figure is a within-session result and probably optimistic.

**Rule** (`src/rice_pest_detector/sessions.py`). A session is a run of families whose capture positions are within a gap of each other: `MAX_SEQUENCE_GAP = 1` for `img_N` and 19-digit IDs, `MAX_SECONDS_GAP = 60` for timestamps; burst frames take their timestamp. Families whose names carry no order stand alone. Sessions are merged with the dHash groups (d=1, unchanged), and the merged groups are split 70 / 15 / 15 per stratum **by families**, not by groups (`split_groups_by_size`), because the groups now range from 1 to hundreds of families. Same seed, 20261013. The manifest gains `split_version: 2` and a `session` field per image.

Gap measurements on the 1,684 families (sessions, largest session in families):

| Series | Families | Gap 1 | Gap 2 | Gap 3 | Gap 5 |
| :-- | --: | --: | --: | --: | --: |
| `img_N` | 1,331 | 140, 54 | 49, 208 | 32, 607 | 24, 714 |
| 19-digit ID | 244 | 25, 30 | 18, 53 | | 15, 60 |

| Series | Families | 10 s | 60 s | 300 s | 900 s |
| :-- | --: | --: | --: | --: | --: |
| timestamps | 105 | 28, 9 | 18, 9 | 8, 30 | 4, 52 |

(Corrected 2026-12-22: the timestamps row first gave 106 families, 31 and 53. It counted `img_20260110_145555_1`, whose name `sessions.py` does not read as a timestamp; that family stands alone.)

Gap 1 and 60 s are the tightest rules that join consecutive shots; wider gaps start chaining sessions into groups that hold a third of the data.

**Consequence: one 608-family group.** The dHash groups of v1 already linked photos far apart in capture order (one d=1 group spans 13 sessions, for example `img_1782` with `img_1942`). Merged with the sessions, these links chain 49 sessions into one group of 608 families (36% of the data), which the split puts in train. Keeping it whole is the conservative reading of the dHash links; the cost is that those trays are never evaluated. Validation and test still reach 15% of families each, with both species.

**Result** (`python -m rice_pest_detector.manifest --dataset-root <riceprotek-insects-v28/datasets> --out data`, Pillow 13.0.0, numpy 2.5.4; the same command on the v1 code rebuilds v1's `split_manifest.json` byte for byte, SHA-256 `87e8536e…`):

```json
{"images": {"train": 4932, "val": 253, "test": 252}, "families": 1684, "sessions": 187, "groups": 138, "excluded_families": 1}
```

- Families per split: train 1,179 / val 253 / test 252. Groups 49 / 45 / 44; sessions 97 / 45 / 45.
- Leakage: 0 families, 0 sessions, 0 groups, 0 bursts and 0 consecutive-shot pairs in more than one split (`tests/test_committed_split.py`; the consecutive-shot check reads the filenames directly, independently of `sessions.py`).
- Eval selection rule: val 40 published-original + 213 first-colour; test 50 + 202. Single-insect images: val 70 of 253, test 90 of 252.
- Cross-split nearest neighbour (`tools/nn_leakage_check.py`, d=1 representatives): within d<=2 of a train family, val 51 → 27 and test 42 → 34; within d<=4, val 106 → 61 and test 103 → 80. Minimum distance stays 2.
- Class balance: strata are by species, and a session often holds mostly one sex, so the sex classes move more than in v1. Boxes (train / val / test): RBB female 8,675 / 1,232 / 2,007; RBB male 12,784 / 399 / 232; WSB female 19,773 / 1,723 / 959; WSB male 14,810 / 438 / 986 (v1 test: 840 / 580 / 1,145 / 755). Per-class mAP50 on RBB male will be noisier on v2's validation and test; if that matters for a gate, stratify by the dominant sex class as well.
- `split_manifest.json` SHA-256 `c890737e260ad22f2ad96d6050273a7708e2c55b315a567d0650f391b1947cb3` (9,040,175 bytes). Exclusions unchanged.

**What this changes.** Every model recorded above (r18-1, r50-1, r50-v5, RF-DETR-M, D-FINE-L and the Kaggle editions) was trained and judged on split v1. Their v1 figures stay as recorded, read as within-session results. None of them can be scored on the v2 validation or test split, because each trained on images v2 holds out; a v2 result needs a retrained model. The v2 test split is unseen by any model; how many looks it allows is for the next pre-registration to fix.

**Notebooks stay on split v1 (owner, 2026-12-02).** The committed Colab notebooks and Kaggle editions record v1 runs, so `tools/build_notebook.py` now builds them from a frozen copy of the package and v1 data in `notebooks/split-v1/` (commit `7b96426`), not from the live `src/` and `data/`. All 8 notebooks are byte-identical to before. The three Kaggle `declaration.json` files changed only in the paths they list for the carried files (same SHA-256 each) and in the generator's hash, so their `cell_sources_sha256`, and the ledger's verified status, are unchanged. `tools/verify_kaggle_run.py` and `tools/check_lock_coverage.py` read the frozen files too. A model trained on split v2 needs a new notebook variant built from the live files (built 2026-12-29: "Split v2 runs").

## Pinned dependencies and the app's ONNX Runtime (2026-12-02)

**Problem.** `pyproject.toml` asked for `onnxruntime>=1.18`, so the repository's checks ran on whatever was newest
(1.31.0 when recorded, 1.32.0 on a fresh install by 2026-12-02), while the app runs 1.28.0. Newer plugin versions do
not close the gap: `flutter_onnxruntime` 1.10.0 still bundles ONNX Runtime 1.28.0 on Android and iOS. The D-FINE-L
float64 failure (2026-10-25) was this gap: every check here passed on a runtime the phone does not have. `onnx`,
`pycocotools`, `scipy` and `ruff` were also floating, and each changes exported models, reported mAP or lint results.

**Change.**

- `onnxruntime==1.28.0`, the app's runtime. `tests/test_app_runtime.py` now also requires the pin to equal
  `tools/app_runtime.APP_ORT`, so a plugin upgrade has to move both.
- `onnx==1.23.2`, `pycocotools==2.0.11`, `scipy==1.18.1` and `ruff==0.17.1`: the tested versions. torch stays
  unpinned (CPU or CUDA build), and the Kaggle notebooks keep their own lock files.
- `tools/app_runtime.py fold` computes the float64 constants with ONNX's reference evaluator (numpy) on the
  subgraph behind them, instead of ONNX Runtime. 1.28 cannot run that float64 subgraph, which is the reason for the
  fold. A new test shows the pinned runtime refuses the unfolded model.

**What does not change.** No published model, number or notebook. The published D-FINE-L version 4 was folded on
1.31.0 and was checked on 1.28.0 then (section above). The fold change has been tested on the synthetic graphs in
`tests/test_app_runtime.py` only, not re-run on D-FINE-L, whose weights are not in this repository.

**Test-look ledger (2026-12-18).** `data/test_looks.json` now records each look at a test split, keyed by that split's manifest digest (split v1, `d505f2d6…`): date, model, purpose, source line and the full `evaluation_id` where it is known. It is seeded with the five v1 looks listed above, with notes where the record disagrees about their count. A sixth row (2026-12-18) records the label audit's pass of the three published models over the test images, which computed no metric; the owner chose on 2026-12-19 to list every pass over the test split. `train.check_test_look` returns a recorded look, refuses an unknown one and appends a row (atomically) only when called with `new_look=True`. No notebook or driver calls it yet. `tools/test_look.py` checks a look against it from the command line (exit 2 refuses an unknown look), and the r50-v5, RF-DETR-M and D-FINE-L rows now carry the full `evaluation_id` copied from `runs/run-*/test_metrics.json`; r18-1's two looks stay null because neither has a recorded identity.

## Crowded-tray comparisons rechecked (2026-12-29): validation only

**Why.** Rules A and B, and the rule that chose r50-1, read a percentile bootstrap interval over 18 photos. With so few pairs that interval is too narrow, so it can pass a gain that is not there. The same per-photo differences were read again with a two-sided 95% paired t interval, once by photo and once with photos grouped by capture session (10 sessions, holding 1 to 5 photos). No model was run and no test photo was read.

This check was made after the results were known. It is not one of the rules fixed in advance, and it does not change what those rules decided.

Mean difference in white stemborer absolute error, new model minus reference; below 0 favours the new model:

| Comparison | Mean | Bootstrap by photo (the rule) | t interval by photo | t interval by session |
| :-- | --: | :-- | :-- | :-- |
| r50-1 vs r18-1 | −3.89 | [−7.56, −0.44] | [−7.83, +0.05] | [−7.09, −0.69] |
| r50-v5 vs r50-1 (rule A) | −3.22 | [−7.17, −0.17] | [−7.11, +0.67] | [−8.02, +1.57] |
| RF-DETR-M vs r50-v5 (rule B) | +0.89 | [−0.72, +3.11] | [−1.27, +3.05] | [−1.45, +3.23] |
| D-FINE-L vs r50-v5 (rule B) | −0.11 | [−0.89, +0.72] | [−1.00, +0.77] | [−1.03, +0.81] |

- **r50-v5's advantage over r50-1 on crowded trays is not clear.** Both t intervals include 0. One photo, where r50-v5's error is 30 lower, carries much of the mean: without it the mean is −1.65, with a t interval by photo of [−3.80, +0.50].
- **r50-1's advantage over r18-1 holds by session but not quite by photo.**
- **Neither rule B outcome changes.** All of those intervals include 0.
- The t interval assumes roughly symmetric differences, which one difference of −30 strains, and each model here is a single training run. A clear answer needs more crowded trays from new sessions, and repeated training runs.

**What stays (owner, 2026-12-29).** r50-v5 stays the demo model. Rule A was fixed in advance and applied as written, and r50-v5's validation count accuracy was higher than r50-1's (0.834 against 0.751). What is withdrawn is the statement that r50-v5 is shown to be better on crowded trays. The recorded bootstrap figures and `tools/dense_tray_bootstrap.py` stay as they are, because they record what the rule used.

The session interval uses a cluster-robust standard error with the G/(G − 1) correction and 9 degrees of freedom; sessions come from `data/split_manifest.json`. The per-photo errors are in the run records named above, kept outside this repository because they list photos.

**Later comparisons.** A comparison over a few photos or training seeds uses a two-sided 95% paired t interval, not a percentile bootstrap. The next one planned, r50-v5 against RF-DETR-M, is fixed in the next section.

## Split v2 runs (fixed 2026-12-29): validation only

Six runs measure how well the r50-v5 and RF-DETR-M recipes count on capture sessions they were not trained on. Everything in this section was fixed by the owner before any of them. They have since finished: see [Split v2 results](#split-v2-results-2026-12-31-validation-only).

**Questions.** The main one is J1 of the [evidence register](evidence-register.md): how far does r50-v5's count accuracy fall when no capture session is shared between training and validation? The second is J5: does r50-v5 or RF-DETR-M count better on the same photos?

**Runs.** Training seeds 20261229, 20261230 and 20261231 for each model, the published recipes unchanged, on a Colab T4. Split v2 has 4,932 training photos and 253 validation photos; the validation photos come from 45 capture sessions, none of which is in training. The notebooks are in `notebooks/split-v2-runs/`. They use the Kaggle editions' hash-locked packages and stage runner, and carry a frozen copy of the package (`notebooks/split-v2/`), have no test-look cell and do not download the test annotations. The v2 test split stays unread. By the time the 2026-11-14 seed runs took on a Kaggle T4, the six runs need about 42 GPU hours; the time on Colab had not been measured when this was written.

**Venue (changed 2026-12-29, before any run).** The runs were first planned on a Kaggle T4. The owner moved them to Colab the same day. Only the venue changed in that step: the seeds, data, recipes, packages, questions, thresholds and rules are the same, and all six runs use the same kind of GPU.

**Resume (added 2026-12-29, before any run).** The first version of rule 3 restarted every interrupted run from the beginning. The owner changed it: an interrupted run now continues. Every 5 epochs the training process copies `last.pt`, `best.pt`, `best.json`, `history.jsonl` and `config.json` to the attempt's Drive folder, all from the same epoch, with the list of sessions so far. A new session uses the newest copy whose hashes all match and trains the epochs after it. The optimiser, the schedule and the random state are restored. In a test on the CPU, a tiny model that was cut off and continued ended with the same history and the same weights as an uninterrupted run (`tests/test_split_v2_resume.py`). On a T4 an exact match is not claimed, because some GPU operations are not deterministic.

**Rules.**

1. Both models finish one seed before the next seed starts, in the order of `SPLIT2_VARIANTS` in `tools/build_notebook.py`.
2. The results are read once, after all six runs. `tools/verify_kaggle_run.py` checks each run and withholds its figures; `tools/compare_split_v2.py` shows nothing until all six runs have passed. An incomplete set gets no result. Each notebook does print its own validation figures; they decide nothing.
3. A run is repeated only for a technical failure: it stopped before its first complete copy, its training broke off with an error that continuing does not fix, or the checker failed it. It starts again from the beginning with the same seed. A session that ends early is not a repeat: the next session continues the same attempt from its last complete copy, or starts a new attempt when there is none. A finished attempt, one whose results are all on Drive with matching hashes, is never continued. Every attempt has its own Drive folder, opened before training, and `sessions.json` lists each session with its start time, GPU and first epoch. The checker fails a run whose sessions are not recorded or did not all use a T4. A low score is never a reason. A problem with the ONNX export is not one either: the figures come from the trained model's own detections, saved before the export, so the notebook goes on and the checker records the problem without failing the run.
4. No result changes the demo model automatically. That stays the owner's decision.

**Counting threshold.** It is chosen again on split v2 for each run, out of fold. The photos are divided into five folds, and each capture session stays in one fold. Each fold is counted at the threshold chosen on the other four, by the rule used so far (lowest total count error, grid up to 0.50). The v1 figure of 0.834 is out of fold too, with folds by photo family. Two further readings are reported beside it and decide nothing: the published threshold, 0.48, and the same out-of-fold choice with the grid continued to 0.80.

**What is judged.**

- **J1:** the mean of r50-v5's three out-of-fold count accuracies. As predicted at 0.804 or lower (at least 0.03 below 0.834), refuted at 0.81 or higher, undecided between.
- **J5:** for each photo, the share of seeds that count it right, r50-v5 minus RF-DETR-M. The mean is given with a two-sided 95% t interval clustered by capture session (44 degrees of freedom).

**Limits, known in advance.**

- Between the models, three seeds can show only a gap of roughly 4 to 5 points (80% chance of detecting it). This is an estimate from the 2026-11-14 seed runs, and it assumes photos of one session are mildly alike (correlation 0.02 to 0.10), which has not been measured. The gap seen on v1 is about half a point. An interval that includes 0 means "not shown to differ", never "equal".
- The checkpoint is chosen on the same validation photos, as in every earlier run, so the figures are somewhat optimistic for new traps.
- Eight of the ten fold choices in r50-v5's two 2026-11-14 seed runs, divided the same way by capture session, were 0.50, the top of the threshold grid, so the best threshold may lie above it (J11). The grid is kept so that the v1 and v2 figures are chosen alike; the second reading up to 0.80 shows whether the limit matters.

## Split v2 results (2026-12-31): validation only

All six runs finished on a Colab T4 and passed `tools/verify_kaggle_run.py` (`VERIFIED-REMOTE`: the exported model was not checked again on a local copy of the photos). No run was repeated. Two r50-v5 runs were cut off and continued from their last complete copy, as the rules allow (seed 20261230 from epoch 15, seed 20261231 from epoch 10). `tools/compare_split_v2.py` was then run on all six together. The records are in `docs/split-v2-runs/`: one `*-verification.json` per run, and `comparison.json`.

| Seed | r50-v5 | RF-DETR-M |
| :-- | --: | --: |
| 20261229 | 0.763 | 0.759 |
| 20261230 | 0.775 | 0.719 |
| 20261231 | 0.794 | 0.767 |
| **Mean** | **0.777** | **0.748** |

Out-of-fold count accuracy, 253 validation photos from 45 capture sessions. A model that finds nothing scores 0.277.

**J1: as predicted.** r50-v5's mean is 0.777, against 0.834 on split v1. The rule asked for 0.804 or lower.

**J5: not shown to differ.** r50-v5 minus RF-DETR-M is +2.9 points, with a 95% interval of −0.3 to +6.1, clustered by session (44 degrees of freedom). The interval includes 0, so neither model is shown to count better on these photos. This does not show that they are equal.

**J2: as predicted, and by far more than expected.** This check asks how often a matched insect gets the right sex, once its species is right. The prediction was below 0.88 for rice black bug. The rule for reading it (the mean of r50-v5's three seeds decides) was fixed before the figures were computed:

| Right sex among matched insects | r50-v5, mean (three seeds) | RF-DETR-M, mean (three seeds) | r50-v5 on split v1 |
| :-- | --: | --: | --: |
| Rice black bug | **0.395** (0.390, 0.387, 0.408) | 0.363 (0.363, 0.364, 0.362) | 0.920 |
| White stemborer | 0.907 (0.902, 0.915, 0.905) | 0.921 (0.905, 0.923, 0.937) | 0.960 |

The kept epochs come early (1 to 3 of 40), but that is not the cause: no epoch of any of the six runs passes 0.61 for rice black bug. The mAP50 of the rice black bug sex classes is also far below the 0.70 mark for showing sexes: on average 0.276 (female) and 0.138 (male) for r50-v5. White stemborer male, at 0.676, is just below the mark too; white stemborer female is at 0.820.

*Looked at after the result, so it decides nothing:* most of the errors come from one capture session, `ses0058`. Its 19 photos hold nearly half of the matched rice black bugs, all labelled female, and the models call 96% to 100% of them male. The single photo in `ses0059` shows the same pattern. Without those two sessions, r50-v5 is right for about 0.76, still below 0.88. There are two possible explanations, and these runs cannot separate them: the models read the look of the session rather than the insect (the two largest rice black bug sessions in training are 89% and 100% male), or the sex labels of those two sessions are wrong. A pest expert has to look at them. The species counts, which are all the app shows, do not use the sex classes. The figures are in `docs/split-v2-runs/sex-check.json`.

**The demo model stays r50-v5.** No result changes it automatically (rule 4), and these show no better counter. The v2 test split is still unread.

**Two further readings, which decide nothing.** Means of the three seeds:

| Threshold | r50-v5 | RF-DETR-M |
| :-- | --: | --: |
| Fixed at the published 0.48 | 0.769 | 0.706 |
| Out of fold, grid continued to 0.80 | 0.767 | 0.754 |

RF-DETR-M's run with seed 20261231 chose thresholds of 0.28 and 0.30, and falls to 0.609 at 0.48. A threshold chosen for one trained model does not carry over safely to another run of the same recipe.

**What this does not show.**

- **How much of the drop comes from shared sessions.** The v1 and v2 validation sets are different photos, and v2's are harder to count by luck: 70 of the 253 hold a single insect, so finding nothing scores 0.277 there and 0.474 on v1. The 5.7-point gap mixes both causes. The 0.834 is also one run, while 0.777 is the mean of three.
- **A score for the published r50-v5 file.** It trained on photos that split v2 holds out, so it cannot be scored there. The 0.777 is the recipe's.
- **Whether the 0.80 quality gate would be met on clean test photos.** The gate was set for the test split, and r50-v5 met it on v1's. On these validation photos the recipe averages below 0.80.
- **Anything about phone photos, or new traps and places.** The dataset records sessions, not traps or sites.

## YOLOX-L baseline (fixed 2027-01-01): validation only

All three models trained so far are transformer detectors. This baseline adds one from the YOLO family, trained the same way, to check whether RT-DETR was a reasonable choice. Everything in this section except the trial result and the results was fixed by the owner before any of its runs. The runs have since finished: see [YOLOX-L results](#yolox-l-results-2027-01-01-validation-only).

**Question.** Does YOLOX-L or r50-v5 count better on photos from capture sessions they were not trained on, when both are trained with the same recipe?

**Model.** YOLOX-L (54 million parameters), from the weights its authors trained on COCO: `yolox_l.pth` of release 0.1.1rc0, 434,357,141 bytes, SHA-256 `1e6b7fa6240375370b2a8a8eab9066b3cdd43fd1d0bfa8d2027fd3a51def2917`. YOLOX was chosen because its code and weights are under Apache-2.0; Ultralytics YOLO is under AGPL-3.0, which would put conditions on the app. The model code is `src/rice_pest_detector/yolox.py`, a port of the authors' code. It was checked once on a computer against the authors' code. With the released weights, and the same new layers for this project's 4 classes in both, the outputs were identical and the losses agreed within about 1e-6. That check is not part of the tests.

**Runs.** Three, with training seeds 20261229, 20261230 and 20261231, on an NVIDIA RTX A5000 rented from Runpod. The notebooks are in `notebooks/split-v2-runs/`. The photos, labels, stage runner, saving and resuming are those of the [split v2 runs](#split-v2-runs-fixed-2026-12-29-validation-only), with the machine's attached storage in place of Google Drive; the packages are the same except for those listed below, and so is the recipe: 40 epochs, batch 4, AdamW at 1e-4 (backbone 1e-5), 640 × 640 photos, no added photo mixing or distortion, and the checkpoint with the best validation species mAP50. The v2 test split stays unread.

**Machine changed before any run (owner, 2027-01-01).** The trial and the three runs were first planned on a Colab T4, like r50-v5's. They move to a rented RTX A5000 because the Colab units left are needed for other work. The seeds, data, recipe, packages, questions and rules stay the same, and the trial and all three runs use the same kind of GPU. What this means for the comparison:

- r50-v5 was trained on a T4 and YOLOX-L is trained on an A5000. Two kinds of GPU round some sums differently, so even the same seed would not give the same weights on both. No effect in favour of either model is expected, but it was not measured: that would need r50-v5 trained again on an A5000.
- By default, PyTorch lets an A5000 compute part of its 32-bit work in a shorter format (TF32), which a T4 does not have. The notebooks turn that off, so 32-bit means the same on both.
- Training times cannot be compared between the two models.

**What YOLOX needs that the other models do not.** These choices were made before any run and are not tuned:

- YOLO models give several boxes for one insect. Overlapping boxes of the same species are removed, keeping the highest score (overlap limit 0.65, the authors' own). Female and male count as one species here, so that an insect is not counted twice when the model is unsure of its sex.
- At most 300 boxes are kept for a photo, as many as the other models can give.
- The score is the authors': the score that an insect is there, times the score of its class.

**Packages changed before any run (owner, 2027-01-01).** The package list was updated to close security alerts in transformers and filelock, before the trial and the three runs. YOLOX-L therefore trains with a slightly different list from r50-v5:

| Package | r50-v5's runs | YOLOX-L's runs |
| :-- | :-- | :-- |
| transformers | 5.20.1 | 5.25.0 |
| filelock | 4.2.4 | 4.3.0 |
| huggingface-hub | 2.2.0 | 2.9.0 |
| hf-xet | 1.7.0 | 1.8.2 |
| kernels | not installed | 0.19.3 |
| tomlkit | not installed | 0.15.3 |

Every other package is unchanged, including PyTorch 2.14.1, NumPy, Pillow, SciPy, pycocotools and ONNX Runtime. YOLOX-L's network, loss and box selection are in `yolox.py`, which uses none of the six, and the scoring does not use them either. No effect on the comparison is expected, but it was not measured: that would need r50-v5 trained again on the new list. The notebooks of earlier runs keep the old list (`notebooks/finished-runs/`).

**Rules.** Rules 2 to 4 of the split v2 runs apply, read for these three runs: the results are read once, after all three have passed `tools/verify_kaggle_run.py`; a run is repeated only for a technical failure, never for a low score; and no result changes the demo model automatically. Where those rules name Drive, read the storage attached to the machine, and where they name a T4, read an RTX A5000: the checker fails a run with a session on any other GPU. The runs go in seed order. Spending on the three runs is capped. At the cap the machine is stopped, the saved training state is kept, and the owner decides whether to go on, before any result is read. `tools/compare_yolox.py` shows nothing until all three have passed. r50-v5 is not trained again: its three finished runs are the other side.

**Trial before the runs.** Half-precision training of YOLOX-L has not been tested on a GPU. One trial trains for exactly one epoch on the training photos, with the first run's notebook, seed and settings. The evaluation after the epoch is replaced by a timed pass over the first 253 training photos of the split manifest that scores nothing. The trial passes if the epoch ends without the failure below and every score and box the network computes in that pass is a finite number, checked before duplicate removal and before any threshold. It gives no accuracy figure, and its weights are deleted.

**Trial result (2027-01-01): passed.** The epoch ended on an RTX A5000 with 1,229 updates and no loss that was not finite. Four more steps were skipped, as half-precision training does while it finds its loss scale. Every score and box in the pass over the 253 training photos was finite. The three runs therefore train in half precision, as planned, and they started after the trial passed.

| Part of the trial | Time or amount |
| :-- | --: |
| Installing the packages | 18.9 s |
| Downloading and checking the photos | 65.0 s |
| Training, one epoch | 163.8 s |
| Pass over 253 photos | 42.2 s |
| Peak GPU memory | 3.09 GB |

**If half precision fails.** Half precision fails if training stops because the loss or the gradients were not finite for 50 steps in a row, or because an epoch made no update (`train.py` checks both), or if the network gives a score or box that is not a finite number in the trial's pass or in the evaluation after an epoch (`yolox.py` then stops the run). All three runs are then trained in full precision, any that had finished included, and the change is recorded here before they start: it is the `fp16` setting of the three runs in `tools/build_notebook.py`, which `tools/verify_kaggle_run.py` compares with the setting each run used. Nothing else in the recipe changes. If full precision fails in the same way, no further run starts until the owner has decided what to do, before any result is read. A single step with a loss that is not finite is skipped and counted, in any precision, and is not a failure. Neither is a low score.

**How the result is read.** For each photo, the share of seeds that count it right, YOLOX-L minus r50-v5, with a two-sided 95% t interval clustered by capture session (44 degrees of freedom). The threshold is chosen out of fold, as for the six runs.

| 95% interval | Reading |
| :-- | :-- |
| All above 0 | YOLOX-L counts better on these photos. It is recorded as a candidate; the demo model stays |
| All below 0 | r50-v5 counts better on these photos |
| Includes 0 | Not shown to differ, which is not the same as equal |

Two further readings are reported and decide nothing: the threshold 0.48, which was chosen for r50-v5, and the out-of-fold choice with the grid continued to 0.80.

**Limits, known in advance.**

- **This is not YOLOX at its best.** Its authors mix and distort the photos, train for 300 epochs with another optimiser and average the weights. YOLOX-L may do better with their method. The result is about the two models under this project's recipe.
- The recipe was set for r50-v5, so it may suit r50-v5 better.
- YOLOX uses batch normalisation throughout, and a batch of 4 photos gives it a noisy estimate of the averages it needs.
- Three runs can show only a large gap. Between r50-v5 and RF-DETR-M the interval reached about 3 points either side of the difference.
- r50-v5's results were known when this was written. YOLOX-L's were not: no YOLOX model had been trained on this data.
- The checkpoint is chosen on the same validation photos, as in every earlier run, so the figures are somewhat optimistic for new traps.

### YOLOX-L results (2027-01-01): validation only

**r50-v5 counts better on these photos.** YOLOX-L counts 69.7% of the validation photos within tolerance and r50-v5 77.7%, each a mean of three runs. Within tolerance means that each species is within 1 insect when its true count is below 10, or within 10% otherwise. The difference is -8.0 points, with a 95% interval from -13.2 to -2.9. All of it is below 0, so by the table above r50-v5 counts better. The demo model stays.

| Seed | r50-v5 | YOLOX-L | YOLOX-L's thresholds over the five folds |
| :-- | --: | --: | :-- |
| 20261229 | 0.763 | 0.711 | 0.28 to 0.40 |
| 20261230 | 0.775 | 0.676 | 0.38 to 0.42 |
| 20261231 | 0.794 | 0.704 | 0.12 to 0.30 |
| **Mean** | **0.777** | **0.697** | |

Finding nothing in any photo would score 0.277. The figures were read once, after all three runs had passed the checker, with `tools/compare_yolox.py` ([comparison](split-v2-runs/yolox-comparison.json)).

**The two further readings, which decide nothing.**

- At the threshold 0.48, which was chosen for r50-v5, YOLOX-L scores 0.688, 0.656 and 0.628.
- With the grid continued to 0.80, YOLOX-L's figures do not change, and r50-v5's are 0.763, 0.755 and 0.783.

**The runs.** All three trained for 40 epochs in half precision on an RTX A5000, each in one session, with no loss that was not finite. None was repeated. The checkpoints kept are from epochs 6, 1 and 1, counted from 0.

**What this does not show.** It does not show that YOLOX is a weaker detector in general. The limits above still apply: YOLOX-L was trained with the recipe set for r50-v5 and not with its authors' own method.
