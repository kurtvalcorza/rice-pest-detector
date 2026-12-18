---
name: release-gate
description: Decides whether one model version is fit to ship by building and checking release.json, a single record of the code commit, data content hash, weight hashes and formats, export parity, calibration, evidence-pass and verifier-pass pointers, model card, licence, registry and the person who approved it, then writes (never runs) the two-phase publish commands for the registry the person chooses (Kaggle Models, Hugging Face Hub, GitHub release or a Drive folder). Use when the owner asks to release, ship the model, cut a release, publish the model, or "is this ready to ship".
---

# Release gate

Copied from the release-gate skill at agent-workspace 9b53a6b, cleaned for this public repository.

A release is one record, `release.json`, beside the files it describes. [SPEC.md](SPEC.md) defines its fields (RG1 to RG13, with RG4.1 and RG12.1). [scripts/release.py](scripts/release.py) builds it, checks it and writes the publish plan. Worked example: this repository's `releases/*/release.json`, as-built records of the three published models (`releases/README.md`). D-FINE-L's record fails the review check on export parity; in a clone without the weight files, which are never committed, every record also reports them missing.

Two rules hold for every release:

- **No record, no release.** Nothing is uploaded, attached to an app or sent to anyone unless `check --stage publish` exits 0 on its record.
- **A published record is immutable.** The weights go up first; then `registry.revision` or `registry.url` is written once, the check runs again and `release.json` goes up last. After that nothing changes. A fix, a recalibration or a new export is a new version with a new record. On Kaggle Models every upload makes a new model version, so `release.json` lands in the version after the one `registry.revision` names; that is expected, and the record still names the version holding the weights.

## How it fits with the other skills

- **dataset-card** gives the content hash (DC1) that RG4 records and the terms (DC2) that RG4.1 confirms. `check` fails if the card on disk does not contain the hash. See [dataset-card](../dataset-card/SKILL.md).
- **evidence-pass** and **verifier-pass** results are cited by pointer (RG8, RG9): path, commit and date. `check` confirms each file exists under the root; the approver reads what it says. See [evidence-pass](../evidence-pass/SKILL.md) and [verifier-pass](../verifier-pass/SKILL.md).
- **model-dependabot** watches the model after release. Its manifest takes the record's weight paths and SHA-256 values as `[[weights]]` and the data content hash as `[[datasets]] sha256` (this repository's manifests are in `models/dependabot/`).

## Steps

### 1. Gather the facts

Collect the code commit, the dataset content hash of the version the model was trained on, the weight files, the export parity report, the calibration record, the latest evidence-pass and verifier-pass results and the model card. Read each from its record, not from a report or a summary. Restricted data stays closed: the gate needs hashes and aggregates only.

Before a public registry target (a public Kaggle model, a public Hugging Face repo, a public GitHub repo), read the dataset card's DC2 terms and record whether they allow it. Only if they do, set `dataset.terms_checked` to true. Data under restrictive terms usually rules a public target out.

Done when each of RG2 to RG11 has a source file and line, or is named as missing, and the DC2 terms are read if a public target is possible.

### 2. Start the record

```bash
python scripts/release.py init --out release.json --model-id ID --version V \
    --code-commit SHA --dataset-sha256 HASH --weights model.onnx --model-card MODEL_CARD.md --licence LICENCE
python scripts/release.py hash release.json
```

`init` leaves every fact it was not given as null, so `check` fails on it. `hash` fills SHA-256, format and size for each weight file. Paths are relative to the root (the folder that holds `release.json`, or `--root DIR`).

Done when `release.json` exists and every listed weight file has a hash.

### 3. Fill the gates

Write the parity result (RG6), the calibration (RG7: temperature for a classifier, a Platt fit for a detector, or `not_applicable` with the reason) and the two pass pointers (RG8, RG9) by hand from the records found in step 1. Copy figures; do not round them.

Done when `check` at the review stage lists no problem. Approval is not needed yet.

### 4. Check

```bash
python scripts/release.py check release.json [--root DIR]
```

The review stage fails, with every problem listed, on a missing or malformed field, an unknown field at any level, a pointed-to file missing under the root, a weight hash or size that differs from the file on disk, a dataset card that does not contain the content hash, a pickle-only weight set or a parity difference above its tolerance. URLs are printed as "not checked". A calibration whose `checkpoint_sha256` is none of the shipped weights' hashes prints a warning (RG7), not a failure: show it to the owner with the record.

Done when `check` exits 0 at the review stage, or each problem is reported to the owner.

### 5. Approval and registry choice

Show the owner the record and the pass results it points to. Ask by multiple choice: approve or not, which registry (Kaggle Models, Hugging Face Hub, GitHub release, Drive folder) and whether it is public. There is no default registry. Write the approver's name and the date into `approval`, and the choice into `registry.target`, `registry.handle` and `registry.public`. An agent never approves.

Done when `check --stage publish` exits 0: approval, target, handle and `registry.public` present, and `dataset.terms_checked` true if the target is public.

### 6. Plan the publish

```bash
python scripts/release.py plan release.json --target kaggle
```

`plan` prints the commands and writes them to `publish-plan-<target>.sh`. It runs nothing. A person runs them after a yes for that upload; a command that can be written is no evidence that the registry will accept it. The plan has two phases. Phase 1 uploads the weights and the model card. The person then writes the returned revision or URL into the field the plan names, re-runs `check --stage publish`, and phase 2 uploads `release.json` last.

Done when the plan file exists and, after both phases, the registry field is filled and the record is frozen.

### 7. Hand it on

Add the release to the project's model-dependabot manifest: weight hashes from RG5, data hash from RG4. Point the model card at the release version.

Done when the manifest names the released weights by hash, or the gap is reported.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
