---
name: release-gate
description: Decides whether one model version is fit to ship by building and checking release.json, a single record of the code commit, data content hash, weight hashes and formats, export parity, calibration, evidence-pass and verifier-pass pointers, model card, licence, registry and the person who approved it, then writes (never runs) the two-phase publish commands for the registry the person chooses (Kaggle Models, Hugging Face Hub, GitHub release or a Drive folder). Use when the owner asks to release, ship the model, cut a release, publish the model, or "is this ready to ship".
---

# Release gate

Copied from the release-gate skill at agent-workspace ed0724d, cleaned for this public repository.

A release is one record, `release.json`, beside the files it describes. [SPEC.md](SPEC.md) defines its fields (RG1 to RG18, with RG4.1 and RG12.1; RG14, RG15 and RG18 are optional, RG16 is required at publish and RG17 goes with it). [scripts/release.py](scripts/release.py) builds it, checks it and writes the publish plan. Worked example: this repository's `releases/*/release.json`, as-built records of the three published models (`releases/README.md`). D-FINE-L's record fails the review check on export parity; in a clone without the weight files, which are never committed, every record also reports them missing.

Two rules hold for every release:

- **No record, no release.** Nothing is uploaded, attached to an app or sent to anyone unless `check --stage publish` exits 0 on its record.
- **A published record is immutable.** The weights go up first; then `registry.revision` or `registry.url` is written once, the check runs again and `release.json` goes up last. After that nothing changes. A fix, a recalibration or a new export is a new version with a new record. On Kaggle Models every upload makes a new model version, so `release.json` lands in the version after the one `registry.revision` names; that is expected, and the record still names the version holding the weights.

## How it fits with the other skills

- **dataset-card** gives the content hash (DC1) that RG4 records and the terms (DC2) that RG4.1 confirms. `check` fails if the card on disk does not contain the hash. See [dataset-card](../dataset-card/SKILL.md).
- **evidence-pass** and **verifier-pass** results are cited by pointer (RG8, RG9): path, commit and date. `check` confirms each file exists under the root; the approver reads what it says. See [evidence-pass](../evidence-pass/SKILL.md) and [verifier-pass](../verifier-pass/SKILL.md).
- **requirements-record** (stage 0) holds the project's gates and works out from git when each was fixed; RG16 carries a snapshot of them and RG17 the results. `check` fails a gate whose result was read before its own fixed date. That skill is not copied into this repository; its record here is `docs/requirements.md`.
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

For RG6, also record what the parity was run on ([SPEC.md](SPEC.md), RG6): `runtime` (e.g. `onnxruntime 1.20`, `litert`), `precision` (`fp32`, `fp16`, `bf16` or `int8`), `device` (`cpu`, a named phone or a named GPU) and `weights_sha256`, the SHA-256 of the weight file it ran on. Run the parity on the shipped weights, at the precision and on the runtime and device they ship to: a smoke-test parity on a tiny synthetic model on a CPU does not stand for them (see [ml-ci-smoke](../ml-ci-smoke/SKILL.md), step 3). `check` warns for each of the four that is missing and fails when `weights_sha256` is none of the RG5 weights' `sha256`. When an exported file ships (ONNX, or another non-checkpoint format such as .tflite), `weights_sha256` must be that exported file's hash: the safetensors or pickle checkpoint it came from fails.

If the project sets a quality floor (RG14, optional), write `quality_floor`: the metric, the minimum agreed before the test set was read, the value and the split. It is read on the locked test set, so the test-split rule above does not apply to it; `check` warns when `split` names no test split. Reading the floor is a test look: enter it in the project's test-look ledger first ([ml-lifecycle](../ml-lifecycle/SKILL.md#test-look-ledger)) and write its entry number as `look`.

For RG7, also record the calibration evidence ([SPEC.md](SPEC.md), RG7, "Calibration evidence"):

1. `calibration_data`: the content hash and split name of the calibration set. It must be held out from training and share no units with the test set. Never the test split: `check` fails a split when any word of its name starts with `test` (`test_set`, `locked test`, `testset`, `test1`, `testing`); `contest` and `latest` pass.
2. `matching` (detectors only): the IoU threshold and the matching rule used to call a detection correct.
3. `error_before` and `error_after`: the same calibration-error metric before and after the fit, each with a bootstrap interval, the count of independent units it resamples and, optionally, the `split` it was measured on; `check` warns when an error has no `split`, so record it. Measure both on data the fit did not see (a held-out part of validation, or a cross-fit), never the test split. For a classifier, use a debiased estimator, `ece-debiased` or `ece-sweep`; the plug-in binned ECE is biased on small sets (Kumar et al. 2019, arXiv:1909.10155; Roelofs et al. 2022, arXiv:2012.08668). For a detector, no debiased estimator is prescribed: name the metric with the score threshold it was computed above, and make that the release's own operating threshold, `calibration.threshold` (with threshold 0.48, `d-ece@0.48`), not a fixed value such as 0.3 for every detector. Kuzucu et al. 2024 (arXiv:2405.20459) show a fixed threshold biases comparisons between detectors, and propose LaECE with an IoU threshold tau = 0 (`laece0`, e.g. `laece0@0.48`) because D-ECE ignores localisation and depends on that threshold. LaECE with tau = 0 uses its own matching; `matching` still records the rule behind `threshold` and the other numbers.
4. `reliability_diagram`: the path of the diagram file, relative to the root.
5. `threshold_basis`: how the threshold was chosen and on which split. Never the test split.

`check` warns when any of these is missing and fails when one is malformed or names the test split. A record without the evidence fields still passes; show the warning to the owner. `check` also warns when `error_after.value` is not below `error_before.value`, when a value lies outside its own interval, when the two `units` differ, when an error has no `split`, when the two errors' splits differ, and when an error's `split` is the calibration split.

When field monitoring shows the calibration no longer holds for a phone model, site or season, the person who decides adds an entry to `stale` ([SPEC.md](SPEC.md), RG7, "Stale for a phone, site or season"); `check` warns for each entry.

For RG16 and RG17, run the requirements-record skill's `requirements.py fixed docs/requirements.md` (not copied into this repository) on full history (not a shallow clone) in the project repo, and paste its output into `requirements.gates`, with `requirements.path` set to the record. Then write `gate_results`, one result per gate by id, with the figure each gate's basis names, the `split`, the `read_on` day and, for a test split, the `look` entry number ([SPEC.md](SPEC.md), RG16 and RG17; requirements-record, step 4). When a result's figure comes from a file in the repository, name that file in the result's `source`, with a JSON Pointer to the figure when the file is JSON, so `check` confirms the figure was copied from it. Do not edit a pasted gate by hand. Its fingerprint covers the gate's rule fields only, not `fixed_commit`, `fixed_date` or `fixed_from`, and anyone can recompute it: an edited threshold fails plain `check`, but a moved `fixed_date` passes it. `check --git` (step 4) recomputes the dates from history and catches that; a signature (RG15) whose signed files include `release.json` covers the whole record once the publish plan's verify step checks it. A gate loosened since the paste resets its clock, so run `fixed` again. Without a record, RG16 only warns at review and fails at publish.

For RG18, write `valid_for`: what the results were measured on (`tested_on`), which intended conditions no result covers (`not_tested`), and what makes the results stop applying (`ends_when`). Take `tested_on` from the dataset card and the test split. It is optional, but show the user the note `check` prints without it ([SPEC.md](SPEC.md), RG18).

Done when `check` at the review stage lists no problem, the RG16 snapshot is the `fixed` output and each gate has its RG17 result. Approval is not needed yet.

### 4. Check

```bash
python scripts/release.py check release.json [--root DIR]
python scripts/release.py check release.json --git      # before publish, in the project repo on full history
```

The review stage fails, with every problem listed, on a missing or malformed field, an unknown field at any level, a pointed-to file that is missing under the root, absolute, outside the root or a directory, a weight hash or size that differs from the file on disk, a dataset card that does not contain the content hash, a pickle-only weight set, a parity difference above its tolerance, a parity `weights_sha256` that matches no shipped weight or that names a checkpoint while an exported weight ships, or a `quality_floor` that is malformed or whose value is below its minimum. RG14 warns when `split` names no test split or `look` is missing, and prints a note when the record has no `quality_floor`. URLs other than file:// are printed as "not checked". RG6 warns for each missing `runtime`, `precision`, `device` or `weights_sha256`. RG15 warns when the release has no `signature` and fails when one is present but malformed, or its bundle fails the path rules, is a URL, a weight, the model card or the record, or is not a JSON object with `mediaType`; `check` does not verify the signature itself. Three kinds of RG7 warning print, none a failure: a calibration whose `checkpoint_sha256` is none of the shipped weights' hashes, missing or doubtful calibration evidence, and each `stale` entry. RG16 fails on a snapshot gate whose fingerprint does not match its rule fields, a malformed gate, or a live record that loosened a gate or changed what it measures since the paste; it warns when the live record tightened, added or removed a gate, and a missing `requirements` warns at review and fails at publish. RG17 fails when a blocking gate has no result or misses it, a result names an unknown gate or another split, a value lies outside its interval, a `look` is malformed (or missing on a test split), or a result was read before its gate's `fixed_date` (on that day it warns); a non-blocking miss warns. Plain `check` trusts the snapshot's `fixed_commit` and `fixed_date`. Before publish, also run `check --git` in the project repo on full history: it recomputes them from git and fails when one differs or the history cannot give them (a bad `fixed_from`, a version git cannot read); with no git, on a shallow clone or with an uncommitted record it prints one `--git:` warning instead, so fix that and run it again. Show every warning to the owner with the record. A quality floor that passes does not approve the release; a person still decides in step 5.

Where the project has CI that runs, run `release.py check` there, with the project's smoke job ([ml-ci-smoke](../ml-ci-smoke/SKILL.md)) and its verifier-pass tests, so each release candidate is checked the same way every time. Where CI is not available (no runner, or its billing is failing), run the same three by hand and record the commands, exit codes and date beside the record. The ML Test Score gives a test run by hand, with its results documented and distributed, half the credit of an automated one (Breck et al. 2017, DOI 10.1109/BigData.2017.8258038); Google's MLOps maturity levels add automated CI/CD of the pipeline only at their top level ("MLOps: Continuous delivery and automation pipelines in machine learning", Google Cloud Architecture Center).

Done when `check` exits 0 at the review stage, or each problem is reported to the owner, the run is in CI or recorded by hand, and, before publish, `check --git` exits 0 with no `--git:` warning.

### 5. Approval and registry choice

Show the owner the record and the pass results it points to. Ask by multiple choice: approve or not, which registry (Kaggle Models, Hugging Face Hub, GitHub release, Drive folder) and whether it is public. There is no default registry. Write the approver's name and the date into `approval`, and the choice into `registry.target`, `registry.handle` and `registry.public`. An agent never approves.

Done when `check --stage publish` exits 0: approval, target, handle and `registry.public` present, and `dataset.terms_checked` true if the target is public.

### 6. Plan the publish

```bash
python scripts/release.py plan release.json --target kaggle
```

`plan` prints the commands and writes them to `publish-plan-<target>.sh`. It runs nothing. A person runs them after a yes for that upload; a command that can be written is no evidence that the registry will accept it. The plan has two phases. Phase 1 uploads the weights and the model card. The person then writes the returned revision or URL into the field the plan names, re-runs `check --stage publish`, and phase 2 uploads `release.json` last.

Sign the release before phase 1, after `check` passes at the review stage ([SPEC.md](SPEC.md), RG15). The tool is OpenSSF model signing, the `model_signing` CLI from [sigstore/model-transparency](https://github.com/sigstore/model-transparency) (v1.1.1, released 2025-10-10). The plan writes these steps; the commands below are for v1.1.1, from that repository's README at tag v1.1.1, section "Model Signing CLI". At v1.1.1 the provider option is spelled with an underscore, as in src/model_signing/_cli.py at that tag; the hyphenated `--identity-provider` is only in the unreleased main-branch README:

1. Copy exactly the files phase 1 uploads, the weights and the model card, into a folder of their own, at their paths relative to the root. The plan names it `sign-<version>`.
2. Sign that folder, writing the bundle beside `release.json`, outside the folder: `model_signing sign sign-<version> --signature model.sig`. With no other subcommand this is Sigstore keyless signing and opens an OIDC login; the identity used must be given again to verify.
3. Verify it before anything goes up: `model_signing verify sign-<version> --signature model.sig --identity IDENTITY --identity_provider PROVIDER`. Signing with a key or a certificate uses other subcommands and flags; follow the README for those.
4. Write `signature` into the record: the bundle path, the tool with its version (`model_signing 1.1.1`), the identity and, for keyless signing, `identity_provider`, which the plan then writes into the verify line. `check` confirms the bundle file is there, not that it is valid; the verify step is what checks it.
5. Phase 2 uploads the bundle beside `release.json`. Anyone who downloads the release can put the weights and the model card in a folder of their own, as in item 1, and run the same verify command.

A release without `signature` still passes `check`, with a warning; show it to the owner with the record.

Done when the plan file exists and, after both phases, the registry field is filled, the bundle has been verified and published beside `release.json` or the release is shown to the owner as unsigned, and the record is frozen.

### 7. Hand it on

Add the release to the project's model-dependabot manifest: weight hashes from RG5, data hash from RG4. Point the model card at the release version.

Write down how to roll back before anyone needs to. The ML Test Score asks for a quick, safe rollback to a previous model (Breck et al. 2017, Infra 7). With release records, rolling back is:

1. Keep every past `release.json` with its weights, in the registry and in the project. A rollback needs the previous record intact.
2. To roll back, move the registry pointer or tag, and the app or service that loads the model, back to the previous record's `model.version`. Use the weights that record names, and check their SHA-256 against it.
3. Never replace a published version in place. Mark the bad version deprecated or yanked in the registry, with a line saying why; its record stays as it was, since a published record is immutable.
4. Record who rolled back, when, why, and from which version to which, in the project's release log beside the records, not in the frozen `release.json`. Point the model-dependabot manifest back at the previous version's hashes.
5. A fix after a rollback is a new version with a new record, through steps 1 to 6 again.

Done when the manifest names the released weights by hash, or the gap is reported, and the project's rollback steps name the previous record's version, or there is none yet.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
