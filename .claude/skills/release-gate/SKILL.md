---
name: release-gate
description: Decides whether one model version is fit to ship by building and checking release.json, a single record of the code commit, data content hash, weight hashes and formats, export parity, calibration, evidence-pass and verifier-pass pointers, model card, licence, registry and the person who approved it, then writes (never runs) the two-phase publish commands for the registry the person chooses (Kaggle Models, Hugging Face Hub, GitHub release or a Drive folder). Use when the owner asks to release, ship the model, cut a release, publish the model, or "is this ready to ship".
---

# Release gate

Copied from the release-gate skill at agent-workspace bd7e2f9, cleaned for this public repository.

A release is one record, `release.json`, beside the files it describes. [SPEC.md](SPEC.md) defines its fields (RG1 to RG18, with RG4.1 and RG12.1; RG14 and RG15 are optional, RG16 and RG18 are required at publish and RG17 goes with RG16). [scripts/release.py](scripts/release.py) builds it, checks it and writes the publish plan. Worked example: this repository's `releases/*/release.json`, as-built records of the three published models (`releases/README.md`). D-FINE-L's record fails the review check on export parity; in a clone without the weight files, which are never committed, every record also reports them missing.

Two rules hold for every release:

- **No record, no release.** Nothing is uploaded, attached to an app or sent to anyone unless `check --stage publish` exits 0 on its record.
- **A published record is immutable.** The weights go up first; then `registry.revision` or `registry.url` is written once, the check runs again and `release.json` goes up last. After that nothing changes. A fix, a recalibration or a new export is a new version with a new record. On Kaggle Models every upload makes a new model version, so `release.json` lands in the version after the one `registry.revision` names; that is expected, and the record still names the version holding the weights.

## How it fits with the other skills

- **dataset-card** gives the content hash (DC1) that RG4 records and the terms (DC2) that RG4.1 confirms. `check` fails if the card on disk does not contain the hash. See [dataset-card](../dataset-card/SKILL.md).
- **evidence-pass** and **verifier-pass** results are cited by pointer (RG8, RG9): path, commit and date. `check` confirms each file exists under the root; the approver reads what it says. See [evidence-pass](../evidence-pass/SKILL.md) and [verifier-pass](../verifier-pass/SKILL.md).
- **requirements-record** (stage 0) holds the project's gates and works out from git when each was fixed; RG16 carries a snapshot of them and RG17 the results. `check` fails a gate whose result was read before its own fixed date. That skill is not copied into this repository; its record here is `docs/requirements.md`.
- **model-dependabot** watches the model after release. Its manifest takes the record's weight paths and SHA-256 values as `[[weights]]` and the data content hash as `[[datasets]] sha256` (this repository's manifests are in `models/dependabot/`).
- **field-trial** (not copied into this repository) tests the frozen model on data from another source before release; RG18 points to its result or says there is none.

## Steps

### 1. Gather the facts

Collect the code commit, the dataset content hash of the version the model was trained on, the weight files, the export parity report, the calibration record, the latest evidence-pass and verifier-pass results and the model card. Read each from its record, not from a report or a summary. Restricted data stays closed: the gate needs hashes and aggregates only. Find the project's failure plan too ([Failure plan](#failure-plan)), or name it as missing.

Before a public registry target (a public Kaggle model, a public Hugging Face repo, a public GitHub repo), read the dataset card's DC2 terms and record whether they allow it. Only if they do, set `dataset.terms_checked` to true. Data under restrictive terms usually rules a public target out.

Done when each of RG2 to RG11 has a source file and line, or is named as missing, the DC2 terms are read if a public target is possible, and the failure plan is found or named as missing.

### 2. Start the record

```bash
python scripts/release.py init --out release.json --model-id ID --version V \
    --code-commit SHA --dataset-sha256 HASH --weights model.onnx --model-card MODEL_CARD.md --licence LICENCE
python scripts/release.py hash release.json
```

`init` leaves every fact it was not given as null, so `check` fails on it. `hash` fills SHA-256, format and size for each weight file. Paths are relative to the root (the folder that holds `release.json`, or `--root DIR`).

Done when `release.json` exists and every listed weight file has a hash.

### 3. Fill the gates

Write each item by hand from the records found in step 1. Copy figures; do not round them. [SPEC.md](SPEC.md) gives each field's exact form, an example and the reason for it: open the item you are filling.

| Item | Write | Watch for |
| :-- | :-- | :-- |
| RG6 parity | The result, plus `runtime`, `precision`, `device` and `weights_sha256` | Run it on the shipped weights, at the precision and on the runtime and device they ship to; a smoke-test parity on a tiny model does not stand for them. When an export ships, `weights_sha256` is the exported file's hash, never the checkpoint's |
| RG7 calibration | A temperature (classifier), a Platt fit (detector), or `not_applicable` with the reason; then the evidence below | Nothing in it may come from the test split |
| RG8, RG9 | The evidence-pass and verifier-pass pointers | |
| RG14 floor (optional) | `quality_floor`: metric, minimum agreed before the test set was read, value, split and `look` | Reading it is a test look: enter it in the project's [ledger](../ml-lifecycle/RULES.md#test-look-ledger) first |
| RG16 gates | The output of the requirements-record skill's `requirements.py fixed docs/requirements.md` (here, `python tools/requirements_record.py fixed docs/requirements.md`), pasted into `requirements.gates`, with `requirements.path` | Run it on full history, not a shallow clone. Never edit a pasted gate; if one was loosened since, run `fixed` again |
| RG17 results | `gate_results`: one result per gate by id, with the figure its basis names, `split`, `read_on` and, on a test split, `look` | When the figure comes from a file in the repository, name it in `source`. A non-blocking gate may wait for a later release |
| RG18 limits | `valid_for`: `tested_on` from the dataset card and the test split, `not_tested`, `ends_when` and `field_trial` | See below |

**Calibration evidence (RG7).** `check` warns when any is missing:

1. `calibration_data`: content hash and split of a set held out from training that shares no units with the test set.
2. `matching`, detectors only: the IoU threshold and matching rule.
3. `error_before` and `error_after`: the same metric before and after the fit, on data the fit did not see, each with an interval over independent units and its `split` (an error with no `split` warns). For a classifier use `ece-debiased` or `ece-sweep`. For a detector name the metric at the release's own operating threshold, `calibration.threshold`, for example `d-ece@0.35`.
4. `reliability_diagram`: the diagram's path.
5. `threshold_basis`: how the threshold was chosen, and on which split.

When field monitoring shows the calibration no longer holds for a phone, site or season, the person who decides adds an entry to `stale`.

**The field trial (RG18).** `field_trial` points to the field-trial record, or is `none` with the reason; never the project's own test split under another name. A record that holds only the short form ("No independent source yet") is not a result: use `none`, and list the gap in `not_tested`. `check` does not read the file, so it would accept the pointer. A limited release for a supervised trial names use beyond the trial in `not_tested`, and the trial's end in `ends_when`.

Done when `check` at the review stage lists no problem, the RG16 snapshot is the `fixed` output, each blocking gate has its RG17 result, and each non-blocking gate without one is named to the user. Approval is not needed yet.

### 4. Check

```bash
python scripts/release.py check release.json [--root DIR]
python scripts/release.py check release.json --git      # before publish, in the project repo on full history
```

Each failure and warning names its RG item; SPEC.md says what sets it off. Fix every failure. Show the user every warning with the record, among them a calibration whose `checkpoint_sha256` is not a shipped weight, missing calibration evidence, and each `stale` entry.

What a pass does not show:

- Plain `check` trusts the pasted gate dates. `check --git` recomputes them from history. A `--git:` warning means it could not compare: fix the cause and run it again.
- `check` does not verify the signature itself; the plan's verify step does (step 6).
- A `quality_floor` that passes does not approve the release: a person still decides in step 5.

Run `release.py check` in CI with the project's smoke job ([ml-ci-smoke](../ml-ci-smoke/SKILL.md)) and its verifier-pass tests. Where CI is not available, run the same three by hand and record the commands, exit codes and date beside the record ([why](SPEC.md#where-the-checks-run)).

Done when `check` exits 0 at the review stage, or each problem is reported to the owner, the run is in CI or recorded by hand, and, before publish, `check --git` exits 0 with no `--git:` warning.

### 5. Approval and registry choice

Show the user the record and the pass results it points to. Where there is a field-trial record, compare its weights hash with RG5's: `check` does not read that file, so a trial of other weights would pass. Where the trial froze a refitting procedure instead of weights, compare the code commit. Open the file `field_trial` points to and see that it holds a Stage A result, not the short form. Where a manual gate says that each build type meets its own limits, go through the weights in RG5 one by one: name the limits for that type, and see that each has a result in `gate_results` that meets its threshold, read on or after its `fixed_date` (on the same day, confirm that the gate was committed first). A limit that was missed or has no result only warns, like a trial gate that is waiting, so set `met` to false if any limit of a shipped type is missed or has no result, and see that no id was dropped from the gate's description. Show the failure plan, or say that there is none. Ask by multiple choice: approve or not, which registry (Kaggle Models, Hugging Face Hub, GitHub release, Drive folder) and whether it is public. There is no default registry. Write the approver's name and the date into `approval`, and the choice into `registry.target`, `registry.handle` and `registry.public`. An agent never approves.

Done when `check --stage publish` exits 0: approval, target, handle and `registry.public` present, `dataset.terms_checked` true if the target is public, and the `schema_version` of 2 (RG1), `requirements` (RG16) and `valid_for` with its `field_trial` (RG18) that review only warned about.

### 6. Plan the publish

```bash
python scripts/release.py plan release.json --target kaggle
```

`plan` prints the commands and writes them to `publish-plan-<target>.sh`. It runs nothing. A person runs them after a yes for that upload; a command that can be written is no evidence that the registry will accept it. The plan has two phases. Phase 1 uploads the weights and the model card. The person then writes the returned revision or URL into the field the plan names, re-runs `check --stage publish`, and phase 2 uploads `release.json` last.

Sign the release before phase 1, after `check` passes at the review stage. The plan writes the sign and verify commands; [SPEC.md](SPEC.md#signing-steps) explains each step and the spelling of the flags. Verify the bundle before anything goes up, write `signature` into the record, and let phase 2 upload the bundle beside `release.json`.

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

## Failure plan

A rollback (step 7) answers a bad model. It does not answer a bad input, or a system that gives no answer. Write it in the project's `docs/failure-plan.md`: lines 1 and 2 before the model is frozen for testing, the rest before the release has users. Show it at approval (step 5). `check` does not look for it, so a missing plan or a missing rehearsal goes in `valid_for.not_tested` (RG18). Mark a line "not applicable" with a reason: an offline tool has no feed to lose, but it can still get an unreadable input.

If a build is already with users and there is no plan, write all five lines now. Lines 1 and 2 describe what that build really does, found by trying it, not what it should do. Tell its users about any gap that could mislead them. A rule added to close a gap belongs to the next version, which is tested with it.

1. **Bad input.** For each input: the allowed range, units and format, and what happens when it is missing, late, impossible, cut short, unreadable, or readable but the wrong kind of thing: refuse, ask again, correct, or go on without it. Prefer refusing to guessing. Say what the user sees after a failure: an earlier answer must not stay on show beside the new input. Each of these rules changes an answer, or whether one is given, so it must have been in the version that was tested; adding one later starts a new trial (the field-trial skill, step 3). One flood-warning system checks and corrects its river readings before every forecast, because gauges and people both make errors (Nevo et al. 2022, DOI 10.5194/hess-26-4013-2022).
2. **Old input.** How old an input may be and still be used, and how the user can see its age. One hospital system allowed 3 hours (Pou-Prom et al. 2022, DOI 10.3389/fdgth.2022.932123).
3. **No answer.** What users do meanwhile, usually the way they worked before; who tells them it is down and when it is back. Silence must not look like "nothing found".
4. **Who finds out.** How a failure reaches a named person, a run that finishes with no output included.
5. **Rehearse it once.** Feed a bad input and stop the system, and see that the user is told and the named person hears.

Done when each line has an answer or a reason, and the rehearsal's date and result are written down.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
