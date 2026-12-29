---
name: ml-lifecycle
description: Map of an ML engineering (MLOps) workflow, stage by stage, naming the skill or tool that owns each stage, the content hash that links them, and how much of each stage a project needs at its tier (explore, demo, validated release). Use when starting or auditing an ML project, when the owner asks "what are we missing", "what's our MLOps", "what do we use for X", or before deciding which skill a piece of ML work belongs to.
---

# ML lifecycle

Copied from the ml-lifecycle skill at agent-workspace bd7e2f9, cleaned for this public repository.

This is an index, not a method. Each stage names the skill or repo that holds the method; load that one to do the work. This version of MLOps is light on automation and heavy on evidence: every claim traces to a record, test sets are locked, and a check only counts once it has caught a planted fault.

## Pick a tier

Pick the tier by who relies on the result, not by how good the model is. Write it in the project's decision log, and move up before the new audience gets anything.

- **Tier 0, explore:** only the project team sees the results, and nobody acts on them.
- **Tier 1, demo:** someone outside the team tries the model, and is told not to act on its answers.
- **Tier 2, validated or field release:** someone acts on the answers, or a performance figure is published or given to someone else as evidence.

| Stage | Tier 0, explore | Tier 1, demo | Tier 2, validated or field |
| :-- | :-- | :-- | :-- |
| 0. Requirements | skip | light: users, use, out of scope, and the few gates the demo must meet; the rest `blocking = false` | required |
| 1. Data | light: terms (DC2), independent unit (DC4) and splits (DC6) | required | required |
| 2. Labels | skip | light: check metadata labels against the files | required |
| Model choice | light: one simple baseline | light depth; full depth if the comparison itself is shared | required, at full depth |
| 3. Compute | light: any runtime | required | required |
| 4. Tracking | light: keep the run folders | light: every run's config carries the content hash | required |
| 5. CI smoke | skip | required | required |
| 6. Code checks | light: test that no unit crosses a split | light: the rules about splits, labels and refusals | required |
| 7. Claim checks | skip | light: every figure the viewers see | required |
| Field trial | skip | light: write `none` with the reason (RG18) | required; with no independent source, write `none` with the reason (RG18), and the approver decides |
| 8. Release | skip: nothing leaves the team | light: a full record, with `not_applicable` and `none` where the spec allows them | required |
| 9. Upstream watch | skip | light: licences and known faults, checked once | required |
| 10. Field | skip | skip | required: decide what will be recorded before launch |

**Skip** means not done, with no reason needed. **Light** means only what the cell says. **Required** means the owner's full method. A tier lowers the work, never these rules:

- Data terms (DC2) hold from the first file opened.
- Splits are by independent unit from the first model, and a locked test split has a [ledger](RULES.md#test-look-ledger) from its first look. Neither can be repaired later: a test set used freely while exploring is not a test set at Tier 2.
- Nothing leaves the team or goes to a registry without a release record that passes `check --stage publish` ([release-gate](../release-gate/SKILL.md)). Tier 1 makes that record shorter, not optional.
- A result keeps the tier it was made at. Moving up means doing the higher tier's work, not relabelling the old result.

## Stages

| Stage | Question it answers | Owner | In this repository |
| :-- | :-- | :-- | :-- |
| 0. Requirements | Who will use it, for what, and what counts as done? | the requirements-record skill (not copied into this repository). Before data work starts, record the intended users and use, the accuracy and latency gates and what counts as done. CRISP-ML(Q) begins with business and data understanding, success criteria included (Studer et al. 2021, arXiv:2003.05155) | `docs/requirements.md`, drafted on 2026-12-19, after training, from the README's gate tables; no record was made before data work |
| 1. Data | Which data, under what terms, with what known faults? | [dataset-card](../dataset-card/SKILL.md) | `docs/dataset-card.md` |
| 2. Labels | How many labels are wrong, and which? | [label-audit](../label-audit/SKILL.md) | `docs/label-audit-2026-12-18.md` |
| Model choice | Which model, and does it beat a simple one? | the model-comparison skill (not copied into this repository); see "Model choice" below | "Wave 2" in `docs/evaluation-record.md` |
| 3. Compute | Where does training run, reproducibly? | the project's training notebooks, run on a hosted GPU | `notebooks/` |
| 4. Tracking | Which run used which data, code and settings, and what did it score? | run records, kept local by default | `runs/` |
| 5. CI smoke | Does the pipeline still run end to end before a GPU hour is spent? | [ml-ci-smoke](../ml-ci-smoke/SKILL.md) | `tests/test_pipeline_smoke.py` |
| 6. Code checks | Does the code do what it claims? | [verifier-pass](../verifier-pass/SKILL.md) | `docs/verifier-pass/README.md` |
| 7. Claim checks | Do the results support what we say about them? | [evidence-pass](../evidence-pass/SKILL.md) | `docs/evidence-register.md` |
| Field trial | Does it still work on data from elsewhere, and in real users' hands? | the field-trial skill (not copied into this repository); see "Field trial" below | none run |
| 8. Release | Is this model fit to ship, and where is it published? | [release-gate](../release-gate/SKILL.md); its check includes that each requirements gate was fixed before its result was read | `releases/*/release.json` |
| 9. Upstream watch | Has anything the model depends on been withdrawn, relicensed or found vulnerable? | model-dependabot | `models/dependabot/` |
| 10. Field | How does it do on real users' photos, and when must it be retrained? | [field monitoring design](designs/field-monitoring.md); retraining: [the rules](RULES.md#retraining-after-use) | `docs/designs/field-monitoring.md` (design only) |

## Rules with no skill of their own

| Open this section | When |
| :-- | :-- |
| [Test-look ledger](RULES.md#test-look-ledger) | Before anything is scored on a locked test split |
| [Hyperparameter search](RULES.md#hyperparameter-search) | Before the first trial of a search, or when comparing seeds |
| [Rerunning an evaluation](RULES.md#rerunning-an-evaluation) | When a result is run again to see whether it repeats |
| [Retraining after use](RULES.md#retraining-after-use) | When people already act on the model's answers, or earlier choices decided which cases have outcomes |

## The thread: one content hash per data version

Stages link through the dataset's content hash (dataset-card DC1): a hash over every file's own hash and its split. The run config records it (4), evidence-pass traces claims to it (7), the release record and model card cite it (8) and model-dependabot lists it as `[[datasets]] sha256` (9). A relabel or rebuild makes a new hash, so a result always names the data version it came from.

### One hash, several names

| Where | Name of the dataset content hash |
| :-- | :-- |
| dataset card | DC1 content hash |
| this repository's run config (`runs/*/config.json`) | `manifest_sha256` |
| release record | `dataset.content_sha256` (release-gate RG4) |
| model-dependabot manifest | `[[datasets]] sha256` |

All are the same 64-hex SHA-256 of the version the model was trained on. A project with another key name lists it in its dataset card.

## Inputs the release needs from the project

Stage 8 gathers, it does not produce: the model card, the calibration record and the export parity report are outputs of the project's own training and export code. A project without one records it as `not_applicable` with a reason, or reports it missing. Stage 1 likewise needs the project to have a manifest builder that writes the content hash; without one, the dataset card reports that and waits.

## Model choice

Model choice comes after Labels (2) and before Compute (3). It has no number, because other documents cite the stages by number, and it is skipped, with the reason in the decision log, when the model is already fixed. The model-comparison skill (not copied into this repository) owns the method. The risk is the one [hyperparameter search](RULES.md#hyperparameter-search) carries: the best of many models on one set is partly the luckiest, so choose on one set of units and report on another.

## Field trial

Like Model choice, this row has no number. The field-trial skill (not copied into this repository) owns the method, for any kind of model. It has two stages on either side of Release (8): an independent test on units from a source that gave no training data, before release; and a supervised trial with the intended users, after a limited release and before wider use. A project without an independent source records that gap in its release record (release-gate RG18) instead of passing its own test split off as one. Field monitoring (10) does not replace it: monitoring counts what the system did, and mostly cannot say whether the answers were right.

## Inputs from a live system

The stages above suit a model whose user hands it one input. A model fed by records, sensors or another service can fail in ways its test split never shows. Four checks cover that, each in the skill that owns its stage: every input is known when the answer is given (Data, [dataset-card](../dataset-card/SKILL.md) DC6); the model runs unseen by users on live inputs before it is frozen, and before the locked test look where possible (the field-trial skill's silent run); a plan says what happens when an input is bad, written before the model is tested, and when no answer comes ([release-gate](../release-gate/SKILL.md#failure-plan)); and the [retraining rules](RULES.md#retraining-after-use) hold before it is retrained. The first applies to tables, series and text as much as to live feeds.

## Where things live

| Layer | Where | What |
| :-- | :-- | :-- |
| Method | these skills | how an ML project is run |
| Practice | each project repo | its CI job, dataset card, label decisions, `release.json`, model card, run records |
| Tools | their own repos | model-dependabot, for the upstream watch |

A public project repo carries its own copy of what it runs (a generator, a workflow) and names the skill version it adopted, so drift can be found. These copies name theirs in the line under each title.

## Standing rules for every stage

- Data stays under its terms: what may move between tools, repos and registries is set by the dataset card's DC2, not by this map. Rows and images never move without it. Read the project's data rules first.
- Tracking and dashboards are local by default; nothing syncs to a hosted service without the owner's yes.
- A missing stage is reported as missing, not filled with a guess. Name it here as planned until its skill exists.
- Every look at a locked test split goes in the project's [test-look ledger](RULES.md#test-look-ledger).

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
