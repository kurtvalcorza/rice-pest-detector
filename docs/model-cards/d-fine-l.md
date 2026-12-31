---
license: apache-2.0
pipeline_tag: object-detection
base_model: ustc-community/dfine-large-coco
date_published: "2026-10-18"
---

# Rice-Pest Detector D-FINE-L (D-FINE large)

[![Hugging Face: ustc-community/dfine-large-coco](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-ustc--community%2Fdfine--large--coco-ffd21e)](https://huggingface.co/ustc-community/dfine-large-coco/tree/aa8f8211545e4cff5adf52ea512f9ac74a9824ec)
[![Upstream GitHub: Peterande/D-FINE](https://img.shields.io/badge/GitHub-Peterande%2FD--FINE-181717?logo=github)](https://github.com/Peterande/D-FINE)
[![arXiv: 2410.13842](https://img.shields.io/badge/arXiv-2410.13842-b31b1b)](https://arxiv.org/abs/2410.13842)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue)](https://www.apache.org/licenses/LICENSE-2.0)

> **⚠️ Notice.** This model is for research, training and evaluation only. It is not validated for production, clinical, diagnostic or safety-critical use. It is not a field pest-surveillance or pest-alert system. Its counts are experimental estimates: they are not agronomic advice and must not be the basis for any pest-management or spraying decision. A qualified person should review them. Results in this card are tutorial evidence, not benchmarks. The model and this card are provided "as is", without warranty of any kind. To the maximum extent permitted by law, the maintainers accept no liability for their use.
>
> This is a teaching and demonstration model, made for the *Coding with AI Agents* workshop. It is not an official tool, product or service of any organisation or government agency, and no organisation endorses it. It is **not made for farmers** and has not been validated in the field.

#### Description

This model is D-FINE at the large size, fine-tuned from the Hugging Face checkpoint `ustc-community/dfine-large-coco` at revision `aa8f8211545e4cff5adf52ea512f9ac74a9824ec`. The upstream authors report that checkpoint as trained on COCO 2017 only; the Objects365 variants were not used. This card describes the fine-tuned model published as Kaggle version 4, identified as `dfine-l` in this repository.

D-FINE is a real-time detector in the DETR family. A convolutional backbone (HGNetV2 in the pinned `config.json`) extracts image features, an encoder mixes them across scales and a transformer decoder refines 300 object queries over 6 layers. The upstream authors describe two additions. Each box edge is predicted as a probability distribution and refined layer by layer (Fine-grained Distribution Refinement). Later decoder layers also teach earlier ones during training (self-distillation).

At inference time the model reads one 640×640 RGB image and returns 300 boxes with four class logits each. The caller applies a sigmoid, takes the maximum over the four classes as the score and keeps queries scoring at or above a threshold. Matching is one-to-one, so no non-maximum suppression is applied. Adaptation happened through supervised fine-tuning of the whole network on labelled light-trap photos. There is no in-context conditioning and no learning at inference time.

The upstream checkpoint supplies the architecture and the COCO-pretrained weights; its 80-class COCO head was replaced by a new four-class head. This repository adds the rest:

- a family-grouped split of an open light-trap dataset, with COCO-format labels (`data/`);
- training code that generates the Colab notebook (`src/rice_pest_detector/train.py`, `tools/build_notebook.py`);
- the fine-tuned weights, exported to ONNX by `tools/export_onnx.py` and recorded by SHA-256 in `models/rice-pest-dfine-l.manifest.json`;
- evaluation, calibration and threshold tools (`src/rice_pest_detector/metrics.py`, `tools/calibrate_scores.py`, `tools/choose_demo_threshold.py`);
- the inference contract and its reference implementation (`docs/inference-contract.md`, `src/rice_pest_detector/infer.py`);
- a Flutter demonstration app for Android (`app/`), which can import this model and compare it with the default model, r50-v5.

#### Intended Use and Limitations

The model was built as a comparison detector for teaching how models are judged against each other, not to count pests for real decisions.

###### Primary Intended Uses

The task is object detection on a single photo of a light-trap tray. The input is one RGB image, resized to 640×640. The output is a list of boxes, each labelled as one of four classes (`RBB_FEMALE`, `RBB_MALE`, `WSB_FEMALE`, `WSB_MALE`) with a score. The demo app merges the sex classes and reports a count per species: rice black bug (*Scotinophara coarctata*) and white stemborer (*Scirpophaga innotata*).

The application domains envisioned during development are these:

- teaching, in the *Coding with AI Agents* workshop, how competing detectors are compared under rules fixed before the results;
- learning to build software that runs more than one model behind one inference contract;
- research and comparison of detectors on this repository's family-grouped split of the Deleña et al. light-trap dataset.

The model's role is a challenger. It was trained with the same split and recipe as the default model, r50-v5, and judged against it under prospectively documented rules. It did not replace r50-v5. In the demo app it is an optional model, which the app's compare screen can run beside the default on one photo.

###### Primary Intended Users

The intended users are participants in the *Coding with AI Agents* workshop and other learners building software with AI coding agents. Machine learning students and engineers studying detector comparison, and application developers studying on-device inference, are also intended users.

The deployment settings envisioned are teaching, self-study and research. A user may run the model on their own computer with ONNX Runtime, or import it into the demonstration app on their own Android phone or emulator. Neither setting involves real pest-management work.

The model assumes users who:

- know what an object detector, a confidence score and a counting threshold are, and that a count is an estimate with an error;
- can read mean average precision, mean absolute error and calibration error, and can follow `docs/evaluation-record.md`;
- can run Python 3.12 or the Flutter toolchain, and can check a file's SHA-256 before use;
- understand that the model has seen only light-trap photos from one dataset, and that it is not robust to other photos.

The model is not built for farmers, extension workers or pest-control operators, and assumes no agronomic expertise of its users.

###### Out-of-scope use cases

The model is not for the uses below.

- **Capability: other species.** It detects only rice black bug and white stemborer. Any other insect on a tray is either missed or miscounted as one of these two species.
- **Capability: reporting by sex.** The four classes separate female and male, but the app reports species only. Sex-class figures are evaluation evidence, not an output to rely on. On new capture sessions (split v2 validation), the other two recipes give the right sex for only 0.395 and 0.363 of matched rice black bugs; this recipe was not trained on split v2 (`docs/evidence-register.md`, J2).
- **Capability: tasks other than box detection.** The model does not segment insects, measure their size, track them across frames or classify a whole tray as pest-free. The training data contains no pest-free images, so behaviour on empty trays is not measured.
- **Capability: replacing the default model.** It is not the demo app's default and did not meet the rule for replacing it. Use r50-v5 where one model must be chosen.
- **Capability: exact score reproduction.** The ONNX file's scores differ from the PyTorch model's by up to 2.95e-3 at the operating threshold. Do not use it where scores must match PyTorch within 1e-3.
- **Input: other photos.** Do not use it on photos from other trap designs, crops or regions, or from cameras other than a phone's. Phone photos of light-trap trays taken in the field are an intended input for teaching and demonstration, but untested: performance on them is not measured, and no field validation set exists.
- **Input: image size and shape.** The model takes exactly `(1, 3, 640, 640)`. Every photo is resized to 640×640 without keeping its aspect ratio, so non-square photos are stretched. The demo app rejects photos smaller than 32 pixels on a side.
- **Input: crowded trays.** Do not use counts from trays with more than 30 insects without review. Crowded trays have the largest errors, and the app flags photos with more than 30 counted insects. The model cannot return more than 300 detections per photo.
- **Decision: pest management.** Do not use it for any pest-management, spraying or treatment decision. No such use is admissible without field validation and expert review of every count.
- **Decision: unattended use.** Do not use its counts without a person reviewing them, and do not use it as a field tool or a surveillance system.
- **Decision: official use.** Do not use it in any official or institutional role, or in any way that implies an organisation endorses it.

#### Factors

The factors considered during development are insect classes and tray density, the capture of the dataset's photos, and the compute and data conditions under which the reported figures hold.

###### Groups

The model is not human-centric. Its inputs are photos of insects on light-trap trays, and its four output classes are insect species and sex. No person is a data subject of the task, so demographic or phenotypic groups of people do not apply to its outputs.

The categories of data instance that this repository did evaluate are the four insect classes and the density of insects per photo. Per-class mAP50 and error on trays with 30 or more insects are reported under Performance Measures. Crowded trays are the weakest case.

The upstream checkpoint was pretrained on COCO 2017, which contains photos of people. This repository has not audited that corpus by group, and the upstream model page does not report a group audit. The COCO head was replaced, and the fine-tuned model has no person class.

No audit by region, trap type, camera, season or pest population was possible, because the dataset leaves its capture date, location and trap fields blank. An operator who uses the model on their own photos is expected to perform that audit: label a sample of their own photos and compare `count_errors` across regions, trap types, cameras and densities before relying on any count.

###### Instrumentation

The data comes from light traps whose trays were photographed. The training and evaluation photos are from the Deleña et al. dataset on Zenodo (doi:10.5281/zenodo.20066074). The dataset does not document the camera, lens, lighting or capture procedure.

The characteristics that materially affect the data are these:

- every image was pre-stretched to 640×640 before release, so the original resolution and aspect ratio are lost;
- the photos are exports with augmented variants: one original photo and its variants form a family, and some variants are greyscale;
- capture date, location and trap fields are blank in all metadata rows;
- the annotations are not documented as human-verified;
- 652 label files contained polygon rows, which this repository converted to bounding boxes (`data/README.md`);
- a scan of all 5,453 images used found every image at 640×640 with no EXIF rotation tag.

Instrument error reaches the model as image error. A different camera, focus, exposure, white balance or tray background shifts the pixel distribution away from the training photos. Label errors in the dataset reach the model as training noise and reach the evaluation as wrong reference counts. The repository cannot detect any of these at inference time: it has no out-of-distribution check. The app's review flags react only to low scores and crowding, which is an indirect signal at best.

###### Environment

**Operating environment.** The distributed form is an ONNX file at opset 17, with float32 input `pixel_values` of shape `(1, 3, 640, 640)`. It was checked on CPU with ONNX Runtime's `CPUExecutionProvider`. The repository was last tested with `onnxruntime` 1.31.0. The demo app runs imported models with ONNX Runtime 1.28.0 on Android through `flutter_onnxruntime` 1.9.0. No GPU is needed for inference.

Measured by this repository: the median CPU time per photo was 0.14 s, over 10 photos on one laptop. The laptop's CPU model is not recorded in `docs/evaluation-record.md`. Latency on a phone has not been measured, and memory use has not been measured on any device. The ONNX scores differ from PyTorch by up to 2.95e-3 at threshold 0.48 on CPU; other runtimes and devices are not measured. Training needs a CUDA GPU: the notebook stops if none is attached, and it ran on a Colab T4.

**Data environment.** The reported figures hold for light-trap tray photos like those in the dataset. The validation and test splits are family-grouped holdouts from the same dataset, so they measure performance on new photos of the same kind, not on a new kind of photo. They are not independent of training, though: this is split v1, which did not keep capture sessions together. 238 of the 253 validation photos and 248 of the 252 test photos share a capture session with training photos (`docs/evidence-register.md`, J1). The figures are therefore for new photos of familiar trays and are probably optimistic; by how much has not been measured for this model. The r50-v5 recipe fell from 0.834 to 0.777 when trained again on split v2, though on different photos. The repository assumes inference photos come from the same distribution: similar trays, lighting, insect sizes and image preparation.

Degradation when that assumption fails is not measured: other traps, cameras, crops, regions, seasons, lighting and phone photos taken in the field are all untested. Within the dataset, accuracy degrades with crowding: white stemborer error on trays with 30 or more insects is several times the per-photo average error.

#### Metrics

The measures were chosen because the app's output is a count per species, while detection quality and score meaning determine whether that count can be trusted.

###### Performance Measures

The repository reports these measures. Names are the keys the code writes.

- `map50_species` (`evaluate` in `src/rice_pest_detector/train.py`): mean average precision at IoU 0.50 with female and male merged into species, via pycocotools with `maxDets = [1, 10, 300]`. It measures ranking quality over all detections, independent of the counting threshold.
- `map50_by_class`: the same at four classes, with `all` and one value per class (`RBB_FEMALE`, `RBB_MALE`, `WSB_FEMALE`, `WSB_MALE`).
- `count_accuracy` (`src/rice_pest_detector/metrics.py`): the share of photos where both species' counts are within ±1 of the truth when the true count is below 10, or within ±10% otherwise. It measures discrete counting correctness at the threshold.
- `count_accuracy_no_detection_baseline`: the same measure for predicting zero insects everywhere.
- `count_errors`: per species, `mae` (mean absolute error), `bias` (mean signed error; negative is an undercount), `exact` (share counted exactly), `presence_recall` and `mae_by_density` (bins `1-9`, `10-29`, `30+`).
- `confusion`, `detections_kept` and `top_score_per_image`, reported by `evaluate` beside the others.
- `ece` (`tools/calibrate_scores.py`): expected calibration error over 10 equal-width bins, which measures how well raw scores match observed precision.

Each measure covers a gap in the others. mAP alone would hide a threshold that counts nothing, because it ignores the threshold. Count accuracy alone overstates skill, because about 46% of validation and test photos hold exactly one insect and pass at ±1 when nothing is detected; the baseline exposes that. MAE and bias give the size and direction of the error, and the density bins show where counting fails. ECE matters because the app's review flag reads a raw score as a probability.

Results, measured by this repository. Validation counts are out-of-fold (see Approaches to uncertainty and variability). The test column is a post-hoc evaluation at the project owner's request, made after the demo model had been chosen and after r50-v5's prospectively documented test evaluation. It is for comparison only and was **not** used to select any model.

| Measure | Test, 252 photos, post-hoc, threshold 0.50 | Validation, 253 photos |
| :-- | --: | --: |
| `map50_species` | 0.946 | 0.940 (best epoch) |
| `map50_by_class` `all` | 0.845 | 0.848 (best epoch) |
| `RBB_FEMALE` / `RBB_MALE` / `WSB_FEMALE` / `WSB_MALE` | 0.868 / 0.748 / 0.883 / 0.882 | 0.933 / 0.777 / 0.819 / 0.864 |
| `count_accuracy` | 0.833 | 0.822 (out-of-fold) |
| `count_accuracy_no_detection_baseline` | 0.456 | 0.474 |
| `mae`, RBB / WSB | 0.55 / 1.07 | 0.28 / 1.38 (out-of-fold) |
| `bias`, RBB / WSB | +0.48 / +0.45 | not recorded |
| `exact`, RBB / WSB | 84% / 71% | not recorded |
| WSB `mae_by_density` `30+` | 5.26 (23 photos) | 8.56 (18 photos) |
| RBB `mae_by_density` `30+` | 3.47 (17 photos) | not recorded |
| `ece`, raw scores | not measured | 0.048 |
| `ece`, counted detections only | not measured | 0.087 |
| Highest top score on any photo | not recorded | 0.9590 |

Presence recall, the other density bins and the confusion counts are not recorded in `docs/evaluation-record.md` for this model. Its count accuracy may be understated, because the threshold search stopped at the top of its grid (see Decision thresholds).

###### Decision thresholds

**The default decision rule.** Each query's score is the sigmoid of its logit, computed in float64, taking the maximum over the four classes. The predicted class is the argmax over the four classes. The max and the argmax are implicit decision rules: a query never carries two classes. Female and male classes are then merged into species for counting. A query is kept if its score is at or above the threshold; the comparison is inclusive. The model applies no non-maximum suppression. The contract's default threshold is 0.50 when a caller passes none (`src/rice_pest_detector/infer.py`).

**The counting threshold, 0.50.** `models/rice-pest-dfine-l.manifest.json` sets `threshold` to 0.5. `tools/choose_demo_threshold.py` chooses the value with the lowest total count error on validation, on a grid from 0.02 to 0.50 in steps of 0.02, preferring the higher threshold on ties. Inside 5 family-grouped folds it chose 0.50 in four folds and 0.48 in one.

**The grid edge.** Four of five folds chose 0.50, the top of the grid. The MAE-optimal threshold for this model may therefore lie above 0.50, and its count accuracy may be understated. The grid was fixed before any result for this model and was not extended afterwards, so this remains unmeasured.

**The review flags.** The app flags a photo when any counted detection scores below `review_below`, 0.68 for this model. That is the raw score whose Platt-calibrated probability on validation is about 0.74, the same meaning as the default model's flag. The Platt parameters for this model are not recorded in `docs/evaluation-record.md`. The 0.74 is pooled over both species: within 0.04 of `review_below` on validation, detections were real 95% of the time for rice black bug and 65% for white stemborer, so the flag is weaker for white stemborer, the species on crowded trays. The app also flags any photo with more than 30 counted insects (`crowdedAbove` in `app/lib/counting/counting.dart`); this limit is the same for every model.

**Acceptance thresholds set during development.** The model's specification (`specs/001-model-training/spec.md`, success criteria SC-002 to SC-006) records the quality gates, which were set before training: `map50_species` ≥ 0.80, `count_accuracy` ≥ 0.80, and each sex class ≥ 0.70 before sex classes may be shown. It also records the ship gates: ONNX ≤ 200 MB, CPU time ≤ 5 s per photo and parity with PyTorch (same kept detections, box IoU ≥ 0.99, score difference ≤ 1e-3). These are quality bars for a teaching demo, chosen before any result. They are not agronomic action thresholds, and no target domain imposed them. This model meets the size and speed gates and, on validation and on the post-hoc test, the quality gates. It does **not** meet the parity gate: its score difference is 2.95e-3.

**The replacement rule.** A challenger could replace the default model only if its out-of-fold count accuracy beat r50-v5's and the 95% bootstrap interval of its dense-tray error difference lay entirely below 0. This model's count accuracy was lower (0.822 against 0.834), which alone fails the rule, so it did not replace r50-v5.

**Thresholds left to the caller.** Anyone who sets their own threshold owns that choice. Lowering it keeps more detections, which reduces missed pests and adds false alarms. Raising it does the opposite. A missed pest leads to an undercount, which could delay attention to a real infestation. A false alarm leads to an overcount, which could prompt needless concern or pesticide use. Weigh those two costs for your own setting. Then choose the threshold on your own labelled photos with an extended grid, because this model's best value may lie above 0.50, never on the photos you report results on. Keep `review_below` at or above the threshold; the app's manifest parser enforces this. No threshold makes the model fit for a spraying decision.

###### Approaches to uncertainty and variability

**Estimation procedures.** Every figure for this model comes from one training run, with one seed (`20261013`), except the repeated-seed figures under Dispersion. The run was interrupted once and resumed from its saved checkpoint at epoch 3, with random state restored. The checkpoint was chosen as the epoch with the highest validation `map50_species` over 40 epochs (epoch 3, counting from 0). That selection makes the validation mAP slightly optimistic.

Validation counts are out-of-fold. The 253 validation photos were split into 5 folds grouped by family (fold seed `20261016`). For each fold, the threshold and the Platt fit were chosen on the other four folds and applied to the held-out fold. Two caveats apply (2026-11-01). The folds group photos by family, not by the near-duplicate group the split uses: two such groups, holding 16 of the 253 families, have families in more than one fold, so some held-out photos have near-duplicates in the folds the threshold was chosen on; how much this flatters the out-of-fold figures has not been estimated. And the detector itself, through its checkpoint, was chosen on these same validation photos, so the out-of-fold figures measure the threshold and calibration choice for this fixed detector, not the whole selection procedure. The test figures are the separate estimate.

The test figures come from one post-hoc evaluation of 252 photos at threshold 0.50. It went beyond the prospectively documented rule, which allowed one test evaluation for one model, and that evaluation went to r50-v5. This test split had already been evaluated four times for other models.

**Dispersion.** No confidence interval is reported for mAP, count accuracy or MAE. The only interval is from a paired bootstrap on the 18 validation photos with 30 or more white stemborers: 10,000 resamples of photos, seed `20261017`. Against r50-v5, the mean paired difference in white stemborer absolute error (this model minus r50-v5) was −0.11, with a 95% interval of [−0.89, +0.72]: a tie. This model was better on 8 of those photos and worse on 5. A 95% paired t interval, which suits so few photos better, also includes 0: [−1.00, +0.77] (added 2026-12-29).

Differences of a few points in count accuracy between the three fine-tuned models are within run-to-run variation. Each model's recipe was later trained three times on Kaggle, with seeds `20261013`, `20261114` and `20261115` (validation only, at the model's fixed counting threshold; `docs/evaluation-record.md`, "Repeated-seed runs"). Count accuracy was 0.810 to 0.846 for r50-v5, 0.822 to 0.834 for RF-DETR-M and 0.814 in all three runs for D-FINE-L. Three runs give a rough spread, not a confidence interval. They are separate checkpoints from the published ones, none was evaluated on test, and variation due to the split has not been measured. One of the three, RF-DETR-M, counted best on validation (0.846) and worst on test (0.806).

**Sources of variability.** The seed fixes Python, NumPy and PyTorch random state, and the data-loader shuffle uses seed plus epoch. Random state is restored on resume. Not controlled: non-deterministic CUDA kernels, float16 autocast and the GPU type. The new class head is randomly initialised from the seed. ONNX and PyTorch differ in numerics: up to 2.95e-3 in score at threshold 0.48, and up to 7.5e-3 at 0.04. A detection whose score lies within that distance of the threshold can be kept by one runtime and dropped by the other.

**Confidence outputs.** The score is a sigmoid output, not a calibrated probability. On validation its expected calibration error was 0.048 across all detections down to the 0.01 score floor, but 81% of those score below 0.1, which flatters the figure. Over the detections the app counts (score 0.50 or above) the error is 0.087, and scores run low: above 0.6 a score understates how often a detection is real (scores of 0.7 to 0.8 were real 85% of the time). The app's review level pools both species: near it, rice black bug detections were real 95% of the time and white stemborer 65%. The app uses raw scores and does not apply a calibration. To obtain calibrated probabilities on other photos, label a sample and fit Platt scaling with `tools/calibrate_scores.py`.

#### Ethical considerations and biases

No external ethics board reviewed this model, and it was not tested with any group of users for clearance.

###### Data

**Pretraining.** The upstream authors report that `ustc-community/dfine-large-coco` was trained on COCO 2017 train2017 and validated on val2017. COCO is a corpus of everyday photos that includes many photos of people. The upstream model page does not describe the backbone's own pretraining data, and the disclosure ends there. Sensitive or personal content in the pretraining data is therefore not ruled out.

**Fine-tuning.** The model was fine-tuned on the Deleña et al. light-trap dataset (Zenodo, doi:10.5281/zenodo.20066074, CC BY 4.0). The split used 4,948 training, 253 validation and 252 test photos. The photos show insects on trap trays and are not intended to contain people. Their capture metadata is blank. This repository did not audit every image for incidental personal content, so it is not known to contain none; no such content was observed.

**What this repository distributes.** It distributes code, the split manifest, COCO-format labels derived from the dataset, generated notebooks and model manifests with SHA-256 digests. It does not distribute images: the notebooks download the archive from Zenodo and check every image. It does not contain the model weights: ONNX and PyTorch files are excluded from version control. The ONNX file is published on Kaggle at [https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector/Onnx/d-fine-l](https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector/Onnx/d-fine-l), with a manifest and a copy of this card. The PyTorch checkpoint is published there too, as `best.pt` and `best.safetensors`, at [https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector/PyTorch/d-fine-l](https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector/PyTorch/d-fine-l).

**Operator obligation.** Photos supplied at inference may contain people, faces or location data in their EXIF fields. The model does not check for any of these. The demo app keeps photos and history in the app's own storage on the phone and makes no network call except an explicit model download. Before sharing photos or counts, the operator must check them for personal, sensitive or proprietary content.

###### Human Life

The model is not intended for decisions in health, safety, criminal justice, employment, credit, housing or any other domain central to human life. It is a teaching model.

Its domain still bears on livelihoods. Pest-management decisions affect crop losses, farm income, pesticide use and the exposure of people and the environment to pesticides. The model has not been validated or certified for any such decision, by anyone. Its only validation is this repository's evaluation on held-out photos from the same dataset. No field validation, agronomic review or regulatory clearance has taken place.

Use by farmers or extension services is foreseeable, though not intended. It would be admissible only under all of these conditions:

- a field validation set of local photos, labelled by entomologists or other trained annotators;
- independent review of the results by agricultural experts;
- a qualified person reviewing every count before it informs anything;
- compliance with local pest-management and pesticide regulations.

###### Mitigations

Each mitigation below is implemented in this repository and can be inspected.

**Supply-chain integrity.**

- The notebook pins the base checkpoint: `TrainConfig(base_model="ustc-community/dfine-large-coco", revision="aa8f8211545e4cff5adf52ea512f9ac74a9824ec", …)` in `notebooks/train_colab_dfine-l.ipynb`. The notebook also pins `transformers==5.20.1`.
- The notebook checks the Zenodo archive's size, MD5 and SHA-256, and every image against `data/split_manifest.json`, before training.
- `models/rice-pest-dfine-l.manifest.json` records the ONNX file's SHA-256 and size. The app installs a model only if both match, and re-checks the size and SHA-256 when it loads a model. A stamp from an earlier successful check lets it skip the hash only while the file's size and modification time are unchanged.
- The app identifies the default model by its SHA-256, so this model's manifest cannot claim the default's id to avoid the not-validated banner.

**Input integrity.**

- The app's manifest parser rejects unknown, missing or out-of-range fields. It requires `input_size` from 320 to 1280, a `threshold` above 0.02 and a `review_below` not under the threshold.
- Importing a model checks size, SHA-256, the ONNX input and output names and shapes, and a self-test on a synthetic image that must give finite outputs of the right shape. On any failure the app deletes the copies, says why and keeps the current model.
- Inputs follow `docs/inference-contract.md`: EXIF orientation applied first, conversion to RGB, bilinear resize. The app rejects photos under 32 pixels a side.
- Label validation (`src/rice_pest_detector/labels.py`) rejects class ids outside 0–3, boxes outside the image, zero areas and non-finite coordinates. A family with an invalid label is excluded and logged in `data/exclusions.json`.

**Statistical mitigations.**

- Splits are grouped by family, and near-duplicate families (dHash distance ≤ 1) are grouped before splitting. No family or duplicate group appears in more than one split, but capture sessions do (see Data environment). Validation and test keep one photo per family.
- Threshold and calibration are chosen out-of-fold on validation only. The test split is never read during training or threshold choice.
- The rules for choosing the demo model and for spending the test evaluation were fixed in writing before any result they judged (`docs/evaluation-record.md`). This model's test result was computed after the choice and is labelled post-hoc.
- The notebook's test cell refuses to run while `THRESHOLD = None`. `check_cached_test` refuses a cached test result unless its weights, manifest, annotations, threshold and evaluator version all match.
- No class balancing or re-weighting was applied.

**Reproducibility.**

- The seed `20261013` is fixed, and `last.pt` stores an experiment fingerprint; resuming refuses a run folder from a different experiment.
- Notebooks are generated by `tools/build_notebook.py`, whose `--check` mode confirms the committed file matches the source.
- ONNX output was compared with PyTorch by `parity` in `tools/export_onnx.py`, and the gap is recorded in the manifest's `notes` field (see Verification records).

**Refusals.**

- The app reports species only and does not show sex classes.
- The app gives no treatment or spray advice. The test `no string gives treatment or spray advice` in `app/test/l10n_test.dart` fails if any string suggests one.
- The manifest declares `"validated": false`. Because this is not the default model, the app shows a "not validated" banner on the home screen, on its results, in the compare screen and in shared summaries.

###### Risks and harms

- **Miscounting crowded trays.** On trays with 30 or more white stemborers, mean absolute error was 5.26 per photo on test and 8.56 on validation. On trays with 30 or more rice black bugs it was 3.47 on test. Such trays were 23 and 17 of 252 test photos. The operator, and anyone acting on the count, bears the harm. Misused for decisions, a miscount could misstate an infestation. The crowded-tray flag reduces but does not remove this risk.
- **Runtime disagreement near the threshold.** The ONNX file and the PyTorch model disagree by up to 2.95e-3 in score at 0.48. At 0.04, two of 10 parity photos differed by one or two detections. Counts from the ONNX file can therefore differ slightly from the evaluated PyTorch figures on photos with many borderline detections.
- **Overcounting.** On test the signed bias was +0.48 rice black bug and +0.45 white stemborer per photo, a slight overcount on average.
- **Out-of-distribution photos.** On photos unlike the dataset, the model can return confident detections that are wrong, such as other insects counted as rice black bug. It has no out-of-distribution check, and behaviour on empty trays is unmeasured. Every untested photo source carries this risk, and its size is unknown.
- **Overconfidence.** The calibration holds for validation photos only. On other photos, a score of 0.68 may not mean a 74% chance of a real insect, so the review flag can miss doubtful counts.
- **Automation bias.** A clean-looking count invites trust. Users may accept counts without checking, especially on photos without a flag. Unflagged photos are not guaranteed correct.
- **Misuse as an official or advisory tool.** Presenting counts as surveillance data or as a basis for spraying could lead to needless or missed pesticide use. Farmers, consumers and the environment would bear that harm.
- **Leakage across capture sessions.** Most validation and test photos share a capture session with training photos (see Data environment), which probably makes the figures optimistic.
- **Undetected leakage.** Deduplication stops at Hamming distance 1. 42 test families lie within distance 2 of a training family, and the three closest test pairs were inspected by eye on 2026-11-14 and are different insects. Remaining near-duplicates would make the test figures optimistic.
- **Reused test split.** The test split had been evaluated four times before this model's post-hoc evaluation. Its test figures are comparison evidence, not an unbiased estimate.
- **Bias from the data.** The dataset's regions, seasons and trap types are undocumented. Any skew in them passes into the model unmeasured. Users in places unlike the source bear the resulting error.

###### Use cases

These uses are unacceptable even where the model would work:

- presenting its counts as official pest surveillance, pest alerts or agronomic advice;
- using its counts to justify, schedule or dose a pesticide application or spraying;
- implying that any organisation or government agency endorses, operates or validated it;
- marketing or supplying it to farmers as a validated tool;
- deceptive applications, such as publishing its counts as survey data without saying they are unvalidated model estimates.

Surveillance of people, biometric or demographic profiling and social scoring do not apply in the usual sense. The model detects only four insect classes and makes no inference about people. Using it on photos of people is out of scope, and its outputs would be meaningless there.

Unlawful discrimination in employment, housing, credit, insurance, education or healthcare does not apply, because the model makes no decision about any person.

The Apache-2.0 licence of the upstream weights permits broad use and adds no use prohibition. Its notice and attribution terms apply. Use of the fine-tuning data requires attribution under CC BY 4.0.

---

## Model files and digests

| Item | Value |
| :-- | :-- |
| ONNX file | `rice-pest-dfine-l.onnx` |
| Size | 125,611,873 bytes (125.6 MB) |
| SHA-256 | `3cf578df735d12269bde78bc9e7765fdf016f410585c3eb46e939c6e0e46b9cf` |
| Kaggle version | 4 (2026-10-25). The validation figures on this card were measured on version 3; on version 4 the count accuracy was checked again (0.822 on both), but the calibration was not run again. Version 3 (`c823f5d8…`, 125,213,572 bytes) computed its encoder position embedding in float64, which the app's ONNX Runtime 1.28 cannot load; version 4 stores that embedding as precomputed constants and is otherwise the same graph. Outputs are identical (see the evaluation record, "D-FINE-L ONNX version 4") |
| Opset | 17 |
| Manifest | [`models/rice-pest-dfine-l.manifest.json`](../../models/rice-pest-dfine-l.manifest.json) |
| Source checkpoint | `best.pt`, SHA-256 beginning `758e2d12`, epoch 3 (counting from 0); published on Kaggle as [`PyTorch/d-fine-l`](https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector/PyTorch/d-fine-l) |
| Base model | `ustc-community/dfine-large-coco` at `aa8f8211545e4cff5adf52ea512f9ac74a9824ec` |

Check the file before use, for example with `sha256sum rice-pest-dfine-l.onnx` or `Get-FileHash rice-pest-dfine-l.onnx -Algorithm SHA256`. Do not use a file whose digest or size differs.

## Input and output contract

The full contract is [`docs/inference-contract.md`](../inference-contract.md); the reference implementation is [`src/rice_pest_detector/infer.py`](../../src/rice_pest_detector/infer.py).

| Tensor | Shape | Content |
| :-- | :-- | :-- |
| `pixel_values` (input) | `(1, 3, 640, 640)`, float32 | RGB, EXIF orientation applied, bilinear resize to 640×640, divided by 255, no mean or standard-deviation normalisation |
| `logits` (output) | `(1, 300, 4)` | raw class logits per query, before the sigmoid |
| `pred_boxes` (output) | `(1, 300, 4)` | normalised `cx, cy, w, h` per query |

Class ids: 0 `RBB_FEMALE`, 1 `RBB_MALE`, 2 `WSB_FEMALE`, 3 `WSB_MALE`. Classes 0 and 1 count as rice black bug; 2 and 3 as white stemborer. Convert boxes with the width and height of the image after EXIF rotation.

## Training configuration

| Setting | Value |
| :-- | :-- |
| Notebook | [`notebooks/train_colab_dfine-l.ipynb`](../../notebooks/train_colab_dfine-l.ipynb), generated by `tools/build_notebook.py --revision aa8f8211545e4cff5adf52ea512f9ac74a9824ec --variant dfine-l` |
| Library | `transformers==5.20.1`; the training code needs 5.18 or later, because earlier releases compute the D-FINE and RT-DETR main loss over the denoising queries ([transformers PR #48528](https://github.com/huggingface/transformers/pull/48528)) |
| Head | new 4-class head, `num_queries` 300 |
| Optimiser | AdamW, learning rate 1e-4, 1e-5 for parameters whose names contain `backbone`, weight decay 1e-4 |
| Schedule | cosine annealing over 40 epochs, batch 4, gradient clipping at 0.1 |
| Precision | float16 autocast, with the matcher and losses in float32; updates with a non-finite gradient are skipped |
| Seed | `20261013` |
| Augmentation | none online; the training split keeps every augmented variant the dataset supplies |
| Checkpoint selection | highest validation `map50_species`; best at epoch 3 of 0–39 |

## Using the model with the demo app

The app's documentation is in the [README](../../README.md#demo-app-android). This is not the default model, so the app marks its counts as not validated.

1. Obtain `rice-pest-dfine-l.onnx` and check its SHA-256 and size against the table above.
2. In the app, open Settings, then Model, then "Import a model from a file".
3. Pick `models/rice-pest-dfine-l.manifest.json`, then the `.onnx` file. The app enables the model only if every import check passes.
4. Use "Compare models on one photo" to see its counts beside the default model's. Expect species counts, review flags and the not-validated banner but no advice.

## Verification records

Each record below is one execution, as recorded in [`docs/evaluation-record.md`](../evaluation-record.md). The run artefacts it cites (executed notebooks, checkpoints, result files) are not part of the public repository, so these records cannot be reproduced exactly from the repository alone; the exported ONNX files and the PyTorch checkpoints are published on Kaggle.

**Training run**

- **Date:** 2026-10-17 (finished 17:47 UTC)
- **Subject:** `notebooks/train_colab_dfine-l.ipynb`, the committed notebook run unchanged. **Executed build:** the first attempt started on the notebook of commit `665e7a4` (about 03:20 UTC); the record does not say which build the resumed session (10:40 UTC) ran, though at 640 px the two do not differ; **committed build:** a rebuild from `820c298` (04:09 UTC) that adds an input-size option and changes nothing at 640 px (evaluation record, "Notebook audit (2026-11-07)").
- **Runtime:** Google Colab, NVIDIA T4 GPU, `transformers==5.20.1` as pinned in the notebook. Python and PyTorch versions are not recorded in the evaluation record.
- **Procedure:** all cells run through the Colab command-line interface; batch 4, 40 epochs. The first attempt was interrupted when the computer driving the session restarted; the run resumed from its saved checkpoint at epoch 3. The last cell stopped at the locked test cell, as designed.
- **Observed result:** 25,617 s wall clock for the resumed part; best validation `map50_species` 0.940 at epoch 3, four-class 0.848; highest validation score on any photo 0.9590; `best.pt` SHA-256 beginning `758e2d12`.
- **Caveats:** one run with one seed, resumed once; the wall clock of the first attempt is not recorded; the validation mAP is the maximum over 40 epochs and so slightly optimistic.

**Validation analysis**

- **Date:** 2026-10-18
- **Subject:** `rice-pest-dfine-l.onnx` (SHA-256 `c823f5d8…`) with `tools/calibrate_scores.py` and `tools/choose_demo_threshold.py`
- **Runtime:** CPU, ONNX Runtime `CPUExecutionProvider`; version not recorded
- **Procedure:** all 253 validation photos; Platt fit; 5 family-grouped folds with the threshold re-chosen inside each fold; paired bootstrap on the 18 dense photos against r50-v5
- **Observed result:** out-of-fold `count_accuracy` 0.822; MAE RBB 0.28, WSB 1.38; WSB `30+` MAE 8.56; raw `ece` 0.048; fold thresholds 0.50 in four folds and 0.48 in one; bootstrap difference −0.11, 95% interval [−0.89, +0.72]
- **Caveats:** validation only; four folds chose the top of the threshold grid

**Test evaluation (post-hoc, comparison only)**

- **Date:** 2026-10-18
- **Subject:** the PyTorch checkpoint (`best.pt` beginning `758e2d12`) with `evaluate` from `src/rice_pest_detector/train.py`, the same code as r50-v5's test evaluation
- **Runtime:** local CPU; library versions are not recorded in the evaluation record
- **Procedure:** after the demo model was fixed and after r50-v5's test evaluation, at the project owner's request; the 252 test photos evaluated once at threshold 0.50; the result file is marked as a post-hoc exception
- **Observed result:** `map50_species` 0.946; `count_accuracy` 0.833 (baseline 0.456); sex classes 0.868 / 0.748 / 0.883 / 0.882; further figures under Performance Measures
- **Caveats:** not used to select any model; the test split had been evaluated four times before; run on the PyTorch checkpoint, not the ONNX file

**ONNX parity and CPU latency**

- **Date:** 2026-10-18
- **Subject:** `rice-pest-dfine-l.onnx` (SHA-256 `c823f5d8…`) against the PyTorch checkpoint, with `parity` in `tools/export_onnx.py`
- **Runtime:** CPU, ONNX Runtime `CPUExecutionProvider`; version and CPU model not recorded
- **Procedure:** 10 validation photos at threshold 0.48; a second, query-by-query comparison at 0.04; CPU time as the median over 10 photos
- **Observed result:** at 0.48, kept detections and classes identical, box IoU 1.000, maximum score difference 2.95e-3, above the 1e-3 tolerance. At 0.04, maximum score difference 7.5e-3 and minimum box IoU 0.989, and two photos differed by one or two detections near the cut. Median CPU time 0.14 s per photo.
- **Result: qualified parity.** Kept detections matched, but the score tolerance set beforehand (1e-3) was not met and was waived.
- **Caveats:** parity was first checked at 0.48; a re-run at this model's counting threshold of 0.50 (2026-10-18) also found kept detections and classes identical, with scores differing by up to 2.95e-3 on 2 of the 10 photos. The owner waived the 1e-3 score tolerance for this teaching demo (dated in `docs/evaluation-record.md`), and the manifest's `notes` field records it; 10 photos only; one laptop; no phone measured

## Citation

Dataset: Deleña, R.; Balleras, G.; Dequiña, B. J.; Jumawan, R.; Flores, C. *Annotated light-trap rice pest image dataset with detector-derived region-of-interest crops for species-sex recognition of rice black bug and white stemborer.* Version 1. Zenodo. [doi:10.5281/zenodo.20066074](https://doi.org/10.5281/zenodo.20066074). Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Upstream model: Peng et al. *D-FINE: Redefine Regression Task in DETRs as Fine-grained Distribution Refinement.* [arXiv:2410.13842](https://arxiv.org/abs/2410.13842). Weights: [`ustc-community/dfine-large-coco`](https://huggingface.co/ustc-community/dfine-large-coco/tree/aa8f8211545e4cff5adf52ea512f9ac74a9824ec), Apache-2.0.

Repository code is licensed Apache-2.0 (`LICENSE`); third-party notices are in `NOTICE`.
