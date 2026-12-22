# Requirements: rice-pest-detector

Spec: requirements-record SPEC.md 0.1 (agent-workspace `skills/requirements-record`). Drafted by an agent on
2026-12-19 from the README's gate tables, which have held these rules since the first public commit `1febbb9`. This
record restates those gates in a checkable form; it changes no threshold and no result.

## Identity

Project: rice-pest-detector. Record owner (approves changes): Kurt Valcorza. First approved: 2026-12-20 (as drafted on
2026-12-19).

## Users and use

Participants in the *Coding with AI Agents* workshop and other learners, studying how a detector is specified,
trained, evaluated, calibrated and put behind an app ([model card](model-cards/r50-v5.md), "Primary Intended Users").
Settings: teaching, self-study and research, on a laptop with ONNX Runtime or in the demonstration Android app. No
real pest-management decision rests on the model.

Inputs: photos of light-trap trays, including phone photos taken in the field. No result covers field phone photos yet;
the `field-validation` gate is where they would be measured.

## Out of scope

As the README warning and the model card's "Out-of-scope use cases" state: any pest-management or spraying decision;
field pest surveillance or alerts; use by farmers; species other than rice black bug and white stemborer; reporting by
sex; tasks other than box detection; photos from other trap designs or crops, or from cameras other than a phone's.

## Gates

```toml gates
# Model quality gates: README "Model quality gates", from specs/001-model-training SC-002 to SC-006.
[[gate]]
id = "species-map50-test"
metric = "species-grouped mAP50"
op = ">="
threshold = 0.80
split = "test"
unit = "image"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "count-accuracy-test"
metric = "count accuracy at the validation-chosen threshold (share of images with correct species counts)"
op = ">="
threshold = 0.80
split = "test"
unit = "image"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

# Sex classes: met, they would allow showing sexes; the app shows species only, so they do not block a release.
[[gate]]
id = "sex-map50-rbb-female-test"
metric = "RBB_FEMALE mAP50"
op = ">="
threshold = 0.70
split = "test"
unit = "image"
basis = "point"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "sex-map50-rbb-male-test"
metric = "RBB_MALE mAP50"
op = ">="
threshold = 0.70
split = "test"
unit = "image"
basis = "point"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "sex-map50-wsb-female-test"
metric = "WSB_FEMALE mAP50"
op = ">="
threshold = 0.70
split = "test"
unit = "image"
basis = "point"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "sex-map50-wsb-male-test"
metric = "WSB_MALE mAP50"
op = ">="
threshold = 0.70
split = "test"
unit = "image"
basis = "point"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

# Ship gates (evaluation record, rule D).
[[gate]]
id = "onnx-size"
metric = "ONNX file size in MB"
op = "<="
threshold = 200
split = "none (a property of the exported file)"
unit = "file"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "parity-iou"
metric = "ONNX vs PyTorch box IoU, minimum over paired kept detections, 10 validation photos"
op = ">="
threshold = 0.99
split = "validation"
unit = "detection"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "parity-score-delta"
metric = "ONNX vs PyTorch score difference, maximum over paired kept detections, 10 validation photos"
op = "<="
threshold = 0.001
split = "validation"
unit = "detection"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "parity-unmatched"
metric = "kept detections with no partner of the same class between ONNX and PyTorch, 10 validation photos"
op = "<="
threshold = 0
split = "validation"
unit = "detection"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "cpu-latency"
metric = "median seconds per photo on the reference laptop CPU, 10 photos"
op = "<="
threshold = 5
split = "validation"
unit = "image"
basis = "point"
blocking = true
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

# Release gates 2, 4, 5, 6 (README "Release gates"): they hold the app at demo status, not the demo release.
[[gate]]
id = "field-validation"
kind = "manual"
description = "Consented phone photos taken in the field, labelled by experts and scored with count_errors"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "wording-review"
kind = "manual"
description = "App text in English, and the Filipino draft by a native speaker, checked so nothing reads as agronomic advice"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "data-protection"
kind = "manual"
description = "Review of the in-app privacy notice and of consent for any photos collected"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }

[[gate]]
id = "phone-latency"
kind = "manual"
description = "A per-photo target on a reference low-end phone, set and then met (proposed: 5 s or less)"
blocking = false
fixed_from = { file = "README.md", commit = "1febbb9", date = 2026-10-18 }
```

## Done

A demo release (the Kaggle model and the app's `model_pin.json` with `"kind": "demo"`) needs every blocking gate
met: species mAP50 and count accuracy on test, ONNX size, the three parity gates and CPU latency, plus the
non-metric conditions of release gate 3 (weights published under Apache-2.0, data under CC BY 4.0 with attribution).
Leaving demo status, so that the app drops its not-validated notice, also needs the four manual gates, which are
non-blocking for a demo release only for that reason. The sex-class gates never block: the app reports species.

## Constraints

Training on a free Colab T4 or Kaggle GPU; ONNX at most 200 MB; inference on a laptop CPU and an Android phone,
offline. Data terms: see the [dataset card](dataset-card.md) (DC2); not restated here.

## Change log

- 2026-12-19: record created from the README gate tables (model quality gates and release gates 2, 4, 5, 6), whose
  rules are unchanged since `1febbb9` (2026-10-18). Release gate 1's wording changed in `3569e21` without changing a
  threshold; it is covered by the metric gates. Look count: by 2026-10-18 the test split had had the looks listed in
  `data/test_looks.json` up to and including r50-v5's rule look that day. Public history starts at the squashed commit
  `1febbb9`, so git cannot show that these rules were written before those looks; the evaluation record dates them to
  the model spec and owner decisions made before the repository existed. A clock of 2026-10-18 for a result read on
  2026-10-18 is the same day, which release-gate 0.4 reports as a warning, not a pass.
- 2026-12-20: approved by the record owner as drafted. No gate changed.
- 2026-12-22: owner decision: phone photos taken in the field are an intended input, not yet tested. They were out of
  scope before ("other cameras"). No gate, threshold or result changed.

## Links

[Evaluation record](evaluation-record.md), [dataset card](dataset-card.md), [decision log](decisions.md), test-look
ledger: `data/test_looks.json`; release records: `releases/`.
