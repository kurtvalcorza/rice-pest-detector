# release.json spec

Version 0.3 (draft, 2026-12-19). Changed from 0.2: RG6 fails a `weights_sha256` that names a checkpoint (safetensors or pickle) when an exported weight ships; RG14 gains `look`, a note when it is absent and a warning when its `split` names no test split; RG15 gains `identity_provider` and refuses a bundle that is a URL, a shipped file, the record, or not JSON with `mediaType`. `release.json` is the record of one released version of one model. It sits next to the files it describes and travels with them to the registry. [scripts/release.py](scripts/release.py) checks it; its docstring lists the same fields by the same numbers.

A fact that does not apply is written as `not_applicable` with a reason, where the item allows it, and nothing else may stand beside it. Anywhere else, a missing or empty fact makes `check` fail, except RG14 and RG15, which are optional. `check` warns in RG6, RG7, RG14 and RG15 only: in RG6, each missing `runtime`, `precision`, `device` or `weights_sha256`; in RG7, a calibration hash that matches no shipped weight, missing calibration evidence, doubts about the calibration errors (an after-fit error not below the before-fit error, and the others listed under "Calibration evidence"), a calibration marked stale; in RG14, a `split` that names no test split and a missing `look`; and, in RG15, a missing `signature`. A warning never changes its exit code. Fields not named here, at the top level or inside any object, also make it fail, so a typo cannot hide a required field.

`check` has two stages. `--stage review` (the default) checks every item except the approval and the registry choice (RG12 target and handle, RG12.1, RG13). `--stage publish` checks those too.

Local paths are relative to the root: `--root DIR`, by default the folder that holds `release.json`. Every pointer names a file: the weights, `dataset.card`, `evidence_pass.path`, `verifier_pass.path`, `model_card`, `calibration.reliability_diagram` and `signature.bundle`. `check` fails on a local path that is absolute (even one inside the root), that leaves the root once resolved (`../x.png`), that does not exist under the root, or that names a directory: a pointed-to file must travel with the release, and an absolute path stops resolving once the folder moves. A file:// URL is a local path and follows the same rules, so it fails as absolute. Any other URL is not checked; `check` prints it as "not checked". `signature.bundle` is the exception: it must be a local path, so a URL there fails (RG15).

## RG1 schema_version

The integer `1`. `true`, `1.0` and `"1"` are refused, and so is any other number.

It stays `1` in spec version 0.3, because every field 0.3 adds (RG14 `look`, RG15 `identity_provider`) is optional: a record written before them still passes, with the warnings.

## RG2 model

`model.id` stays the same across versions; `model.version` names this one. Both are non-empty strings. A model that ships in an app should use the same string the app stores with each scan (for example the `model_version` an export sidecar records).

## RG3 code_commit

The full 40-character commit SHA of the code that trained and exported the weights. A branch name or short SHA is refused: both can move or collide.

## RG4 dataset

`dataset.content_sha256` is the dataset content hash (dataset-card DC1) of the version this model was trained on: in this repository `manifest_sha256`, not the manifest file hash, and not the card's newest version if the data has moved on since. `dataset.card` is the card's path, optional until the project has a card. When the card is on disk, its text must contain `dataset.content_sha256`; a card that names only other versions fails.

## RG4.1 dataset.terms_checked

`true` once someone has read the dataset card's DC2 terms and found that they allow the chosen registry; `false` or `null` otherwise. It is required to be `true` at publish when RG12.1 is `true`.

## RG5 weights

A list of the files that ship. Each entry holds `path` (relative to the root), `sha256`, `format` and `bytes`, and nothing else. The `hash` subcommand fills the last three.

- `format` comes from the file name: `safetensors`, `onnx`, `pickle` (for .pt, .pth, .pkl, .pickle, .bin and .ckpt) or `other`. A recorded format that disagrees with the name fails.
- At least one file must be safetensors or ONNX. A pickle-only set is refused (a pickle file can run code when it loads). A pickle file may ship beside a safe one.
- `check` recomputes each file's SHA-256 and size and fails on any difference.

## RG6 export_parity

How far the exported model's outputs are from the reference it was exported from: `reference` (what it was compared with, e.g. "FP32 PyTorch checkpoint on the golden fixture"), `max_abs_diff` and `tolerance`, both finite, with `max_abs_diff` no larger than `tolerance`. `not_applicable` with a reason is allowed only when no exported weight ships (any format other than `safetensors` and `pickle`: `onnx`, or `other` such as a .tflite file).

Four more fields say what the parity was run on:

- `runtime`: the runtime and its version that ran the export, e.g. `onnxruntime 1.20` or `litert`.
- `precision`: `fp32`, `fp16`, `bf16` or `int8`.
- `device`: where it ran, e.g. `cpu`, a named phone model or a named GPU.
- `weights_sha256`: the SHA-256 of the weight file the parity was run on. It must equal the `sha256` of one of the RG5 weights. When an exported weight ships (any format other than the checkpoint formats `safetensors` and `pickle`: `onnx`, or `other` such as a .tflite file), it must be the `sha256` of an exported weight.

A parity result holds for the model, runtime, precision and device it was measured on. Converted models can be wrong without crashing: in one study, 33% of reported converter failures were semantically incorrect models, and faults follow operator sequences, so another architecture can convert differently (Jajal et al. 2023, arXiv:2303.17708). Deep-learning compilers, which lower a model for a target, have their own bugs, and nearly 20% of 603 studied relate to types (Shen et al. 2021, DOI 10.1145/3468264.3468591). So a parity run on a small model, on FP32 or on a CPU does not stand for the shipped weights at FP16 on a phone.

Each of the four follows the "warn when missing" rule of the calibration evidence in RG7: `check` warns once for each one that is missing, and fails when one that is present is malformed (an empty `runtime` or `device`, a `precision` outside the four values, a `weights_sha256` that is not 64 lowercase hex). A `weights_sha256` that is none of the RG5 weights' `sha256` fails: the parity was run on a file that does not ship. When an exported weight ships, a `weights_sha256` that is the hash of a safetensors or pickle file fails too: that compares the reference with itself, not the export with the reference. It is present but wrong, so it fails rather than warns. A release that ships only checkpoint files may name one of them. `export_parity` is one object, so it names one exported file; when several exports ship (for example an FP32 and an FP16 ONNX), the others carry no parity of their own. A record written before these fields existed still passes, with the warnings. None of them stands beside `not_applicable`.

```json
"export_parity": {"reference": "FP32 PyTorch checkpoint on the golden fixture", "max_abs_diff": 2.1e-4,
  "tolerance": 1e-3, "runtime": "onnxruntime 1.20", "precision": "fp16", "device": "<phone model>",
  "weights_sha256": "<64 hex, the shipped model.onnx>"}
```

## RG7 calibration

One of three forms, and keys of one form beside another fail.

- **Classifier:** `temperature` (finite, > 0), `threshold` (0 to 1) and `checkpoint_sha256`, the SHA-256 of the checkpoint the calibration was fitted on. No `method`.
- **Detector:** `method` `"platt"`, `a` (finite, > 0, so the fit is monotone), `b` (finite), `threshold` (0 to 1, the raw-score cut the app uses) and `checkpoint_sha256`, the SHA-256 of the file whose scores were fitted (a checkpoint or the exported ONNX). A detector's score is not a softmax, so a temperature does not apply; a Platt fit, `p = 1 / (1 + exp(-(a * score + b)))` on matched detections, is the usual method. `platt` is the only method; any other is refused.
- **Uncalibrated:** `not_applicable` with the reason (for example "no rejection data yet; temperature 1.0, threshold 0.50").

```json
"calibration": {"method": "platt", "a": 7.9, "b": -4.1, "threshold": 0.35, "checkpoint_sha256": "<64 hex>"}
```

A calibration fitted on another file does not carry over. When `checkpoint_sha256` is none of the RG5 weights' `sha256`, `check` warns that the calibration was fitted on a file that does not ship and may not hold for the shipped weights; a person decides. A classifier fitted on a `.pt` checkpoint that does not ship warns too.

### Calibration evidence

The hash says which model was calibrated. These fields say on what data, and whether the fit helped. Each is optional in both fitted forms. `check` warns, in one warning, when any is missing, and fails when one that is present is malformed or contradicts another. A record written before these fields existed still passes, with that warning.

- `calibration_data`: `content_sha256` (64 hex), the content hash of the calibration set, and `split`, the name of the split it came from. The set must be held out from training and disjoint from the test units: Platt fitted his sigmoid on held-out data, because a fit on the model's own training outputs is biased (Platt 1999, as reported by Niculescu-Mizil & Caruana 2005, arXiv:1207.1403), and temperature scaling is fitted on a validation set (Guo et al. 2017, arXiv:1706.04599). A split that names the test data fails: a fit on the test split is also a look at the test data. `check` splits the name into words (on anything that is not a letter or digit, and at a lower-to-upper case change) and fails when any word starts with `test`, in any case: `test`, `Test`, `test_set`, `test-split`, `locked test`, `lockedTestSet`, `testset`, `TESTSet`, `test1`, `testing`, `heldout_testset`. A word that only contains the letters later on, such as `contest` or `latest`, does not count, and neither do `holdout`, `val` or `validation`. The name check guards honest records only; it cannot tell a test split given another name. `check` cannot see unit overlap; the approver confirms it.
- `matching` (detector form only): `iou_threshold` (above 0, at most 1) and `rule`, a short text such as "greedy one-to-one by score". The matching decides which detections count as correct, so it is part of the result. How detector calibration is evaluated can change the conclusion (Kuzucu et al. 2024, arXiv:2405.20459). `matching` in the classifier form fails.
- `error_before` and `error_after`: the calibration error before and after the fit, each with `metric`, `value` (finite), `interval` `[lo, hi]` (finite, lo <= hi) and `units`, the count of independent units the interval resamples (e.g. specimens, not images), and `split`, the split the error was measured on. `split` is optional, so an older record still passes, but `check` warns when either error has none: without it nothing records that the error was not measured on the fitting data. Measure both on data the fit did not see, such as a held-out part of validation or a cross-fit: an error measured on the fitting set is optimistic, for the same reason as above. A `split` that names the test data fails, as for `calibration_data`; one equal to `calibration_data.split` warns. The two must name the same metric. `check` warns, without failing, when `error_after.value` is equal to or above `error_before.value` (it compares the two values only, not their intervals), when a value lies outside its own interval, when the two `units` differ, when an error has no `split`, and when the two splits differ (compared without case or surrounding spaces).
  - For a classifier, use a debiased estimator, `ece-debiased` or `ece-sweep`: the plug-in binned ECE is biased, and a debiased estimator is more accurate, most of all on small sets (Kumar et al. 2019, arXiv:1909.10155); the binned estimate can over- or under-state the error depending on set size and bin count (Roelofs et al. 2022, arXiv:2012.08668).
  - For a detector, no debiased estimator is prescribed. Name the metric and record, in `metric`, the score threshold it was computed above. Use the release's own operating threshold, `calibration.threshold`, not a fixed value shared across detectors: with `threshold` 0.35, write `d-ece@0.35`. Kuzucu et al. 2024 (arXiv:2405.20459) find notable drawbacks in every detector calibration evaluation they examined: D-ECE ignores how well a box is localised and depends on the score threshold it is computed above, and a fixed threshold such as 0.30 for every detector biases comparisons between them and makes the evaluation sensitive to that threshold. They propose LaECE with an IoU threshold tau = 0 (write it `laece0`, then the operating threshold, e.g. `laece0@0.35`), which is a binned estimate, not a debiased one. `matching` records the rule that calls a detection correct for `threshold`, the detection counts and D-ECE. LaECE with tau = 0 uses its own matching, so `matching` does not describe it; a record that uses `laece0` still writes `matching` for the other numbers.
- `reliability_diagram`: the path of the diagram file, relative to the root. A path that is absolute, does not exist, leaves the root or names a directory fails; a file:// URL counts as a local path; any other URL is not checked.
- `threshold_basis`: `criterion`, how `threshold` was chosen (e.g. "max F1 at 0.95 precision"), and `split`, the split it was chosen on. A split that names the test data, by the same word rule as `calibration_data`, fails: that is selection on the reported data.

```json
"calibration": {"method": "platt", "a": 7.9, "b": -4.1, "threshold": 0.35, "checkpoint_sha256": "<64 hex>",
  "calibration_data": {"content_sha256": "<64 hex>", "split": "val"},
  "matching": {"iou_threshold": 0.5, "rule": "greedy one-to-one by score"},
  "error_before": {"metric": "d-ece@0.35", "value": 0.142, "interval": [0.118, 0.171], "units": 48, "split": "val-heldout"},
  "error_after": {"metric": "d-ece@0.35", "value": 0.031, "interval": [0.019, 0.047], "units": 48, "split": "val-heldout"},
  "reliability_diagram": "docs/reliability.png",
  "threshold_basis": {"criterion": "max F1", "split": "val"}}
```

### Stale for a phone, site or season

A calibration holds for the photos it was fitted on. A phone model, deployment site or season that those photos did not cover may need a new fit; calibration is known to degrade under dataset shift (Ovadia et al. 2019, arXiv:1906.02530; recalled). Field monitoring raises the question ([field-monitoring design](../ml-lifecycle/designs/field-monitoring.md), section 6, the calibration-stale row); a person answers it here.

`stale` is an optional list in either fitted form. Each entry has `scope` (`phone`, `site` or `season`), `value` (which phone model, site or season), `date` (YYYY-MM-DD, when it was marked), `by` (who decided) and, optionally, `reason`. `check` warns once per entry, and never fails on a well-formed one: the release can still ship, but results in that scope should be shown as uncalibrated until a new fit replaces this record. A malformed entry fails. No `stale` means nothing has been marked. An uncalibrated release (`not_applicable`) has no fit to go stale, so `stale` cannot stand beside it.

```json
"stale": [{"scope": "phone", "value": "<phone model>", "date": "2027-02-01", "by": "<the person who decided>",
           "reason": "field confidence histogram moved (test 4 fired)"}]
```

## RG8 evidence_pass

A pointer to the latest evidence-pass result for this model: `path`, `commit` (7 to 40 hex) and `date` (YYYY-MM-DD). `check` confirms the file exists under the root. The pointer says where the result is; it does not say the result was good. The person approving reads it.

## RG9 verifier_pass

The same three fields for the latest verifier-pass result.

## RG10 model_card

The path of the model card that ships with this version. It must exist under the root.

## RG11 licence

The licence the weights are released under, as a non-empty string (an SPDX id where one fits). It must be compatible with the data terms in the dataset card; `check` cannot judge that, the approver does.

## RG12 registry

`target` is one of `kaggle`, `hf`, `github`, `drive`, or `null`. The person cutting the release chooses it; nothing chooses a default. `handle` says where in that registry the release goes. `revision` and `url` are empty until the first upload and are written once after it: Kaggle and Hugging Face record a revision, GitHub and Drive a URL or folder path.

## RG12.1 registry.public

`true` if anyone outside the project can read the release (a public Kaggle model, a public Hugging Face repo, a public GitHub repo), else `false`. Required at publish. When `true`, RG4.1 must be `true`.

## RG13 approval

`approved_by` (a person's name, not an agent's) and `date`. Required at publish. An agent may prepare the record; only a person approves it.

## RG14 quality_floor

Optional. A minimum predictive quality the release must reach, written before the number is read: `metric` (e.g. `macro-f1`), `minimum` and `value` (both finite), `split`, the split `value` was measured on, and `look`, an optional positive integer: the entry number of this read in the project's test-look ledger ([ml-lifecycle](../ml-lifecycle/SKILL.md#test-look-ledger)). Name a metric where higher is better; `check` fails when `value` is below `minimum`. For a metric where lower is better, such as an error rate, write its higher-is-better form (accuracy for an error rate) rather than the metric itself. When present, `check` also fails when the object is malformed: a missing or empty field, a number that is not finite, an unknown field, or a `look` that is not a positive integer. It warns when `look` is missing. When absent, `check` neither fails nor warns, but prints a note that no floor was checked, so a deleted floor shows in the output a person reads.

The floor is measured on the locked test set by design, so the test-split rule of RG7 does not apply to its `split`. The reverse holds instead: `split` should name a test split, by the same word rule RG7 uses (a word that starts with `test`), and `check` warns when it does not, since a floor met on training or validation data says nothing about the release. Reading the floor is a test look: enter it in the test-look ledger before reading, and write the entry number as `look`. Set `minimum` before the test set is read, or the floor is chosen to fit the result.

Passing the floor does not approve the release. Breck et al. 2017 (DOI 10.1109/BigData.2017.8258038) ask for an automated check that blesses or vetoes a model before it serves, and give half credit when a person checks by hand; this field automates the veto on one number only. A person still reads the evidence-pass result (RG8) and decides (RG13).

```json
"quality_floor": {"metric": "macro-f1", "minimum": 0.85, "value": 0.91, "split": "locked test", "look": 3}
```

## RG15 signature

Optional, with a warning. Where the release's files were signed, and by whom. The tool is OpenSSF model signing, the `model_signing` CLI and Python library from [sigstore/model-transparency](https://github.com/sigstore/model-transparency) (v1.0.0 released 2025-04-04; v1.1.1 is the latest release as of 2026-12-19). It hashes every file in a model folder into a manifest of (file path, digest) pairs, signs that manifest as an in-toto statement, and writes the signature as a Sigstore bundle in JSON. Verifying checks the signature and then hashes the files again and compares them with the signed ones. It signs with Sigstore keyless signing (an OIDC identity) by default, or with a key or a certificate. The signature format is specified separately, in the OpenSSF Model Signing (OMS) specification ([ossf/model-signing-spec](https://github.com/ossf/model-signing-spec)); the library cites it as "OMS v1.0".

- `bundle`: the path of the bundle file, relative to the root. It follows the path rules above: a file under the root, not absolute, not a directory. The bundle is published beside `release.json`, so a URL fails. It must be its own file: a weight path, the model card or the record itself fails. The file must parse as a JSON object with a `mediaType` key, or it fails.
- `tool`: the tool's name and version, e.g. `model_signing 1.1.1`. A value with no digit in it fails.
- `identity`: who or what signed. For keyless signing, the OIDC identity the signer logged in as, a person's account or a CI workflow identity, which verify must be given again; for a key, the key's fingerprint.
- `identity_provider`: optional. The OIDC provider the identity logged in with, as an http(s) URL (e.g. https://accounts.example.com). Keyless verify needs it beside `identity`; a key fingerprint needs none, so leave it out. Any other value fails. The publish plan writes it into the verify line; when it is absent, the plan prints a placeholder.

When `signature` is absent, `check` warns once that the release is unsigned, at both stages, and does not fail. When it is present, `check` fails when it is not an object, has an unknown field, lacks one of `bundle`, `tool` and `identity`, has an empty one, has an `identity_provider` that is not a URL, or names a bundle that fails the path rules, is a URL, is a weight, the model card or the record, or is not a JSON object with `mediaType`. `not_applicable` is not accepted here: leave the field out instead.

`check` does not verify the signature. It confirms that the bundle is a file of its own under the root and is shaped like a bundle (a JSON object with `mediaType`), not that it is a valid bundle, that it matches the files, or that `identity` signed it; that needs the signing tool, and the publish plan runs it as a verify step (SKILL.md step 6). `check` adds no dependency.

The bundle covers the files phase 1 of the publish plan uploads, the RG5 weights and the RG10 model card, at their paths relative to the root. It does not cover `release.json`, which changes after signing when `registry.revision` or `registry.url` is written.

```json
"signature": {"bundle": "model.sig", "tool": "model_signing 1.1.1",
  "identity": "https://github.com/<owner>/<repo>/.github/workflows/release.yml@refs/heads/main",
  "identity_provider": "https://accounts.example.com"}
```
