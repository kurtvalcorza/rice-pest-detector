---
name: ml-lifecycle
description: Map of an ML engineering (MLOps) workflow, stage by stage, naming the skill or tool that owns each stage and the content hash that links them. Use when starting or auditing an ML project, when the owner asks "what are we missing", "what's our MLOps", "what do we use for X", or before deciding which skill a piece of ML work belongs to.
---

# ML lifecycle

Copied from the ml-lifecycle skill at agent-workspace 9b53a6b, cleaned for this public repository.

This is an index, not a method. Each stage names the skill or repo that holds the method; load that one to do the work. This version of MLOps is light on automation and heavy on evidence: every claim traces to a record, test sets are locked, and a check only counts once it has caught a planted fault.

## Stages

| Stage | Question it answers | Owner | In this repository |
| :-- | :-- | :-- | :-- |
| 1. Data | Which data, under what terms, with what known faults? | [dataset-card](../dataset-card/SKILL.md) | `docs/dataset-card.md` |
| 2. Labels | How many labels are wrong, and which? | [label-audit](../label-audit/SKILL.md) | `docs/label-audit-2026-12-18.md` |
| 3. Compute | Where does training run, reproducibly? | the project's training notebooks, run on a hosted GPU | `notebooks/` |
| 4. Tracking | Which run used which data, code and settings, and what did it score? | run records, kept local by default | `runs/` |
| 5. CI smoke | Does the pipeline still run end to end before a GPU hour is spent? | [ml-ci-smoke](../ml-ci-smoke/SKILL.md) | `tests/test_pipeline_smoke.py` |
| 6. Code checks | Does the code do what it claims? | [verifier-pass](../verifier-pass/SKILL.md) | `docs/verifier-pass/README.md` |
| 7. Claim checks | Do the results support what we say about them? | [evidence-pass](../evidence-pass/SKILL.md) | `docs/evidence-register.md` |
| 8. Release | Is this model fit to ship, and where is it published? | [release-gate](../release-gate/SKILL.md) | `releases/*/release.json` |
| 9. Upstream watch | Has anything the model depends on been withdrawn, relicensed or found vulnerable? | model-dependabot | `models/dependabot/` |
| 10. Field | How does it do on real users' photos, and when must it be retrained? | [field monitoring design](designs/field-monitoring.md) | `docs/designs/field-monitoring.md` (design only) |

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

## Hyperparameter search

Hyperparameter search (HPO) is not a stage of its own: each trial is a training run, so it runs under Compute (3) and is recorded under Tracking (4). Its risk lands in Claim checks (7). Picking the best of many trials on one validation set partly picks the luckiest one, the same mechanism as repeated test looks one level down. The rules:

1. **Write the search down first.** Before the first trial, commit to the project's decision log: the search space, the trial budget, the objective (which validation figure, on which split, grouped by which unit), the pruning rule and the rule that picks the winner. A search widened after seeing results is a second search; record both.
2. **Score inside grouped folds.** Score each trial on cross-validation folds grouped by the dataset's independent unit (family, session, sample), the same grouping as the split. Rank trials by the fold mean and report the spread across folds. Never use the test split.
3. **Count every trial.** Report how many configurations ran, pruned and failed ones included. A winner from N trials is a selection over N, and the report says so.
4. **Reproduce the winner.** Rerun the chosen setting and the default setting on at least three seeds each, paired by seed. The gain counts only if it is larger than the seed spread; until then evidence-pass grades it no higher than level 1.
5. **Then the test look, once.** After the winner is fixed, through the project's look ledger, as for any other model.

**Tooling.** Optuna with local SQLite storage, its version pinned in the project and its sampler seeded. Log each trial as a run tagged with the study name, trial number and dataset content hash. Nothing goes to a hosted dashboard without the owner's yes. A pruner that stops slow starters early favours fast learners; name it in the search record. Estimate trials × GPU hours per trial before asking for GPU time.

**Status.** This repository runs no search; its models were tuned by hand or use defaults.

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

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
