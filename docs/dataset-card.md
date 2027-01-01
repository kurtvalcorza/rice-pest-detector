# Dataset card: rice-pest light-trap split

Spec: dataset-card SPEC.md 0.2. Fill every MUST section; write "none known" rather than leaving one empty.

This card describes the split manifest and labels in `data/`, which this repository derives from an open Zenodo dataset. It holds aggregates only: the per-image facts are in `data/split_manifest.json`, and the images themselves are not in this repository. Every figure below was computed from the committed files in `data/` on 2026-12-18 (commit `f54932e`) unless another source is named.

## Identity and version (DC1)

| Field | Value |
| :-- | :-- |
| Dataset id | `rice-pest-detector/data` (the split manifest, COCO labels and exclusions in `data/`) |
| Version | 2.0.3: split version 2 (`"split_version": 2` in `data/split_manifest.json`), described by this card's 2026-12-22 edition. MAJOR.MINOR.PATCH labels were first assigned in the 2026-12-19 edition; DC12 maps both split versions |
| Content hash | `manifest_sha256` = `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996` |
| Hash recipe | Computed by the project's code, `_sha256_json` in `src/rice_pest_detector/train.py`, described below under "What the hash covers". In the terms of the spec: the input is the whole parsed `split_manifest.json` (images are not hashed directly; each image's own SHA-256 is a field of its entry); key order is sorted at every level by `json.dumps(..., sort_keys=True)` with Python's default separators and `ensure_ascii`, and the `images` list keeps the file's order; paths are relative to the archive's `datasets/` folder with forward slashes, and no Unicode normal form is applied (every path is ASCII); the serialised text is encoded as UTF-8 and hashed with SHA-256 |
| Built by (command) | `python -m rice_pest_detector.manifest --dataset-root <extracted Zenodo archive>/datasets --out data` (Pillow 13.0.0, numpy 2.5.4) |
| Code commit | `81fc06a` ("Split v2: keep capture sessions in one split") |
| Build date | 2026-12-02 |
| Seed | `20261013` (`"seed"` in `data/split_manifest.json`) |

**What the hash covers.** `manifest_sha256` is the value `train.py` computes and stores: `_sha256_json(manifest)`, the SHA-256 of `json.dumps(manifest, sort_keys=True)` over the parsed `split_manifest.json` (`src/rice_pest_detector/train.py`, `_sha256_json`, used by `experiment_id` and `evaluation_id`). Each image record carries its file's SHA-256, its family, session, group and split, and its boxes, so changing one image, one box or one split assignment changes the hash. It is the hash a training run's experiment fingerprint and a cached test result are bound to; cite this one.

It is not the SHA-256 of the file's bytes. The file's own SHA-256 is `c890737e260ad22f2ad96d6050273a7708e2c55b315a567d0650f391b1947cb3` (9,040,175 bytes), the value "Split v2" in `docs/evaluation-record.md` quotes. Reformatting the JSON would change the file hash and leave `manifest_sha256` unchanged.

To recompute it from the repository root:

```bash
python -c "import json,sys; sys.path.insert(0,'src'); from rice_pest_detector.train import _sha256_json; print(_sha256_json(json.load(open('data/split_manifest.json',encoding='utf-8'))))"
```

## Provenance and terms (DC2)

- Owner and collector: the dataset's creators, cited as the dataset asks (from `data/README.md`): Deleña, R.; Balleras, G.; Dequiña, B. J.; Jumawan, R.; Flores, C. *Annotated light-trap rice pest image dataset with detector-derived region-of-interest crops for species-sex recognition of rice black bug and white stemborer.* Version 1. Zenodo. [doi:10.5281/zenodo.20066074](https://doi.org/10.5281/zenodo.20066074). This repository did not collect any image.
- Motivation: the dataset's title states its purpose, species-sex recognition of rice black bug and white stemborer from light-trap images; who made it is in the citation above. Nothing more is documented. This repository uses it to teach and demonstrate a pest-counting detector (DC9).
- Funder: none known. The dataset record names no funder, and this repository has none to record.
- Personal or sensitive data: not applicable. The images are photos of light-trap trays holding insects, and the filenames carry camera sequence numbers, numeric ids or capture times, not names or places. This repository has not looked at every image; the test images are never opened outside a test look (DC6).
- Collection dates: not documented by the dataset; its capture metadata is blank (README, "Dataset", caveats). Only 105 of the 1,684 families carry a capture timestamp in their filename, and those fall on two days, 2025-11-07 (53 families) and 2026-01-10 (52). The other families carry a camera sequence number (1,331), a 19-digit sequential id (244) or no order at all (4), none of which gives a date.
- Licence or agreement: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- What it allows: anyone may copy, redistribute and adapt the material for any purpose, including commercially. The conditions are attribution (credit the creators, link the licence, and say what was changed) and no added restrictions on what the licence permits. This repository's changes are listed in `data/README.md`. There is no agreement beyond the licence, and nothing limits where the derived labels or aggregates may be stored.
- Where it lives: a public Zenodo record (archive `datasets.zip`, 1,005,857,218 bytes, SHA-256 `f4a0409977e0615e34f3cf2b936a5ca9dd3a91b153d239e314334ea40c2537f7`, as pinned in `src/rice_pest_detector/fetch.py`). This public repository holds only the derived manifest, labels and exclusions. **No images are in this repository**; the notebooks download the archive and check every image against the manifest's SHA-256.
- Access rules for agents: do not commit images or archive contents to this repository. Do not evaluate any model on the split v2 test images outside a pre-registered test look (DC6).

## Collection protocol (DC3)

The dataset does not document the camera, lens, lighting, trap design or capture procedure (`docs/model-cards/r50-v5.md`, "Instrumentation"). What the files themselves show:

- The photos are of light-trap trays holding rice black bug and white stemborer; trays hold up to 106 insects (the most boxes on one image in the manifest).
- Every one of the 5,437 manifest images is 640 × 640 pixels: the images were stretched to that size before release (README, "Dataset", caveats).
- The dataset ships several augmented variants of each photo (a family). In training, families hold 1 to 10 variants.
- Filenames follow three naming series (camera sequence numbers, 19-digit sequential ids, date-time stamps). That several devices or exports were used is inferred from the naming, not documented.

Varied without being recorded: device, capture settings, lighting, location, trap, date for most families, and who captured.

## Units and counts (DC4)

- Independent unit: the **split group**, `group` in the manifest. A group is a set of families (one original photo and its augmented variants) merged when their representatives are near-duplicates (dHash distance ≤ 1) or when they come from one capture session (consecutive camera numbers or ids, or timestamps up to 60 s apart). Splits are assigned per group, so intervals and bootstraps that treat images or families as independent overstate the sample size.
- Minimum units per class: none enforced. The split stratifies groups by species composition (RBB only, WSB only, mixed), not by class, and sets no minimum.
- Classes dropped: none. All four classes, `RBB_FEMALE`, `RBB_MALE`, `WSB_FEMALE` and `WSB_MALE`, are present in every split.

Totals per split:

| Split | Groups | Sessions | Families | Images | Boxes |
| :-- | --: | --: | --: | --: | --: |
| train | 49 | 97 | 1,179 | 4,932 | 56,042 |
| val | 45 | 45 | 253 | 253 | 3,792 |
| test | 44 | 45 | 252 | 252 | 4,184 |
| **total** | **138** | **187** | **1,684** | **5,437** | **64,018** |

Per class and split. Units are groups that contain at least one box of the class, and files are images that do; one group or image can hold several classes, so these columns do not add up to the totals above. Boxes do: each split's four classes sum to its box total.

| Class | Split | Units (groups) | Families | Files (images) | Boxes |
| :-- | :-- | --: | --: | --: | --: |
| RBB_FEMALE | train | 29 | 674 | 2,798 | 8,675 |
| RBB_FEMALE | val | 25 | 155 | 155 | 1,232 |
| RBB_FEMALE | test | 20 | 136 | 136 | 2,007 |
| RBB_MALE | train | 31 | 489 | 2,063 | 12,784 |
| RBB_MALE | val | 25 | 122 | 122 | 399 |
| RBB_MALE | test | 29 | 105 | 105 | 232 |
| WSB_FEMALE | train | 34 | 351 | 1,509 | 19,773 |
| WSB_FEMALE | val | 22 | 116 | 116 | 1,723 |
| WSB_FEMALE | test | 22 | 91 | 91 | 959 |
| WSB_MALE | train | 34 | 387 | 1,698 | 14,810 |
| WSB_MALE | val | 19 | 89 | 89 | 438 |
| WSB_MALE | test | 21 | 92 | 92 | 986 |

Group sizes run from 1 family (35 groups) to 608 families. Groups by species stratum (train / val / test): RBB only 10 / 21 / 20, WSB only 13 / 9 / 9, mixed 26 / 15 / 15. The COCO files `data/annotations_{train,val,test}.json` list exactly the manifest's images per split, with the same boxes per class.

## Labels (DC5)

- Label source: the dataset's own YOLO labels, as published on Zenodo, one class per box (species and sex). The dataset does not document who drew them or how, and the annotations are not documented as human-verified (README, "Dataset", caveats). This repository assigned no label itself.
- Adjudication: none known. The repository records no disagreement or adjudication.
- Annotations per item: not documented by the dataset. Each box carries one class label; how many people or passes produced it is not recorded, for any split.
- Annotator expertise: not documented.
- Machine-annotation tools: not documented for the labels this repository uses. The dataset's title names detector-derived region-of-interest crops, a separate part of the release that this repository does not use; whether a model proposed any of the detection labels is not stated. This repository's own tools assigned no label.
- Conversions, not relabels: 652 label files contained polygon rows, and each polygon was converted to its axis-aligned bounding box (`src/rice_pest_detector/labels.py`, `parse_labels`; counted in `data/README.md`). YOLO labels were converted to COCO JSON. Neither changes a class.

| Date | Change | Units affected | Why |
| :-- | :-- | --: | :-- |
| none known | No relabel is recorded in this repository. | 0 | |

## Splits and leakage guards (DC6)

- **Assignment.** Families come from the Roboflow export filenames (`families.py`). One representative per family is hashed with dHash, and families within distance 1 are merged (`DEDUP_MAX_DISTANCE = 1` in `manifest.py`; the threshold choice is in `docs/evaluation-record.md`, "Near-duplicate threshold"). Families in one capture session are merged too (`sessions.py`: `MAX_SEQUENCE_GAP = 1`, `MAX_SECONDS_GAP = 60`; families whose names carry no order stand alone). The merged groups are shuffled with seed `20261013`, taken largest first, and each goes to the split furthest below 70 / 15 / 15 of its species stratum's families (`split.py`, `split_groups_by_size`). The dataset's published train/valid/test split is not kept: 126 images published as test and 121 published as valid are in this training split.
- **One image per family in validation and test.** Training keeps every variant; validation and test keep one, the published valid/test original if there is one, else the first colour variant (`split.py`, `select_eval_variant`). Validation: 40 published originals and 213 first-colour; test: 50 and 202.
- **Checks.** `tests/test_committed_split.py` checks the committed files: no family, group, photo, burst or consecutive-shot pair in two splits (the consecutive-shot check reads filenames directly, independently of `sessions.py`), split sizes and seed as recorded, one image per family in validation and test, and annotation files listing exactly the manifest's images. Computed for this card: 0 families, 0 sessions and 0 groups appear in more than one split.
- **Temporal ordering.** Yes, some training units were collected after some test units. Of the 105 families with a capture date in their name, 22 training families are dated 2026-01-10, later than the 7 test families dated 2025-11-07 (computed for this card from `data/split_manifest.json`). There is no date cut-off between splits: the split guards against neighbouring shots by grouping capture sessions instead (above). For the other 1,579 families dates are not recorded, so their order is unknown.
- **Looser near-duplicates remain.** `tools/nn_leakage_check.py` finds 27 validation and 34 test families within dHash distance 2 of a training family (`docs/evaluation-record.md`, "Split v2").
- **Locked test split.** Nine models were trained on split v2 and judged on its validation photos, three seeds for each recipe: r50-v5 and RF-DETR-M on 2026-12-31, and YOLOX-L on 2027-01-01. Its test split is unseen, and how many looks it allows is for the next pre-registration to fix (`docs/evaluation-record.md`, "Split v2", "What this changes"). In code, `evaluation_id` and `check_cached_test` (`train.py`) bind a cached test result to the weights, `manifest_sha256`, the annotations, the threshold and the evaluator version, and refuse a cached result made under a different setup. Nothing in `manifest.py` refuses a rebuild that moves a test group into training; such a rebuild changes `manifest_sha256`, which is how it would show.

## Known confounds (DC7)

| Variable | Recorded? | Measured link to label | Where measured | Shortcut test |
| :-- | :-- | :-- | :-- | :-- |
| Capture session | Derived from filenames (`session`) | Sex is strongly tied to session. Of the 163 session-and-species cells with at least 20 boxes, the majority sex holds a median 78% of boxes, and at least 95% in 70 cells (overall, female 54% of boxes). Split by group, so sessions do not cross splits; the per-split class counts in DC4 move with it (RBB male: 399 boxes in validation, 232 in test). | Computed for this card from `data/split_manifest.json`; split effect in `docs/evaluation-record.md`, "Split v2" | Partial: sessions are held out (split by group), so validation and test sessions are unseen, which breaks the session-to-sex link at evaluation. No session-only baseline has been run. |
| Consecutive shots of one tray | Derived from filenames | Under split v1, 701 pairs of photos taken one after another (568 by camera number, 93 by 19-digit ID, 40 by timestamp at most 60 s apart, one burst among them) straddled splits; 0 under v2. | `docs/evaluation-record.md`, "Split v2"; `tests/test_committed_split.py` | Not a label confound; guarded by the split (0 straddling pairs). |
| Near-duplicate background | dHash of representatives | 27 validation and 34 test families within distance 2 of a training family; the inspected close pairs (split v1) were different insects on a shared plain background. | `docs/evaluation-record.md`, "Cross-split nearest-neighbour check" and "Split v2" | None run. A background-only baseline has not been tried. |
| Species composition | Yes (strata) | Controlled: groups are split within RBB-only, WSB-only and mixed strata (counts in DC4). | `src/rice_pest_detector/split.py` | Not needed: controlled by stratified splitting. |
| Insects per image | Yes (boxes) | Validation 70 of 253 and test 90 of 252 images hold one insect; count accuracy pooled over images overstates skill on crowded trays. | Computed for this card; `docs/evaluation-record.md`, "Reporting note for later gates" | None run; the evaluation record asks for per-crowding reporting in later gates. |
| Device, camera, lighting | No | Not measured. Three filename series suggest more than one source (inferred). | none | None: not recorded. |
| Location, trap, date | No (blank metadata) | Not measured; dates exist for 105 families only. | none | None: not recorded. |
| Annotator | No | Not measured. | none | None: not recorded. |

## Gaps and known errors (DC8)

- **Not covered:** pest-free images (0 of 5,437 images have no box); species other than rice black bug and white stemborer; other trap designs, cameras, crops or regions; phone photos taken in the field.
- **Image preparation:** every image was stretched to 640 × 640 before release, so the aspect ratio of the original photos is lost.
- **Never evaluated:** one group of 608 families (36.1% of families) is in training as a whole, because dHash links chain 49 sessions into it; those trays are never validated or tested (`docs/evaluation-record.md`, "Split v2").
- **Excluded:** 1 family, for a missing label file; the family and reason are listed in `data/exclusions.json`. No family was excluded for a malformed row or an invalid box.
- **Label quality:** not audited by this repository; the annotations are not documented as human-verified.
- **Session rule limits:** 4 families carry no capture order in their names and stand alone; consecutive shots across a gap wider than the rule are not joined.
- **Earlier models:** every published model (r50-v5, RF-DETR-M, D-FINE-L) was trained and judged on split v1, whose validation and test figures are within-session results. None can be scored on split v2. The r50-v5 and RF-DETR-M recipes were trained again on it (`docs/evaluation-record.md`, "Split v2 results"), and YOLOX-L was trained on it only ("YOLOX-L results").
- **Open build warnings:** none known beyond the exclusion above.

## Intended use (DC9)

In scope: training and evaluating this repository's teaching and demonstration detector, and research comparison of detectors on this family-grouped split, with attribution under CC BY 4.0 (README, model cards).

Out of scope (README, "Out of scope"): agronomic or pest-management decisions; use by farmers or as a field tool; official or institutional use; species other than the two above; images from other trap designs, crops or regions, or from cameras other than a phone's (phone photos taken in the field are an intended input of the models since 2026-12-22, but this dataset holds none and nothing has measured them); reporting by sex; counts on crowded trays without review.

## Derived datasets (DC10)

All are written by the same `manifest.py` command as the manifest and are pinned by its hash; their file SHA-256 values are listed so a copy can be checked.

| Name | Content hash | Command |
| :-- | :-- | :-- |
| `data/annotations_train.json` (COCO) | file SHA-256 `4643fef5471ff025dc71c4ca0d189591986584b8a5d4172279491b82e2f0d683` | `python -m rice_pest_detector.manifest` (DC1) |
| `data/annotations_val.json` (COCO) | file SHA-256 `d7902ec8f00de35978e816fe03d132a283260a2e513a578442b741c13e3c4929` | same |
| `data/annotations_test.json` (COCO) | file SHA-256 `4cc233959133770414aae65d32ae69204260a96c0094d6f638314886e4a3ff8a` | same |
| `data/exclusions.json` | file SHA-256 `43bd5c510543a149a5da078e8b3a2f64d2519507b94d8b58bedc4a8231adcb3d` | same |

Their terms are the parent's (CC BY 4.0), so none needs its own card.

## Links (DC11)

- **Model manifests:** none of `models/*.manifest.json` cites a data hash; their fields have no place for one.
- **Model cards:** `docs/model-cards/*.md` name `data/split_manifest.json` by path, not by hash. The published models were trained on split v1 (`manifest_sha256` `d505f2d6…`, DC12), not on this version.
- **Evaluation record:** the r50-v5 test look is bound to manifest `d505f2d6…`, split v1 (`docs/evaluation-record.md`, "Test look (rule C)"). "Split v2" quotes this version's file SHA-256, `c890737e…`.
- **Run configs:** every training run's experiment fingerprint stores `manifest_sha256` (`train.py`, `experiment_id`); the run directories are not tracked in this repository.
- **Model-dependabot manifest:** none in this repository.

## Change log (DC12)

- Maintainer: the repository owner, through this repository's issues. The images and their labels are maintained by the dataset's creators on Zenodo.
- Erratum policy: an error found in a released version gets a dated line in the table below, saying what is wrong and the version that fixes it, or "no fix yet".
- Deprecation policy: a version that stops being recommended is marked deprecated in the table with the date and reason. It stays listed, and documents that cite it keep its hash.

| Date | Version | Content hash | Change |
| :-- | :-- | :-- | :-- |
| 2026-10-13 | 1.0.0 (split v1) | `d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061` | First split: families merged by dHash (distance ≤ 1), 70 / 15 / 15 by groups; 4,948 / 253 / 252 images. Frozen in `notebooks/split-v1/data/` (file SHA-256 `87e8536e…`); all published models trained on it. Deprecated for new evaluations on 2026-12-02: 701 pairs of photos taken one after another (568 by camera number, 93 by 19-digit ID, 40 by timestamp at most 60 s apart, one burst among them) straddled its splits (DC7). Kept frozen because the published models cite it. |
| 2026-12-02 | 2.0.0 (split v2) | `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996` | Capture sessions merged into groups, groups balanced by families; 4,932 / 253 / 252 images. Same seed, same exclusion. MAJOR: units moved between splits, so results are not comparable with 1.0.0. |
| 2026-12-19 | 2.0.1 | `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996` | Card brought to dataset-card spec 0.2: version labels, hash recipe, motivation, sensitive data, annotation fields, temporal ordering, shortcut tests, maintenance. No file, label or split changed: a PATCH, and the content hash is unchanged. |
| 2026-12-22 | 2.0.2 | `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996` | Erratum, fixed in this version: editions up to 2.0.1 gave 568 straddling pairs for split v1. That counted camera numbers only; with 19-digit IDs and timestamps it is 701. No file, label or split changed: a PATCH, and the content hash is unchanged. |
| 2026-12-22 | 2.0.3 | `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996` | DC9 follows the owner's scope decision of the same day: field phone photos are an intended input of the models, not tested. This dataset holds none. No file, label or split changed: a PATCH, and the content hash is unchanged. |
