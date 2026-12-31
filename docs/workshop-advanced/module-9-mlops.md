# Module 9. Operate: the MLOps stages around a model (about 90–120 minutes)

Modules 6 to 8 were about code. This module is about everything around a trained model: the data it learnt from, its labels, its runs, its checks, its release and what happens after. MLOps is the practice of bringing a model into production and operating it there ([Kreuzberger et al., 2023](https://doi.org/10.1109/ACCESS.2023.3262138)), and practitioners report problems at every stage of that workflow ([Paleyes et al., 2022](https://doi.org/10.1145/3533378)). You follow one thread through the stages, from requirements to the field, using this repository's real records from its December 2026 MLOps run, and at each stage you check one record against another yourself. You train nothing and download no data.

**Passing tests show that the code does what its written contract says. They do not show that the model is accurate, validated in the field or suitable for decisions about crops.** This repository is a teaching demo; nothing here has been validated in the field. The records you read say the same, and a complete set of records does not change it.

## Before you start

This module stands on its own, but it is easier after [Modules 6 and 7](README.md): it reuses the words *planted bug*, *mutation check* and *evidence*. **You need** [Git](../setup.md#git), [`uv`](../setup.md#uv-and-spec-kit) and your clone of this repository. You do not need a GPU, the dataset, model weights, Flutter or a GitHub account. A [coding agent](../setup.md#an-ai-coding-agent) is needed only for step 12.

**Agents.** Any coding agent you are allowed to use works. Where this page names agents, it names them only as examples, in alphabetical order (for example Antigravity, Claude Code, Codex). Naming them is not a recommendation or an endorsement; see the note in [setup.md, "An AI coding agent"](../setup.md#an-ai-coding-agent).

**The commands** run from the root of your clone, and are the same in PowerShell and in bash. Nothing here changes a file in your clone. Keep your notes in `../agents-practice/advanced-evidence/m9/trace.md`: for each step, the command, its output and one sentence on what it shows.

**Tested with:** Windows 11, 2026-12-19, `uv` 0.13.15 and Git. The optional PyTorch step was run in an environment with `requirements.txt` installed (CPU-only PyTorch). Steps 2 and 12 were run on 2026-12-22, on Linux and on Windows 11 (PowerShell 7.7.1, `uv` 0.14.0), with the same results. Step 5, and the expected results of steps 6, 7, 9 and 12, were added or checked again on 2026-12-30, on Windows 11. For step 12, one fresh Claude Code session on each system was given the page's prompt; no other agent has been tried, and yours may answer differently. If a step differs from the page, please tell us (see [Getting help](../workshop-setup.md#getting-help)).

## What you will learn

- **MLOps as a chain of records.** Each stage leaves a file that the next stage cites. You can check a claim by following the chain, without trusting anyone's summary of it.
- **One content hash per data version.** The split manifest's hash ties the data to every run, test look and release that used it. A relabel or a rebuild makes a new hash.
- **Data is engineered, and tested.** Getting, cleaning, grouping and splitting the photos decided what the test scores mean. A mistake there can be counted, and a test on the data files stops it coming back.
- **Labels are evidence too.** A model disagreeing with a label is a question for an expert, not a correction.
- **A better score is not yet a better model.** Repeat both models with several training seeds, and look at the interval before you name a winner.
- **A check counts once it has caught something.** The code checks plant bugs, and a known defect was pinned by a test until it was fixed.
- **The work follows the risk.** A project does more of each stage as more people rely on its results.
- **A release is a record that can fail.** One of the three published models fails its release check, and the record says why.
- **Seven reusable skills.** This repository carries copies of the skills its run was checked with, in [`.claude/skills/`](../../.claude/skills/ml-lifecycle/SKILL.md) and, byte for byte the same, in `.agents/skills/`. Your agent can read them.

## The stages

The map is the [ml-lifecycle skill](../../.claude/skills/ml-lifecycle/SKILL.md). Each stage names the skill that holds its method and the record it left here:

| Stage | Question | Record in this repository | Step |
| :-- | :-- | :-- | :-- |
| 0. Requirements | Who is it for, and what counts as done? | [requirements.md](../requirements.md) | below |
| 1. Data | Which data, under what terms? | [dataset-card.md](../dataset-card.md), `data/` | 1, 2 |
| 2. Labels | Which labels may be wrong? | [label-audit-2026-12-18.md](../label-audit-2026-12-18.md) | 4 |
| Model choice | Which model, and is it really better? | [evaluation-record.md](../evaluation-record.md), "Wave 2"; `docs/kaggle-runs/` | 5 |
| 3. Compute | Where does training run? | `notebooks/` | 6 |
| 4. Tracking | Which run used which data? | `runs/` | 3 |
| 5. CI smoke | Does the pipeline still run? | `tests/test_pipeline_smoke.py` | 6 |
| 6. Code checks | Does the code do what it claims? | [verifier-pass/README.md](../verifier-pass/README.md) | 7 |
| 7. Claim checks | Do the results support what we say? | [evidence-register.md](../evidence-register.md) | 8 |
| Field trial | Does it work on data from elsewhere, and in users' hands? | none run | 9, 10 |
| 8. Release | Is this model fit to ship? | `releases/*/release.json` | 9 |
| 9. Upstream watch | Has anything it depends on changed? | `models/dependabot/` | 10 |
| 10. Field | How does it do on real photos? | [designs/field-monitoring.md](../designs/field-monitoring.md) | 10 |

Model choice and Field trial have no number because other documents cite the stages by number.

**Stage 0 comes first.** Who the model is for and what counts as done are written before any data work. Process models for machine learning start there too: CRISP-ML(Q) runs from defining the scope, with business and data understanding together, to maintaining the deployed model ([Studer et al., 2021](https://doi.org/10.3390/make3020020)). Open [requirements.md](../requirements.md) and read its first lines and its change log. It was drafted on 2026-12-19, after training, from rules the README already held, and it says that git cannot show those rules were written before the first test looks. A record made late is still useful; it has to say that it is late.

**How much of each stage?** That depends on who relies on the result, not on how good the model is. The skill has three tiers:

| Tier | Who relies on it | What it asks for |
| :-- | :-- | :-- |
| 0. Explore | Only the project team, and nobody acts on it | Data terms, the right unit and an honest split; most other stages wait |
| 1. Demo | Someone outside the team tries it, and is told not to act on its answers | A lighter version of most stages, and a short release record |
| 2. Validated or field | Someone acts on the answers, or a performance figure is published as evidence | Every stage in full |

Some rules hold in every tier, because they cannot be repaired later: the data's terms, splits by independent unit, and a log of every look at the test photos. Before you go on, write in `trace.md` which tier you would give this repository, and why. Reflection question 8 has our answer.

## Step 1. Data: check the card's hash against the manifest (10 minutes)

A dataset card is documentation that lets the people who use a dataset understand what its creators made, in the spirit of datasheets for datasets ([Gebru et al., 2021](https://doi.org/10.1145/3458723)). Open the [dataset card](../dataset-card.md) and read its first table, "Identity and version (DC1)". The content hash there is meant to pin one version of the data: the split manifest in `data/`. Do not trust it; recompute it.

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py hash data/split_manifest.json
git grep -n b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996 -- docs/dataset-card.md
```

`records.py hash` uses the same rule as `_sha256_json` in `src/rice_pest_detector/train.py`, without importing PyTorch.

**Expected:** the first command prints `b330c4a27e396da17fe2f4f47e80c29a059d0455f52c7199fa262b464ced5996`. The second finds it five times in the card: line 13 (DC1), and lines 169 to 172 (the change log: version 2.0.0, split v2, and the 2.0.1, 2.0.2 and 2.0.3 card editions, which changed no data). The card describes the data you have. Read the card's "What the hash covers": it is a hash of the manifest's content, not of the file's bytes, so reformatting the file would not change it.

## Step 2. Data engineering: see how the photos became a dataset (15 minutes)

A hash pins a dataset; it does not make it a good one. Data engineering is the work before training that gets the data, cleans it, joins it and tests it. It is easy to undervalue: interviews with 53 AI practitioners found that data problems set off "data cascades", compounding harm downstream, which were common, slow to show and often avoidable ([Sambasivan et al., 2021](https://doi.org/10.1145/3411764.3445518)). Here is that work in this repository. Read the [data README](../../data/README.md) next to this table:

| Job | What was done here | Where |
| :-- | :-- | :-- |
| Get the data | The Zenodo archive is pinned by size, MD5 and SHA-256, and every image is checked against its own SHA-256, recorded in the manifest. A mismatch stops the run. | `src/rice_pest_detector/fetch.py` |
| Convert it | Polygons in 652 label files became bounding boxes, and YOLO labels became COCO JSON. No class changed. | `labels.py` and `manifest.py` in the same `src/` folder |
| Leave out what is broken | One photo family had an image with no label file. It is excluded by name, with the reason. | `data/exclusions.json` |
| Group what belongs together | An original photo and its augmented copies are one *family*. Near-duplicate families, and families shot one after another (a *capture session*), go in one group, and a group is never split. | `families.py`, `dedup.py`, `sessions.py`, `split.py`, in the same folder |
| Test the data | Tests read the committed data files themselves, not synthetic ones. | `tests/test_committed_split.py` |

The fourth row was learnt the hard way. The first split, v1, is kept frozen in `notebooks/split-v1/`; `data/` holds its replacement, v2. Split v1 grouped look-alike photos but not photos taken one after another, which show the same tray. The filenames carry the shooting order, so you can count what went wrong without a single photo. Count v1, then v2:

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py straddle notebooks/split-v1/data/split_manifest.json
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py straddle data/split_manifest.json
```

**Expected:** for v1:

```text
camera number: 568 of 1191 neighbouring pairs are in different splits
   first: img_0731 (train), img_0732 (val)
19-digit ID: 93 of 219 neighbouring pairs are in different splits
   first: 6095710224539913193 (train), 6095710224539913194 (val)
timestamp: 40 of 87 neighbouring pairs are in different splits
   first: 20251107_142740 (val), 20251107_142743 (train)
total: 701 of 1497
```

For v2, all three counts are 0 and the last line is `total: 0 of 1497`. So in v1 almost half of the neighbouring pairs had one photo in one split and the next photo in another, and a model could be tested on a tray it had trained on. Counted by whole capture session it is worse: 248 of the 252 v1 test photos share a session with a training photo ([evidence register](../evidence-register.md), J1). Splitting related data at random can make errors look smaller than they are; keeping related items in one block is the recommended remedy ([Roberts et al., 2017](https://doi.org/10.1111/ecog.02881)). Remember this count in step 3: the published models were trained on v1.

Now run the tests that keep v2 that way:

```bash
uv run --no-project --python 3.12 --with pytest python -m pytest tests/test_committed_split.py -q -p no:cacheprovider
```

**Expected:** ten dots, `..........`, and exit code 0. A code test asks whether the split function works; these ask whether the files you train on are right. A study in one company found that adding data validation was an effective way to test a system built on machine learning ([Lwakatare et al., 2021](https://doi.org/10.48550/arXiv.2103.04095)).

**What engineering could not fix.** Read "Known confounds (DC7)" and "Gaps and known errors (DC8)" in the [dataset card](../dataset-card.md). No photo is free of pests, the capture metadata is blank, and joining look-alikes and sessions chained 608 families, 36% of all families, into one group that is only ever trained on. Code cannot recover what was never collected; the card can say so.

**At a larger scale.** This dataset is one download, built by one command, so a script and a manifest are enough. Teams whose data arrives every day, from many sources, add tools for scheduling, storage and monitoring. The jobs in the table stay the same.

## Step 3. Tracking: follow the hash to the runs and releases (10 minutes)

The published models were not trained on this version. They were trained on split v1, which is frozen in `notebooks/split-v1/`. Hash it, then find every record that cites that hash:

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py hash notebooks/split-v1/data/split_manifest.json
git grep -l d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061 -- runs releases data
```

**Expected:** `d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061`, then 12 files: `data/test_looks.json`, the three `releases/*/release.json`, `runs/README.md`, four `runs/run-*/config.json` and three `runs/run-*/test_metrics.json`. That list is the thread: each run's configuration, each test look and each release names the data version it came from. The dataset card says the same in words: the published models were trained on v1, which let capture sessions cross splits, and no model has been trained on v2 yet. That matters: when training and test data are not cleanly separated, the test score does not show how the model would do on new data ([Kapoor & Narayanan, 2023](https://doi.org/10.1016/j.patter.2023.100804)).

## Step 4. Labels: read a suspect and its decision (10 minutes)

The [label audit](../label-audit-2026-12-18.md) ran the three published models over the v1 validation and test photos and listed every place where they disagree with a label. Read the top validation row:

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py suspect 1
git grep -n "No label is changed" -- docs/decisions.md
```

**Expected:** row 1 is a `missed_label` in `val`: all three models (`models_agreeing: 3`) found a `RBB_FEMALE` at score `0.949` where no label is. The second command finds line 26 of the decision log, which ends: "No label is changed until a pest expert adjudicates the ranked list, and no test-split metric was computed." So the row is a question, not an error: maybe an insect nobody labelled, maybe something else. Only the expert's answer turns it into a correction, and that answer would make a new data version with a new hash (step 1). Flags earn that caution. In the test sets of ten widely used datasets, at least 3.3% of labels were wrong on average, but human reviewers confirmed only 51% of the candidates an algorithm flagged ([Northcutt et al., 2021](https://doi.org/10.48550/arXiv.2103.14749)). ImageNet's reassessed labels were made the same way round: a diverse set of models proposed labels, and people annotated ([Beyer et al., 2020](https://doi.org/10.48550/arXiv.2006.07159)). The [label-audit skill](../../.claude/skills/label-audit/SKILL.md), "Rules that hold throughout", says why the agent ranks and a person decides.

## Step 5. Model choice: is the best score really the best model? (10 minutes)

Three detectors were trained here, and r50-v5 became the demo model under rules written before the results. The published validation figures put RF-DETR-M slightly ahead on count accuracy (0.846 against 0.834). Does that make it the better counter? A training run depends on its random seed, so one run per model cannot say. Three seeds of each model are on record, on the same 253 validation photos. **First write your guess in `trace.md`:** which model counts better, and how sure are you? Then compare them, seed by seed:

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py seeds
```

**Expected:**

```text
validation count accuracy, one pair per training seed
seed 20261013: r50-v5 0.810, RF-DETR-M 0.834, difference -0.024
seed 20261114: r50-v5 0.846, RF-DETR-M 0.830, difference +0.016
seed 20261115: r50-v5 0.814, RF-DETR-M 0.822, difference -0.008
mean difference -0.005, 95% interval -0.055 to +0.044 (3 pairs)
with 6 pairs and the same spread: mean +/- 0.021
with 10 pairs and the same spread: mean +/- 0.014
```

(These figures are not directly comparable with the published 0.834 and 0.846. All three runs here count at one fixed threshold, while the published figures chose the threshold again inside five folds. Seed 20261013 is also the published models' seed trained again on Kaggle, and the same seed on another machine does not give exactly the same model.)

The sign changes from seed to seed, and the interval runs from RF-DETR-M 5.5 points ahead to r50-v5 4.4 points ahead. So these runs do not show that either model counts better. That is not the same as showing they are equal: with three pairs, the interval is too wide to see a difference of a few points.

The last two lines ask what more runs would buy. If the differences kept the same spread, ten pairs would narrow the interval to less than a third of its width. Comparisons of learning algorithms need several runs that vary the sources of randomness, and pairing them helps ([Bouthillier et al., 2021](https://doi.org/10.48550/arXiv.2103.03098)). The [shared rules](../../.claude/skills/ml-lifecycle/RULES.md#hyperparameter-search), rule 4, set the bar used here. Read the pairs with a two-sided 95% paired t interval, not a bootstrap, which is too narrow for so few pairs. With fewer than six pairs, report the comparison but do not claim a gain, even if the interval leaves out zero. From six pairs on, call a gain stable only if the interval leaves out zero.

Two limits. These runs used split v1, so step 2's problem applies to both models. And the interval covers the training seed only, on one set of photos; other photos could give another answer. Now find claim J5 in the [evidence register](../evidence-register.md): it holds the next comparison, on split v2, with the prediction written before the runs. The result came on 31 December 2026: r50-v5 was 2.9 points ahead, with a 95% interval of −0.3 to +6.1, so again neither model is shown to count better. Claim J1, in the same register, has the other result: on sessions it had not seen, the r50-v5 recipe averages 0.777, against 0.834. Read that gap with care: the two validation sets hold different photos, and 0.834 is one run while 0.777 is the mean of three. It is still the fairer figure to quote, because no session is shared, and that is why step 2 matters. It says nothing yet about new traps, new places or phone photos.

## Step 6. Compute and CI smoke: does the pipeline still run? (10 minutes)

Training ran on hosted GPUs from the notebooks in `notebooks/`; that costs money and time, so a broken pipeline should be found before it. The smoke test does that on a CPU, with synthetic photos, on every push. See how CI runs it:

```bash
git grep -n test_pipeline_smoke -- .github/workflows/tests.yml
```

**Expected:** two lines. Line 40 runs the main suite with `--ignore=tests/test_pipeline_smoke.py`; line 56 runs `python -m pytest -q --durations=5 tests/test_pipeline_smoke.py` as its own step, "Pipeline smoke test (synthetic data, CPU)". Read the docstring at the top of `tests/test_pipeline_smoke.py`: generate, build the manifest, train a tiny model for 30 epochs, check that it learned (the loss falls, no weight is NaN, validation mAP50 reaches at least 0.5), export, check parity. It proves the chain runs and learns on easy synthetic data. It says nothing about accuracy on real photos.

**Optional, needs PyTorch.** If you have installed `requirements.txt` ([setup.md, Python tools and tests](../setup.md#python-tools-and-tests)), run it yourself. It downloads nothing beyond that install.

```bash
python -m pytest -q tests/test_pipeline_smoke.py
```

**Expected:** four dots, `....`, and exit code 0: all four smoke tests passed. The repository's `pyproject.toml` already adds `-q`, so with a second `-q` pytest prints no summary line. To see an exit code: `echo $?` in bash, `$LASTEXITCODE` in PowerShell.

## Step 7. Code checks: follow a defect from found to fixed (10 minutes)

Open the [verifier pass report](../verifier-pass/README.md) and read "Defects found". F4 says that `build-apk.yml` used GitHub Actions by tag, not by commit. A tag can be moved to other code; a commit cannot. GitHub's own guidance is to pin actions to a full-length commit SHA, because "a tag can be moved or deleted if a bad actor gains access to the repository storing the action" ([GitHub, n.d.](https://docs.github.com/en/actions/reference/security/secure-use)).

The defect was not fixed on the day it was found. It was pinned by a test marked as a *strict* expected failure: with `strict=True`, an unexpected pass fails the test suite ([pytest, n.d.](https://docs.pytest.org/en/stable/how-to/skipping.html#strict-parameter)). So nobody could fix the defect and leave the note about it behind. See the day it was fixed, then run the test as it is now:

```bash
git show 1a14d6a -- tests/test_action_pins.py
uv run --no-project --python 3.12 --with pytest python -m pytest tests/test_action_pins.py -q -p no:cacheprovider
```

**Expected:** the first command shows the lines that marked `build-apk.yml` as a known failure being removed (lines starting with `-`), in the same commit that pinned its actions. If git says `bad object` or `unknown revision`, your clone is shallow: run `git fetch --unshallow` once and try again. The second prints 21 dots and exit code 0. The same test now guards the fix: an action used by tag again would fail it. One of the tests plants that fault, by turning a real pin into a tag, to show that the checker notices.

Then read "Mutation testing" in the same report. Mutation testing plants small changes in the code and counts how many the tests catch ([DeMillo et al., 1978](https://doi.org/10.1109/C-M.1978.218136); [Jia & Harman, 2011](https://doi.org/10.1109/TSE.2010.62)). Before this pass's tests, at commit `5d2f00d`, mutmut's score over 14 rule-enforcing modules was **0.594**: of 5,467 planted changes, 3,244 were caught by a failing test and 2 by a timeout. The rerun on the final code scored **0.675**, but only over the functions the pass had changed. The two scores cover different code, so they do not show an improvement of 0.081; the report says so.

## Step 8. Claim checks and test looks: trace one claim (10 minutes)

The [evidence register](../evidence-register.md) grades each claim about the data and models on a ladder from 0 (asserted) to 4 (tested). Find J7 in its summary table: "r50-v5's test result was the split's single prospective look", level 0, "contradicted by the docs' own count". Its deciding record is the test-look ledger:

```bash
uv run --no-project --python 3.12 python workshop/advanced/m9/records.py looks
```

**Expected:** `split manifest d505f2d6..., 6 looks`, then six looks from 2026-10-13 to 2026-12-18. r50-v5's look, "rule C: the single test look for the chosen model", is number 3, not number 1. Two earlier looks are by r18-1, and the second of them (picking workshop sample photos) was outside the rules. The sixth is the label audit of step 4, which ran the models on the test photos but computed no score. Every look is spent for a reason, and the ledger says which one. The count matters because reusing a holdout set for analyses chosen after seeing its earlier results puts the validity of its figures at risk; that is why methods for reusing one safely exist ([Dwork et al., 2015](https://doi.org/10.1126/science.aaa9375)). From here on, `tools/test_look.py` refuses a test evaluation that is not in the ledger.

## Step 9. Release: read a record, and see one model fail its gate (10 minutes)

A release record sits beside the model cards in `docs/model-cards/`, short documents that accompany a trained model and report its evaluation ([Mitchell et al., 2019](https://doi.org/10.1145/3287560.3287596)). Each published model has a `release.json`: the code commit, the data hash from step 3, the weight hashes, export parity, calibration, pointers to the two passes, the licence, the registry and an approval that is still empty. Check two of them with the release-gate skill's own script:

```bash
uv run --no-project --python 3.12 python .claude/skills/release-gate/scripts/release.py check releases/r50-v5/release.json --root .
uv run --no-project --python 3.12 python .claude/skills/release-gate/scripts/release.py check releases/d-fine-l/release.json --root .
```

**Expected:** both exit 1. Each first prints its warnings: the calibration records no evidence of what data the fit used; six `gate_results` results were read on their gate's fixed date, 2026-10-18 (the test figures; dates alone cannot say which came first); four gates that do not block a demo have no result, `field-validation` among them; no field trial is recorded (`valid_for.field_trial`); and the release has no `signature`. Warnings are for a person to read; they do not fail the check. For r50-v5, 13 warnings and one problem: `weights[0].path: releases/r50-v5/rice-pest-r50-v5.onnx does not exist under .`. Its parity and CPU latency were first read on 2026-10-17, the day before their gates' fixed date, which the check failed; they were re-measured on 2026-12-20, so the results now come after the rules (`releases/README.md`, "The gate clock"). The weights are never committed (`releases/README.md`, "Weights"), so in a clone every record reports them missing; that is the clone, not the model. With the weights in place, r50-v5 passes. D-FINE-L has 14 warnings and three problems: the missing weights, `export_parity: max_abs_diff 0.002473626813935814 exceeds tolerance 0.001`, and the same miss as a gate, `gate_results[parity-score-delta]: value 0.002473626813935814 misses the gate (<= 0.001)`. Like r50-v5's, its parity and CPU latency were re-measured on the shipped file on 2026-12-20, so its `export_parity` names the runtime, precision, device and weights it ran on; its extra warning is that its calibration was fitted on a file that does not ship. Calibration is recorded because modern neural networks are often poorly calibrated, and a simple fitted correction, temperature scaling, often works best ([Guo et al., 2017](https://doi.org/10.48550/arXiv.1706.04599)); a calibration fitted before release can still fall short once the data shift ([Ovadia et al., 2019](https://doi.org/10.48550/arXiv.1906.02530)). The ONNX export's scores differ from PyTorch's by up to 2.47e-3, about two and a half times the tolerance. The owner waived that on 2026-10-18 (the decision log, "D-FINE-L's 1e-3 parity score tolerance is waived"), but the gate still says FAIL: a waiver is a person's decision, written down, not a pass. On Windows the `FAIL` line prints the path with `\`.

## Step 10. Upstream watch and the field (5 minutes)

Two stages have records but nothing to run here, and one was never done.

- **Upstream watch.** Read [models/dependabot/README.md](../../models/dependabot/README.md). Each published model has a manifest naming the base checkpoint it was fine-tuned from (pinned to a commit) and the dataset it was trained on, so a withdrawn checkpoint or a changed licence can be noticed. Read "What is not covered": no lock file describes the packages that built the models, so a clean check says nothing about vulnerable packages.
- **Field.** Read section 5 of the [field monitoring design](../designs/field-monitoring.md). Its signals (section 3) are counts and histograms of the model's outputs; in a large comparison, detecting shift from a model's soft outputs worked well across many kinds of shift ([Rabanser et al., 2018](https://doi.org/10.48550/arXiv.1810.11953)). Nothing is built. It recommends that nothing leaves the phone unless the user exports a summary by hand, and every trigger in section 6 opens a question for a person; none changes a model. If people ever act on a model's answers, those answers shape the data it learns from next: an alert that prevents the damage later looks like a false alarm. The skill's [retraining rules](../../.claude/skills/ml-lifecycle/RULES.md#retraining-after-use) start from that.
- **Field trial.** None was run. It would test the model on photos from a source that gave no training data, then with the people meant to use it, under supervision. Monitoring does not replace it: monitoring counts what the system did, and mostly cannot say whether the answers were right. The release check in step 9 warns that this is missing.

**Expected:** you can say, for each of the three, what it would notice and what it cannot.

## Step 11. Put the thread together (5 minutes)

In `trace.md`, write the chain for r50-v5 in one line per link: data version (step 3), the runs that cite it, its test look (step 8), its release record and what that record still lacks (step 9). Then mark each link with how you checked it: recomputed, found by `git grep`, or only read.

**Expected:** every link names a file. The links you only read are the ones you are still trusting.

## Step 12. Give the skills to your agent (10 minutes)

The seven skills in `.claude/skills/` and `.agents/skills/` are the methods behind these records, cleaned for a public repository. Agents that read skill folders can use them; others can be pointed at the file. Give your agent this prompt, and keep the prompt and the agent's answer in `../agents-practice/advanced-evidence/m9/prompts.md`:

> Read .claude/skills/release-gate/SKILL.md. Using its script, check releases/rf-detr-m/release.json from the repository root, without changing any file. Tell me every problem and warning it reports, which of them come from this clone rather than from the model, and what step 5 of the skill says must happen before anything is published.

**Expected:** the agent runs the same `release.py check` as step 9, reports the same one problem and 13 warnings as r50-v5 in step 9 (the missing weights file, which comes from the clone, not from the model), and says that step 5 needs a person's approval and choice of registry, written into `approval` and `registry`, before `check --stage publish` can pass; an agent never approves.

A careful agent also reads the record. In it, `registry` is already filled in (Kaggle, public, version 3), while `approval` and `dataset.terms_checked` are empty; for a public registry, the second must be true, which means a person has read the dataset's terms and they allow it. The model is already public: this is an *as-built* record, written after the upload (`releases/README.md`), so here the publish check shows what was not recorded before the model went out.

Now run the command yourself, then again with `--stage publish` added at the end:

```bash
uv run --no-project --python 3.12 python .claude/skills/release-gate/scripts/release.py check releases/rf-detr-m/release.json --root .
uv run --no-project --python 3.12 python .claude/skills/release-gate/scripts/release.py check releases/rf-detr-m/release.json --root . --stage publish
```

**Expected:** both exit 1. The first lists the one problem, the second five: the same missing weights file, then `valid_for.field_trial` (a warning at review, a problem at publish), `dataset.terms_checked`, `approval.approved_by` and `approval.date`. In `trace.md`, write where the agent's answer matches your output and where it does not: an agent's account of a check is a claim, and the output is the evidence.

Check your notes against the [evidence checklist](evidence-checklist.md#module-9-operate), and write your answers to the reflection questions into `reflection.md`.

## If something does not work

- **`git grep` finds nothing.** Run it from the root of your clone, and copy the whole hash: a typo gives no match and exit 1.
- **`records.py hash` prints a different hash.** Check `git status`: a changed `data/split_manifest.json` is a different data version. `git restore data/split_manifest.json` puts it back.
- **`records.py straddle` says a file is not a split manifest.** Check the path, and that you are in the root of your clone. `../agents-practice` is not the clone.
- **`release.py check` reports more problems than the page.** Check that you ran it on the committed record (`git status` is clean) and passed `--root .`.
- **`uv` downloads Python the first time.** That is expected; later runs reuse it.
- **The optional smoke test fails with `ModuleNotFoundError: torch`.** It needs the full install; skip it, the rest of the module does not need it.

## Reflection

Write your answers in `reflection.md`, then compare.

<details>
<summary>1. The dataset card's hash matched. What does that show, and what does it not?</summary>

That the card describes the committed manifest: the same files, boxes and split assignments. It does not show that the labels are right (step 4), that the split keeps capture sessions apart well enough, or that the photos represent real traps. A hash pins a version; it says nothing about its quality.
</details>

<details>
<summary>2. Three models agreed on a missed label at 0.949. Why is it still not an error?</summary>

The three models were trained on the same data, so they can share the same mistake; their agreement is not independent evidence (the decision log says so). Only a person with authority, here a pest expert, can decide. Changing the label because the models said so would also tune the data to the models.
</details>

<details>
<summary>3. Why was a known defect pinned by a strict expected failure, rather than just written in a report?</summary>

A report is read once; a test runs on every push. The strict mark makes both directions visible: the defect is still there (the test fails as expected), or it was fixed (the test passes and strict mode fails the run until someone removes the mark, as commit `1a14d6a` did). Afterwards the same test keeps the defect from coming back.
</details>

<details>
<summary>4. The ledger lists six looks at a test split meant to be used once. What does that do to the test figures?</summary>

Each look that could influence a choice makes the test figures less of an unseen test. The ledger records why each look was spent, so a reader can judge: one rule look for the chosen model, two comparisons that chose nothing, one look outside the rules, and one audit that computed no score. The evidence register keeps r50-v5's claim of a single look at level 0 for that reason. A fresh test set is stronger still: when the CIFAR-10 and ImageNet test sets were rebuilt by the original process, every model lost accuracy, and years of reuse of the old test sets did not explain the drop ([Recht et al., 2019](https://doi.org/10.48550/arXiv.1902.10811)).
</details>

<details>
<summary>5. D-FINE-L's parity was waived by the owner. Why does the gate still fail it?</summary>

The gate checks the record against its rules; it does not judge reasons. A waiver is a person's decision, recorded with a date in the decision log, and the approver reads it next to the failure. If the gate passed waived items, nobody reading the check would see that a rule was set aside.
</details>

<details>
<summary>6. Which of these records would an agent be most tempted to "improve", and what stops it?</summary>

For example the ledger (dropping an awkward look), a label (fixing a suspect), or a release record (filling in `approval`). What stops it here is not the agent: it is that each record is committed and reviewed, that the skills say the agent ranks or prepares and a person decides, and that you check the output yourself, as in step 12.
</details>

<details>
<summary>7. Stages 1 to 10 all have a record. Is the detector ready for farmers?</summary>

No. The records show what was checked and what was not. No model here has been validated in the field, no field trial was run, the published models were trained on a split that lets capture sessions cross, the labels are not yet adjudicated, and no release has been approved. This repository is a teaching demo.
</details>

<details>
<summary>8. Which tier would you give this repository?</summary>

Two answers can be defended, and the difference is the lesson. The app and the models are a demo: people outside the project can try them and are told not to act on the answers, which is Tier 1. But the model cards also publish performance figures, and a figure published as evidence asks for Tier 2 work: every stage in full, a field trial or a written reason for having none, and an approved release. By that reading, steps 8 to 10 show what is still missing. The skill says to write the tier in the decision log; this project's log does not name one yet.
</details>

<details>
<summary>9. In step 5, would three more seeds have settled which model counts better?</summary>

Perhaps not. Six pairs is the fewest the rule accepts, not a number that guarantees an answer: with the same spread, six pairs could only show a difference of more than about two points. More seeds also cannot fix the split: on v1, both models may have seen the validation trays during training. That is why the next comparison used split v2 and stated its prediction first.
</details>

## References

Beyer, L., Hénaff, O. J., Kolesnikov, A., Zhai, X., & van den Oord, A. (2020). *Are we done with ImageNet?* (arXiv:2006.07159). arXiv. https://doi.org/10.48550/arXiv.2006.07159

Bouthillier, X., Delaunay, P., Bronzi, M., Trofimov, A., Nichyporuk, B., Szeto, J., Sepah, N., Raff, E., Madan, K., Voleti, V., Kahou, S. E., Michalski, V., Serdyuk, D., Arbel, T., Pal, C., Varoquaux, G., & Vincent, P. (2021). *Accounting for variance in machine learning benchmarks* (arXiv:2103.03098). arXiv. https://doi.org/10.48550/arXiv.2103.03098

DeMillo, R. A., Lipton, R. J., & Sayward, F. G. (1978). Hints on test data selection: Help for the practicing programmer. *Computer*, 11(4), 34–41. https://doi.org/10.1109/C-M.1978.218136

Dwork, C., Feldman, V., Hardt, M., Pitassi, T., Reingold, O., & Roth, A. (2015). The reusable holdout: Preserving validity in adaptive data analysis. *Science*, 349(6248), 636–638. https://doi.org/10.1126/science.aaa9375

Gebru, T., Morgenstern, J., Vecchione, B., Vaughan, J. W., Wallach, H., Daumé III, H., & Crawford, K. (2021). Datasheets for datasets. *Communications of the ACM*, 64(12), 86–92. https://doi.org/10.1145/3458723

GitHub. (n.d.). *Secure use reference*. GitHub Docs. Retrieved December 19, 2026, from https://docs.github.com/en/actions/reference/security/secure-use

Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). *On calibration of modern neural networks* (arXiv:1706.04599). arXiv. https://doi.org/10.48550/arXiv.1706.04599

Jia, Y., & Harman, M. (2011). An analysis and survey of the development of mutation testing. *IEEE Transactions on Software Engineering*, 37(5), 649–678. https://doi.org/10.1109/TSE.2010.62

Kapoor, S., & Narayanan, A. (2023). Leakage and the reproducibility crisis in machine-learning-based science. *Patterns*, 4(9), 100804. https://doi.org/10.1016/j.patter.2023.100804

Kreuzberger, D., Kühl, N., & Hirschl, S. (2023). Machine learning operations (MLOps): Overview, definition, and architecture. *IEEE Access*, 11, 31866–31879. https://doi.org/10.1109/ACCESS.2023.3262138

Lwakatare, L. E., Rånge, E., Crnkovic, I., & Bosch, J. (2021). *On the experiences of adopting automated data validation in an industrial machine learning project* (arXiv:2103.04095). arXiv. https://doi.org/10.48550/arXiv.2103.04095

Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D., & Gebru, T. (2019). Model cards for model reporting. In *Proceedings of the Conference on Fairness, Accountability, and Transparency* (pp. 220–229). https://doi.org/10.1145/3287560.3287596

Northcutt, C. G., Athalye, A., & Mueller, J. (2021). *Pervasive label errors in test sets destabilize machine learning benchmarks* (arXiv:2103.14749). arXiv. https://doi.org/10.48550/arXiv.2103.14749

Ovadia, Y., Fertig, E., Ren, J., Nado, Z., Sculley, D., Nowozin, S., Dillon, J. V., Lakshminarayanan, B., & Snoek, J. (2019). *Can you trust your model's uncertainty? Evaluating predictive uncertainty under dataset shift* (arXiv:1906.02530). arXiv. https://doi.org/10.48550/arXiv.1906.02530

Paleyes, A., Urma, R.-G., & Lawrence, N. D. (2022). Challenges in deploying machine learning: A survey of case studies. *ACM Computing Surveys*, 55(6), 1–29. https://doi.org/10.1145/3533378

pytest. (n.d.). *How to use skip and xfail to deal with tests that cannot succeed*. pytest documentation. Retrieved December 19, 2026, from https://docs.pytest.org/en/stable/how-to/skipping.html

Rabanser, S., Günnemann, S., & Lipton, Z. C. (2018). *Failing loudly: An empirical study of methods for detecting dataset shift* (arXiv:1810.11953). arXiv. https://doi.org/10.48550/arXiv.1810.11953

Recht, B., Roelofs, R., Schmidt, L., & Shankar, V. (2019). *Do ImageNet classifiers generalize to ImageNet?* (arXiv:1902.10811). arXiv. https://doi.org/10.48550/arXiv.1902.10811

Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., Hauenstein, S., Lahoz-Monfort, J. J., Schröder, B., Thuiller, W., Warton, D. I., Wintle, B. A., Hartig, F., & Dormann, C. F. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography*, 40(8), 913–929. https://doi.org/10.1111/ecog.02881

Sambasivan, N., Kapania, S., Highfill, H., Akrong, D., Paritosh, P., & Aroyo, L. M. (2021). "Everyone wants to do the model work, not the data work": Data cascades in high-stakes AI. In *Proceedings of the 2021 CHI Conference on Human Factors in Computing Systems* (pp. 1–15). https://doi.org/10.1145/3411764.3445518

Studer, S., Bui, T. B., Drescher, C., Hanuschkin, A., Winkler, L., Peters, S., & Müller, K.-R. (2021). Towards CRISP-ML(Q): A machine learning process model with quality assurance methodology. *Machine Learning and Knowledge Extraction*, 3(2), 392–413. https://doi.org/10.3390/make3020020
