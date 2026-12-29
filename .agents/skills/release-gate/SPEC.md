# release.json spec

Version 0.7 (draft, 2026-12-23). Changed from 0.6: RG18 `valid_for` is required at publish and gains `field_trial`. Changed from 0.5: RG18 optional `valid_for`. Changed from 0.4: RG17 optional `source`. Changed from 0.3: RG1 schema 2; RG16 requirements snapshot; RG17 gate results; RG14 must match a gate when RG16 is present; check --git. `release.json` is the record of one released version of one model. It sits next to the files it describes and travels with them to the registry. [scripts/release.py](scripts/release.py) checks it; its docstring lists the same fields by the same numbers.

A fact that does not apply is written as `not_applicable` with a reason, where the item allows it, and nothing else may stand beside it. Anywhere else, a missing or empty fact makes `check` fail, except RG14 and RG15, which are optional, and RG16 and RG18, which are warned about when missing at review and required at publish (RG17 is required with RG16). `check` warns in RG1, RG6, RG7, RG14, RG15, RG16, RG17 and RG18 only: in RG1, a `schema_version` of 1; in RG6, each missing `runtime`, `precision`, `device` or `weights_sha256`; in RG7, a calibration hash that matches no shipped weight, missing calibration evidence, doubts about the calibration errors (an after-fit error not below the before-fit error, and the others listed under "Calibration evidence"), a calibration marked stale; in RG14, a `split` that names no test split and a missing `look`; in RG15, a missing `signature`; in RG16, a missing `requirements` at review, a `path` not found under the root (the live record is not compared), a snapshot gate no longer in the live record, a live gate not in the snapshot, a live gate tighter than its snapshot entry, and, with `--git`, `--git: nothing to compare` or `--git: not compared: <reason>` (no git, a shallow clone, an uncommitted record); in RG17, a result read on its gate's `fixed_date`, an interval with no width on a `ci_lower` or `ci_upper` gate, and a non-blocking gate that misses or has no result; and, in RG18, a missing `valid_for` or `field_trial` at review, and a `field_trial` of `none` at both stages. A warning never changes its exit code. Fields not named here, at the top level or inside any object, also make it fail, so a typo cannot hide a required field.

`check` has two stages. `--stage review` (the default) checks every item except the approval and the registry choice (RG12 target and handle, RG12.1, RG13). `--stage publish` checks those too, and fails on three things that review only warns about: a `schema_version` of 1 (RG1), a missing `requirements` (RG16), and a missing `valid_for` or `field_trial` (RG18).

Local paths are relative to the root: `--root DIR`, by default the folder that holds `release.json`. Every pointer names a file: the weights, `dataset.card`, `evidence_pass.path`, `verifier_pass.path`, `valid_for.field_trial.path`, `model_card`, `calibration.reliability_diagram` and `signature.bundle`. `check` fails on a local path that is absolute (even one inside the root), that leaves the root once resolved (`../x.png`), that does not exist under the root, or that names a directory: a pointed-to file must travel with the release, and an absolute path stops resolving once the folder moves. A file:// URL is absolute, so it fails too, however many slashes it has. Any other URL is not checked; `check` prints it as "not checked". `signature.bundle` is the exception: it must be a local path, so a URL there fails (RG15).

## RG1 schema_version

The integer `2`. `true`, `2.0` and `"2"` are refused, and so is any other number except `1`.

A `1` is accepted at review with a warning, `schema_version: 1 has no requirements link; use 2`: a record written before RG16 still reads. At publish a `1` fails, so nothing ships without the link to its requirements record.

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
"calibration": {"method": "platt", "a": 7.9, "b": -4.1, "threshold": 0.48, "checkpoint_sha256": "<64 hex>"}
```

A calibration fitted on another file does not carry over. When `checkpoint_sha256` is none of the RG5 weights' `sha256`, `check` warns that the calibration was fitted on a file that does not ship and may not hold for the shipped weights; a person decides. A classifier fitted on a `.pt` checkpoint that does not ship warns too.

### Calibration evidence

The hash says which model was calibrated. These fields say on what data, and whether the fit helped. Each is optional in both fitted forms. `check` warns, in one warning, when any is missing, and fails when one that is present is malformed or contradicts another. A record written before these fields existed still passes, with that warning.

- `calibration_data`: `content_sha256` (64 hex), the content hash of the calibration set, and `split`, the name of the split it came from. The set must be held out from training and disjoint from the test units: Platt fitted his sigmoid on held-out data, because a fit on the model's own training outputs is biased (Platt 1999, as reported by Niculescu-Mizil & Caruana 2005, arXiv:1207.1403), and temperature scaling is fitted on a validation set (Guo et al. 2017, arXiv:1706.04599). A split that names the test data fails: a fit on the test split is also a look at the test data. `check` splits the name into words (on anything that is not a letter or digit, and at a lower-to-upper case change) and fails when any word starts with `test`, in any case: `test`, `Test`, `test_set`, `test-split`, `locked test`, `lockedTestSet`, `testset`, `TESTSet`, `test1`, `testing`, `heldout_testset`. A word that only contains the letters later on, such as `contest` or `latest`, does not count, and neither do `holdout`, `val` or `validation`. The name check guards honest records only; it cannot tell a test split given another name. `check` cannot see unit overlap; the approver confirms it.
- `matching` (detector form only): `iou_threshold` (above 0, at most 1) and `rule`, a short text such as "greedy one-to-one by score". The matching decides which detections count as correct, so it is part of the result. How detector calibration is evaluated can change the conclusion (Kuzucu et al. 2024, arXiv:2405.20459). `matching` in the classifier form fails.
- `error_before` and `error_after`: the calibration error before and after the fit, each with `metric`, `value` (finite), `interval` `[lo, hi]` (finite, lo <= hi) and `units`, the count of independent units the interval resamples (e.g. specimens, not images), and `split`, the split the error was measured on. `split` is optional, so an older record still passes, but `check` warns when either error has none: without it nothing records that the error was not measured on the fitting data. Measure both on data the fit did not see, such as a held-out part of validation or a cross-fit: an error measured on the fitting set is optimistic, for the same reason as above. A `split` that names the test data fails, as for `calibration_data`; one equal to `calibration_data.split` warns. The two must name the same metric. `check` warns, without failing, when `error_after.value` is equal to or above `error_before.value` (it compares the two values only, not their intervals), when a value lies outside its own interval, when the two `units` differ, when an error has no `split`, and when the two splits differ (compared without case or surrounding spaces).
  - For a classifier, use a debiased estimator, `ece-debiased` or `ece-sweep`: the plug-in binned ECE is biased, and a debiased estimator is more accurate, most of all on small sets (Kumar et al. 2019, arXiv:1909.10155); the binned estimate can over- or under-state the error depending on set size and bin count (Roelofs et al. 2022, arXiv:2012.08668).
  - For a detector, no debiased estimator is prescribed. Name the metric and record, in `metric`, the score threshold it was computed above. Use the release's own operating threshold, `calibration.threshold`, not a fixed value shared across detectors: with `threshold` 0.48, write `d-ece@0.48`. Kuzucu et al. 2024 (arXiv:2405.20459) find notable drawbacks in every detector calibration evaluation they examined: D-ECE ignores how well a box is localised and depends on the score threshold it is computed above, and a fixed threshold such as 0.30 for every detector biases comparisons between them and makes the evaluation sensitive to that threshold. They propose LaECE with an IoU threshold tau = 0 (write it `laece0`, then the operating threshold, e.g. `laece0@0.48`), which is a binned estimate, not a debiased one. `matching` records the rule that calls a detection correct for `threshold`, the detection counts and D-ECE. LaECE with tau = 0 uses its own matching, so `matching` does not describe it; a record that uses `laece0` still writes `matching` for the other numbers.
- `reliability_diagram`: the path of the diagram file, relative to the root. A path that is absolute, does not exist, leaves the root or names a directory fails; so does a file:// URL; any other URL is not checked.
- `threshold_basis`: `criterion`, how `threshold` was chosen (e.g. "max F1 at 0.95 precision"), and `split`, the split it was chosen on. A split that names the test data, by the same word rule as `calibration_data`, fails: that is selection on the reported data.

```json
"calibration": {"method": "platt", "a": 7.9, "b": -4.1, "threshold": 0.48, "checkpoint_sha256": "<64 hex>",
  "calibration_data": {"content_sha256": "<64 hex>", "split": "val"},
  "matching": {"iou_threshold": 0.5, "rule": "greedy one-to-one by score"},
  "error_before": {"metric": "d-ece@0.48", "value": 0.142, "interval": [0.118, 0.171], "units": 48, "split": "val-heldout"},
  "error_after": {"metric": "d-ece@0.48", "value": 0.031, "interval": [0.019, 0.047], "units": 48, "split": "val-heldout"},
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

Optional. A minimum predictive quality the release must reach, written before the number is read: `metric` (e.g. `macro-f1`), `minimum` and `value` (both finite), `split`, the split `value` was measured on, and `look`, an optional positive integer: the entry number of this read in the project's test-look ledger ([ml-lifecycle](../ml-lifecycle/RULES.md#test-look-ledger)). Name a metric where higher is better; `check` fails when `value` is below `minimum`. For a metric where lower is better, such as an error rate, write its higher-is-better form (accuracy for an error rate) rather than the metric itself. When present, `check` also fails when the object is malformed: a missing or empty field, a number that is not finite, an unknown field, or a `look` that is not a positive integer. It warns when `look` is missing. When absent, `check` neither fails nor warns, but prints a note that no floor was checked, so a deleted floor shows in the output a person reads.

The floor is measured on the locked test set by design, so the test-split rule of RG7 does not apply to its `split`. The reverse holds instead: `split` should name a test split, by the same word rule RG7 uses (a word that starts with `test`), and `check` warns when it does not, since a floor met on training or validation data says nothing about the release. Reading the floor is a test look: enter it in the test-look ledger before reading, and write the entry number as `look`. Set `minimum` before the test set is read, or the floor is chosen to fit the result.

When RG16 is present, the floor must match a snapshot gate (`op` `>=`, the same `metric` text and `split`, and a `threshold` equal to `minimum`), or `check` fails: that gate's `fixed_date` is what shows `minimum` was set before the test set was read.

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

### Signing steps

Sign the release before phase 1, after `check` passes at the review stage. The tool is OpenSSF model signing, the `model_signing` CLI from [sigstore/model-transparency](https://github.com/sigstore/model-transparency) (v1.1.1, released 2025-10-10). The plan writes these steps; the commands below are for v1.1.1, from that repository's README at tag v1.1.1, section "Model Signing CLI". At v1.1.1 the provider option is spelled with an underscore, as in src/model_signing/_cli.py at that tag; the hyphenated `--identity-provider` is only in the unreleased main-branch README:

1. Copy exactly the files phase 1 uploads, the weights and the model card, into a folder of their own, at their paths relative to the root. The plan names it `sign-<version>`.
2. Sign that folder, writing the bundle beside `release.json`, outside the folder: `model_signing sign sign-<version> --signature model.sig`. With no other subcommand this is Sigstore keyless signing and opens an OIDC login; the identity used must be given again to verify.
3. Verify it before anything goes up: `model_signing verify sign-<version> --signature model.sig --identity IDENTITY --identity_provider PROVIDER`. Signing with a key or a certificate uses other subcommands and flags; follow the README for those.
4. Write `signature` into the record: the bundle path, the tool with its version (`model_signing 1.1.1`), the identity and, for keyless signing, `identity_provider`, which the plan then writes into the verify line. `check` confirms the bundle file is there, not that it is valid; the verify step is what checks it.
5. Phase 2 uploads the bundle beside `release.json`. Anyone who downloads the release can put the weights and the model card in a folder of their own, as in item 1, and run the same verify command.

## RG16 requirements

Optional at review, required at publish. Links the release to the project's requirements record (stage 0, the requirements-record skill, not copied into this repository; here `docs/requirements.md`) and carries a frozen snapshot of its gates, so the release can show each gate was fixed before its result was read. The snapshot travels in `release.json`, so an old release stays checkable after the live record changes. Its fingerprints cover each gate's rule fields only, not `fixed_commit`, `fixed_date` or `fixed_from`, and anyone can recompute them: they catch an edited rule, not a moved date. `check --git` recomputes the dates from history and catches a moved one; the signature (RG15), when its signed files include `release.json`, covers the whole record. It is a copy for this release, not a second source of gates.

- `path`: the record, relative to the root and under the same path rules as every pointer: a file under the root, not absolute, not a directory. By convention `release.json` sits at the project repo root, so the project's docs/requirements.md is under it.
- `gates`: a non-empty list, the `requirements.py fixed` output pasted as it stood when the release was assembled. Each entry holds the gate's own fields (a metric gate: `id`, `metric`, `op`, `threshold`, `split`, `unit`, `basis`, `blocking`; a manual gate: `id`, `kind`, `description`, `blocking`; either may carry `fixed_from`, whose `date` is a `YYYY-MM-DD` string here, as `fixed` prints it) and four more: `fingerprint` (SHA-256 of the gate's canonical form), `fixed_commit` (40 lowercase hex), `fixed_date` (YYYY-MM-DD, the committer date as a UTC calendar day) and `reason` (why that commit and date).

`check` fails when:

- a gate in `gates` is malformed (the same rules as the requirements record: ids match `[a-z0-9-]+` and are unique, `op` is `>=` or `<=`, `threshold` is a finite number, `basis` is `point`, `ci_lower` or `ci_upper`), or lacks one of the four added fields;
- a gate's `fingerprint` does not match its own fields, which means the snapshot was edited by hand;
- the file at `path` exists but holds no valid `toml gates` block, or gates that fail the same rules;
- a live gate is looser than its snapshot entry, or changes what it measures (a different `op`, `metric`, `split`, `unit`, `basis` or `kind`, a threshold moved the easier way, or `blocking` going from true to false). Such a change resets the gate's clock, so the snapshot no longer says when the rule was fixed: re-run `requirements.py fixed`.

`check` warns when a live gate is tighter than its snapshot entry, a gate is only in the live record or only in the snapshot. A `path` that is absolute or resolves outside the root fails the path rules above, but a relative in-root `path` whose file does not exist only warns (`requirements.path: ... not found under the root; the live record was not compared`), and the snapshot is still checked. A change of whitespace, comments, or `1` against `1.0` changes no fingerprint and gives neither.

The fingerprint and comparison are copies of the functions in `requirements.py`, kept here so the skills stay independent; a test runs both on the same gates. By default `check` does not run git: it trusts the snapshot's dates, and `requirements.py fixed` computed them on full history. `check --git` (optional, never required at publish) recomputes each snapshot gate's clock from the history of the repository holding the root (found with `git rev-parse --show-toplevel`), using a copy of the `requirements.py fixed` walk, and fails when a gate's `fixed_commit` or `fixed_date` differs. It also fails (`--git: <reason>`) when the history itself stops the clocks being worked out, as `fixed` refuses: a `fixed_from` commit that does not exist, did not touch its file or was committed on another UTC day; a version of the record git cannot read or whose text is not UTF-8; or a last version walked whose gates differ from the committed file. With no git, outside a repository, on a shallow clone, with an uncommitted record, or with nothing to compare (no RG16, or the file at `path` missing), it prints one `--git:` warning and does not fail.

```json
"requirements": {"path": "docs/requirements.md", "gates": [
  {"id": "licence", "kind": "manual", "description": "Apache-2.0 weights", "blocking": true,
   "fingerprint": "<64 hex>", "fixed_commit": "<40 hex>", "fixed_date": "2026-10-02", "reason": "first appearance"}]}
```

## RG17 gate_results

Required with RG16 (a record with no `requirements` fails if it carries `gate_results`: `gate_results: needs requirements (RG16)`). A list with at most one result per gate of the snapshot, each naming its gate by `gate` (the id). Every blocking gate needs one; a non-blocking gate may wait, as a supervised trial's gates do in its limited release. It records what each gate measured, so `check` can judge every gate against its own fixed date.

- A metric gate's result: `value` (finite), `split` (must equal the gate's `split`), `read_on` (the day the result was read, a real YYYY-MM-DD), `look` (a positive integer, the test-look ledger entry, checked whenever present; required when `split` names a test split by RG7's word rule), and `interval` `[low, high]` (finite, low ≤ high; required when the gate's basis is `ci_lower` or `ci_upper`, and `value` must lie inside it).
- A manual gate's result: `met` (true or false), `by` (a person) and `date` (a real YYYY-MM-DD). A manual gate has no `read_on` timing check; only metric results are compared with `fixed_date`.
- Either result may carry `source`, optional: the file the result was read from, as a path relative to the root, followed on a metric result, optionally, by `#` and a JSON Pointer (RFC 6901) to the figure inside a JSON file, for example runs/run-1/test_metrics.json#/map50. The path is everything before the first `#`. Name it whenever the figure comes from a file in the repository, so a reader can find it without a separate table. `check` confirms that the file is under the root and, with a pointer, that the pointer resolves to a number exactly equal to `value`: the figure is copied from the file, not recomputed, so no tolerance applies. The pointer is read by hand (split on `/`, then `~1` becomes `/` and `~0` becomes `~`; a list index is a non-negative integer without leading zeros); an empty pointer after `#` names the whole file. A missing `source` is never warned about, at review or at publish.

`check` compares the figure the gate's basis names (`value` for `point`, `interval[0]` for `ci_lower`, `interval[1]` for `ci_upper`) with the threshold in the gate's direction (`>=` or `<=`).

`check` fails when:

- a blocking gate has no result, or misses (a metric figure on the wrong side of the threshold, or a manual `met: false`);
- a result names an id that is not in the snapshot, or two results name the same gate;
- a result's `split` differs from its gate's, `value` lies outside `interval`, a required `look` or `interval` is missing, or a field is missing, malformed or unknown;
- `read_on` is before that gate's `fixed_date`: the rule was set after the result was read. Each gate is judged on its own clock, so one late gate does not fail the others;
- `gate_results` is not a list, or an entry is not an object (reported once, without per-entry checks);
- a `source` is not a non-empty string (`must be a non-empty string`); its path part is empty, a URL, absolute or uses `..` anywhere (even when it would resolve inside the root), or is not a file under the root; a pointer is given on a file that is not valid UTF-8 JSON (`is not valid UTF-8 JSON`) or does not resolve (`does not resolve`); on a metric result, the pointer resolves to something that is not a finite number (`not a finite number`) or to a number not equal to `value` (`not the value ...`); or a manual result's `source` has a pointer (`gate_results[<id>].source: a pointer needs a metric result`). Each message starts `gate_results[<id>].source:`.

`check` warns when `read_on` equals `fixed_date` (dates alone cannot order them), when a non-blocking gate misses or has no result, or when the interval of a `ci_lower` or `ci_upper` gate has no width (`[0, 0]`): a bootstrap gives that when no unit differs, and it would pass any limit. Use an exact or Wilson interval there.

```json
"gate_results": [
  {"gate": "macro-f1", "value": 0.93, "split": "test", "read_on": "2026-10-05", "look": 3, "interval": [0.91, 0.95],
   "source": "runs/run-1/test_metrics.json#/macro_f1"},
  {"gate": "licence", "met": true, "by": "A Person", "date": "2026-10-03"}]
```

## RG18 valid_for

Optional at review, required at publish. Where the release's results hold, and when they stop holding. A figure from the test set is about inputs like the ones in it, and someone reading only the figure cannot see that.

- `tested_on`: the conditions the results were measured under, one per entry: phone models, sites, seasons, crop stages, image sizes. Read them from the dataset card and the test split, not from the plan.
- `not_tested`: conditions the intended use includes (here `docs/requirements.md`) that no result covers. An empty list says there are none, so write it only after comparing the two.
- `ends_when`: events after which the results no longer apply and must be measured again, each one something a person could notice: a new phone model, another preprocessing step, a class added.
- `field_trial`: the result on data from a source that gave no training data (the field-trial skill (not copied into this repository), Stage A). Either a pointer with `path`, `commit` and `date`, under the same rules as RG8, or `{"none": "<reason>"}` when there is no such result. `none` stands alone, and `not_tested` must then name what that leaves untested. It does not block a release, but `check` warns about it at both stages, so the approver sees it. The pointer may not name `release.json`, the requirements record, the dataset card, the model card, the reliability diagram, the signature bundle or a shipped weight. A Stage B result comes after its release is published, so it is not added to that record: the wider release is a new version whose pointer names the trial record with both stages.

`check` fails when the object is malformed: not an object, an unknown field, a list that is missing or holds anything but non-empty strings, an empty `tested_on` or `ends_when`, a `field_trial` that is neither form or names one of those files, or a `none` beside an empty `not_tested`. When `valid_for` or its `field_trial` is absent, `check` warns at review and fails at publish. A record published under 0.6 or earlier stays as it is (it is immutable); a new version of the model needs both. It does not judge whether the entries are true or complete; the approver reads them (RG13), and the model card should say the same. An `ends_when` event that affects only the calibration is recorded as `stale` (RG7) once it happens.

```json
"valid_for": {"tested_on": ["Pixel 8, daylight", "vegetative stage"], "not_tested": ["flowering stage"],
  "ends_when": ["a phone model outside tested_on", "the resize step changes"],
  "field_trial": {"path": "docs/field-trial.md", "commit": "1a2b3c4", "date": "2026-10-04"}}
```

## Where the checks run

Where the project has CI that runs, `release.py check` runs there with the smoke job and the verifier-pass tests, so each release candidate is checked the same way every time. A job that was never started, for example because of account billing, has checked nothing: then run the three by hand and record the run. The ML Test Score gives a test run by hand, with its results documented and distributed, half the credit of an automated one (Breck et al. 2017, DOI 10.1109/BigData.2017.8258038); Google's MLOps maturity levels add automated CI/CD of the pipeline only at their top level ("MLOps: Continuous delivery and automation pipelines in machine learning", Google Cloud Architecture Center).
