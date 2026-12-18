# release.json spec

Version 0.2 (draft, 2026-12-18). `release.json` is the record of one released version of one model. It sits next to the files it describes and travels with them to the registry. [scripts/release.py](scripts/release.py) checks it; its docstring lists the same fields by the same numbers.

A fact that does not apply is written as `not_applicable` with a reason, where the item allows it, and nothing else may stand beside it. Anywhere else, a missing or empty fact makes `check` fail. `check` warns in one case only, RG7's calibration hash, and a warning never changes its exit code. Fields not named here, at the top level or inside any object, also make it fail, so a typo cannot hide a required field.

`check` has two stages. `--stage review` (the default) checks every item except the approval and the registry choice (RG12 target and handle, RG12.1, RG13). `--stage publish` checks those too.

Local paths are relative to the root: `--root DIR`, by default the folder that holds `release.json`. `check` fails on a local path that does not exist under the root. A path written as a URL is not checked; `check` prints it as "not checked". Weight paths must be relative; an absolute one is refused.

## RG1 schema_version

The integer `1`. `true`, `1.0` and `"1"` are refused, and so is any other number.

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

How far the exported model's outputs are from the reference it was exported from: `reference` (what it was compared with, e.g. "FP32 PyTorch checkpoint on the golden fixture"), `max_abs_diff` and `tolerance`, both finite, with `max_abs_diff` no larger than `tolerance`. `not_applicable` with a reason is allowed only when no ONNX file ships.

## RG7 calibration

One of three forms, and keys of one form beside another fail.

- **Classifier:** `temperature` (finite, > 0), `threshold` (0 to 1) and `checkpoint_sha256`, the SHA-256 of the checkpoint the calibration was fitted on. No `method`.
- **Detector:** `method` `"platt"`, `a` (finite, > 0, so the fit is monotone), `b` (finite), `threshold` (0 to 1, the raw-score cut the app uses) and `checkpoint_sha256`, the SHA-256 of the file whose scores were fitted (a checkpoint or the exported ONNX). A detector's score is not a softmax, so a temperature does not apply; a Platt fit, `p = 1 / (1 + exp(-(a * score + b)))` on matched detections, is the usual method. `platt` is the only method; any other is refused.
- **Uncalibrated:** `not_applicable` with the reason (for example "no rejection data yet; temperature 1.0, threshold 0.50").

```json
"calibration": {"method": "platt", "a": 7.9, "b": -4.1, "threshold": 0.35, "checkpoint_sha256": "<64 hex>"}
```

A calibration fitted on another file does not carry over. When `checkpoint_sha256` is none of the RG5 weights' `sha256`, `check` warns that the calibration was fitted on a file that does not ship and may not hold for the shipped weights; a person decides. A classifier fitted on a `.pt` checkpoint that does not ship warns too.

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
