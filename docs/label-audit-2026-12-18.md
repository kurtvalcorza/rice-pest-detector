# Label audit, split v1 validation and test (2026-12-18)

Stage 2 of the MLOps workflow (the label-audit method): a ranked list of labels the three published models disagree with, for a pest expert to adjudicate. **Nothing here is a confirmed label error.** A suspect is a place where the models and the label disagree; only the expert's decision turns it into an error or clears it. No label, annotation or manifest was changed.

The ranked list is `docs/label-audit/suspects-v1-2026-12-18.csv`: the 883 validation rows of the 1,896 suspects. The 1,013 test-split rows are kept out of this public copy (owner, 2026-12-19), so that the models' photo-by-photo behaviour on the test split is not published; the expert receives the full list. Totals below cover both splits. No detection or counting score was computed on either split: the test images were used only to find disagreements, never to score a model, and r50-v5's single pre-registered test look stays the one recorded in `docs/evaluation-record.md` ("Test look (rule C)").

## Data

- **Split:** split v1, `notebooks/split-v1/data/split_manifest.json` at commit `f54932e` (file SHA-256 `87e8536e…`; JSON digest by the `train.py` `_sha256_json` rule `d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061`, the digest the published models were trained against). Records with `split` val (253) and test (252): 505 images, 6,233 labelled boxes.
- **Images:** the dataset archive `datasets.zip` from Zenodo (doi 10.5281/zenodo.20066074, CC BY 4.0), MD5 `24960c245a3a21b63be95314cc7467da`, 1,005,857,218 bytes. Each image was read at the record's `archive_member`.
- **Models:** the three published ONNX files, each checked against its `models/*.manifest.json` SHA-256 before use: r50-v5 (`dc3927ae…`, input 640, threshold 0.48), RF-DETR-M (`07161f11…`, input 576, threshold 0.48), D-FINE-L (`3cf578df…`, input 640, threshold 0.50). All three were trained on split v1 train, so predictions on val and test are on images they did not train on (the label-audit method's "only a trained model" route; no grouped cross-validation exists).

## Labels the evaluation depends on

| Label | Source | Independent check used here |
| :--- | :--- | :--- |
| Box class (RBB/WSB × female/male) | the published YOLO labels, converted by `manifest.py` | the three models (this audit) |
| Box position | the same labels | the three models; `labels.validate_boxes` |
| `family`, `group` | file name stem and dHash grouping (`docs/evaluation-record.md`, "Data preparation") | duplicate SHA-256 across splits; groups spanning splits |
| `split` | the seeded split rule | the same two checks |

No box was labelled twice, so the method's chance-corrected agreement step has no input: that is a gap, recorded, not a result.

## Data checks

Script `check_data.py` (kept outside the repository with the run), exit 0:

| Check | Result |
| :--- | :--- |
| Image SHA-256 equals the manifest's `sha256` | 505 of 505 (0 mismatched, 0 missing) |
| Byte count equals the manifest's `bytes` | 505 of 505 |
| Size (raw and EXIF-transposed) equals the manifest's `width`, `height` | 505 of 505 |
| Greyscale images (`manifest._is_grey`, `src/rice_pest_detector/manifest.py:35`) | 0 |
| Box errors (`labels.validate_boxes`, `src/rice_pest_detector/labels.py:40`) | 0 |
| SHA-256 shared between splits (all 5,453 records) | 0 |
| `group` values present in more than one split | 0 |
| Images with no labelled box | 0 |

Labelled boxes, val + test: RBB_FEMALE 1,579; RBB_MALE 1,047; WSB_FEMALE 2,102; WSB_MALE 1,505. Units: 239 val groups and 239 test groups (478).

## Method

The rule below was written down before any model ran on these images (`RULE-preregistered.md` with the run).

1. **Inference** with the repository's contract: `preprocess` (`src/rice_pest_detector/infer.py:21`) at each model's `input_size`, ONNX Runtime 1.28.0 on CPU, then `postprocess` (`src/rice_pest_detector/infer.py:29`) with `width`, `height` from `ImageOps.exif_transpose(img).size`. Every output had shape (1, 300, 4) for `logits` and `pred_boxes`. Predictions were kept down to a floor score of **0.10**.
2. **Matching** follows `metrics.confusion` (`src/rice_pest_detector/metrics.py:70`), with its IoU from `metrics._box_iou` (`metrics.py:62`): predictions in descending score order each take the unmatched label with the highest IoU, a match needs IoU ≥ 0.5, and matching ignores class.
3. **Three kinds of disagreement**, per model and image:
   - `missed_label`: a confident prediction (score ≥ the model's threshold) that matches no label. Possibly an insect nobody labelled.
   - `spurious_label`: a label that no prediction scoring ≥ 0.10 matches. Possibly a box on something that is not a target insect, or a badly placed box.
   - `wrong_class`: a label matched by a confident prediction of another class. Possibly the wrong sex or species.
4. **Merging the models.** `spurious_label` and `wrong_class` rows are keyed by the label, so agreement means the same label was flagged. `missed_label` predictions from different models are merged when their boxes overlap at IoU ≥ 0.5 (highest score first, at most one per model); the row keeps the highest-scoring box and class.
5. **Ranking:** number of models agreeing, then confidence. For `missed_label` and `wrong_class` the confidence is the highest model score. For `spurious_label` the `max_score` column is the highest score of any prediction (≥ 0.10) overlapping the label at all, and a lower value ranks higher: 0.000 means no model placed anything on it.
6. **Unit:** the split's `group` field (dHash families the split assigned whole). In val and test no group contributes more than one flagged image, so here unit and image coincide.

## Results

### Suspects by kind and agreement

All 1,896 suspects, validation and test:

| Kind | 3 of 3 | 2 of 3 | 1 of 3 | Total |
| :--- | ---: | ---: | ---: | ---: |
| missed_label | 411 | 169 | 346 | 926 |
| spurious_label | 58 | 54 | 123 | 235 |
| wrong_class | 186 | 164 | 385 | 735 |
| all | 655 | 387 | 854 | 1896 |

Rows each model contributes to (a merged row counts once for each model in it):

| Model | missed_label | spurious_label | wrong_class |
| :--- | ---: | ---: | ---: |
| d-fine-l | 683 | 102 | 455 |
| r50-v5 | 649 | 117 | 364 |
| rf-detr-m | 585 | 186 | 452 |

Units (split-v1 `group`) with at least one suspect agreed by >= 2 models: 238 of 478.

### By class and split (agreed by at least 2 of 3)

For `missed_label` the class is the predicted one; for the other two kinds it is the labelled one.

| Kind | Split | RBB_FEMALE | RBB_MALE | WSB_FEMALE | WSB_MALE |
| :--- | :--- | ---: | ---: | ---: | ---: |
| missed_label | val | 39 | 18 | 153 | 47 |
| missed_label | test | 51 | 64 | 155 | 53 |
| spurious_label | val | 3 | 2 | 55 | 9 |
| spurious_label | test | 6 | 1 | 29 | 7 |
| wrong_class | val | 26 | 73 | 16 | 38 |
| wrong_class | test | 39 | 92 | 22 | 44 |

`wrong_class` labels agreed by at least 2 of 3, labelled against predicted class:

| Labelled class | Predicted class(es) | Labels (>= 2 of 3) |
| :--- | :--- | ---: |
| RBB_FEMALE | RBB_MALE | 63 |
| RBB_FEMALE | WSB_FEMALE | 2 |
| RBB_MALE | RBB_FEMALE | 163 |
| RBB_MALE | WSB_FEMALE | 1 |
| RBB_MALE | WSB_MALE | 1 |
| WSB_FEMALE | RBB_FEMALE | 3 |
| WSB_FEMALE | RBB_FEMALE, RBB_MALE | 2 |
| WSB_FEMALE | RBB_MALE | 1 |
| WSB_FEMALE | WSB_MALE | 32 |
| WSB_MALE | RBB_MALE | 1 |
| WSB_MALE | WSB_FEMALE | 81 |

339 of the 350 are sex swaps within a species; 11 cross species (`describe.py`). The app reports species only, so a sex label error would not change what the app shows, but it does change the sex-class results in the evaluation record.

### Model-disagreement rates per class

Flagged = agreed by at least 2 of 3 models; denominator = labelled boxes of that class in val + test. Wilson intervals treat boxes as independent; the group bootstrap (2,000 resamples of the 478 groups, seed 0) does not, and is the one to read. **These are rates at which the models disagree with the labels, not label-error rates.** The expert's adjudication gives the share of suspects that are real errors (the audit's precision); only rate × precision estimates the error rate.

| Kind | Class | Flagged (>= 2 of 3) | Labelled boxes | Rate | Wilson 95% | Group bootstrap 95% |
| :--- | :--- | ---: | ---: | ---: | :--- | :--- |
| spurious_label | RBB_FEMALE | 9 | 1579 | 0.57% | 0.30% to 1.08% | 0.26% to 0.92% |
| spurious_label | RBB_MALE | 3 | 1047 | 0.29% | 0.10% to 0.84% | 0.00% to 0.67% |
| spurious_label | WSB_FEMALE | 84 | 2102 | 4.00% | 3.24% to 4.92% | 1.43% to 7.46% |
| spurious_label | WSB_MALE | 16 | 1505 | 1.06% | 0.66% to 1.72% | 0.53% to 1.75% |
| wrong_class | RBB_FEMALE | 65 | 1579 | 4.12% | 3.24% to 5.21% | 2.80% to 5.74% |
| wrong_class | RBB_MALE | 165 | 1047 | 15.76% | 13.68% to 18.09% | 10.66% to 23.42% |
| wrong_class | WSB_FEMALE | 38 | 2102 | 1.81% | 1.32% to 2.47% | 1.11% to 2.65% |
| wrong_class | WSB_MALE | 82 | 1505 | 5.45% | 4.41% to 6.71% | 3.67% to 7.89% |
| missed_label | RBB_FEMALE | 90 | 1579 | 5.70% | 4.66% to 6.95% | 3.79% to 7.84% |
| missed_label | RBB_MALE | 82 | 1047 | 7.83% | 6.35% to 9.62% | 4.39% to 11.63% |
| missed_label | WSB_FEMALE | 308 | 2102 | 14.65% | 13.21% to 16.23% | 10.23% to 19.84% |
| missed_label | WSB_MALE | 100 | 1505 | 6.64% | 5.49% to 8.02% | 5.27% to 8.19% |

For `missed_label` the rate is missed predictions of that class per labelled box of that class, a ratio rather than a share.

### Top units

Validation units ranked by suspects all three models agree on (agreed by at least 2 of 3 in the kind columns; `describe.py`). Test units are left out, as in the CSV:

| Unit (group) | Split | File | Suspects agreed by 3 | missed_label | spurious_label | wrong_class |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| grp00447 | val | `IMG_0945_JPG.rf.688db5aef4d17c7e73dde833cdb48958.jpg` | 27 | 35 | 0 | 0 |
| grp00102 | val | `6095710224539913513_jpg.rf.12fb87e7176497108d8b3771bae62497.jpg` | 23 | 2 | 32 | 0 |
| grp00425 | val | `IMG_0893_JPG.rf.7e1f318cdef91923649a9e47f86c1801.jpg` | 14 | 14 | 0 | 0 |
| grp00430 | val | `IMG_0898_JPG.rf.0f543fae6a34dcdc9affe9b000756785.jpg` | 14 | 14 | 0 | 0 |
| grp00268 | val | `6273997143085354545_jpg.rf.362e92f9944f74f8307997a144b5370c.jpg` | 13 | 10 | 0 | 5 |
| grp00163 | val | `6100321344378571885_jpg.rf.0bf451127cb4e19b60a5a62eb2080963.jpg` | 12 | 0 | 9 | 7 |
| grp00436 | val | `IMG_0904_JPG.rf.4203dfea0a7c8f80cf7c6bf61c351a63.jpg` | 8 | 10 | 0 | 0 |
| grp00000 | val | `20251107_142740_jpg.rf.08e47993e5fcad35a6f6c1edb4dd3c2b.jpg` | 7 | 4 | 1 | 8 |
| grp00286 | val | `6273997143085354564_jpg.rf.2cacdc826d1e37b9e2c1d30bb725e5e6.jpg` | 7 | 7 | 0 | 5 |
| grp00563 | val | `IMG_1154_JPG.rf.b448b4ccba08ee11cf5b193d70dae6d6.jpg` | 7 | 8 | 0 | 0 |

Why these stand out:

- **Whole images with many unlabelled insects** (grp00447, grp00430, grp00425): at least two models place confident boxes (highest scores 0.51 to 0.87 across these three) where no label is. Either the labelling of these images stopped short, or the models find something the labellers deliberately left out; the expert decides which.
- **Whole images whose boxes the models do not see** (grp00102: 32 `spurious_label`): for 9 of the 32, no model placed any prediction scoring 0.10 or more on the box at all (`max_score` 0.000). The boxes may mark something other than a target insect, or be offset from it.

### Edge-of-image predictions

217 of the 580 `missed_label` rows agreed by at least 2 of 3 have a box within 2 px of an image edge (0 or 638 px; `describe.py`), against 11 of 112 `spurious_label` and 10 of 350 `wrong_class`. Many are probably insects cut off by the image border that the labelling convention left unlabelled (inferred, not checked). The expert should decide the convention once rather than box by box.

## Limits

- **No adjudication yet.** Every number above is model–label disagreement. The audit's precision is unknown until the expert has judged the suspects.
- **The three models are not independent witnesses.** All three were trained on the same split v1 train images and labels, so a labelling habit they learnt (for example, leaving edge insects unlabelled, or a sexing convention) is shared: agreement between them is weaker evidence than three separate labellers would be, and errors they all learnt are invisible here.
- **Out-of-sample but not cross-validated.** Val and test were not trained on, but val chose each model's threshold and checkpoint. There is no grouped cross-validation over train, so the train split (4,948 images) is not audited.
- **Thresholds and floor shape the counts.** Confident means the model's own counting threshold; the 0.10 floor for `spurious_label` was chosen for this audit. Other values give other counts.
- **Scores can sway the adjudication.** The CSV holds `max_score` for ranking; the pack sent to the expert should drop it.
- **Box coordinates** are in pixels of the EXIF-transposed image (as `postprocess` returns them), not clipped; a `missed_label` row's box is the highest-scoring model's box.

## Reproducing

Run on Windows 11, Python 3.12.10, CPU, numpy 2.5.4, Pillow 13.0.0, onnxruntime 1.28.0, with scripts `check_data.py`, `run_inference.py`, `analyse.py`, `recount.py` and `describe.py` kept with the run outside the repository. `recount.py` rebuilds every table in "Suspects by kind and agreement", "By class and split" and "Model-disagreement rates per class" from the full CSV (validation and test) and the split manifest, and exits 1 if any of its lines is missing from this file. The public CSV holds only the validation rows, so the totals cannot be rebuilt from it.
