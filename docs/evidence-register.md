# Evidence register

**Status:** first version, 2026-12-18, written against commit `5d2f00d` (branch `mlops/e2e-2026-12-18`). Aggregate figures only.

This register records how well the project's claims about its data and its three published models are supported. A **conjecture** is a claim the results support but whose deciding test had not run when it was entered; an **open question** is a claim the data in hand cannot support either way. Levels follow the evidence ladder, each including the ones below it: **0** asserted (no figure, or no record behind the figure), **1** computed once, **2** reproduced by a reader other than the author, **3** stable across seeds with every threat checked or named, **4** tested on data not used to form the claim, with the prediction written first.

This register is exploratory. It changes no pre-registered gate, rule or threshold; those stay in [evaluation-record.md](evaluation-record.md). No entry uses the locked test split as evidence. Three entries describe it: J6 rests on the test record of the look already taken (`runs/run-r50v5/test_metrics.json`), J7 on what the documents say about the looks, and J1 counts how many test **file names** share a capture session with training files (the split's structure, not its labels). This register read no test image or test annotation itself. J3 cites the label audit, which did: it ran the three models on the 252 test images and compared them with the test labels, computing no metric. The test-look ledger lists that run as its sixth look (owner, 2026-12-19).

All three published models were trained and selected on **split v1** (`manifest_sha256` `d505f2d6…`, frozen in `notebooks/split-v1/`), which let capture sessions cross splits. Split v2 fixed that; six unpublished models have since been trained on it, to measure J1, J2 and J5 ([evaluation-record.md](evaluation-record.md), "Split v2 results").

## Summary

| ID | Claim | Level | Deciding test | Who | Status |
| :--- | :--- | :-- | :--- | :--- | :--- |
| J1 | The v1 validation and test figures are optimistic because photos share capture sessions with training | 2 (exposure); size measured on different photos | Retrain on v2, compare v2 validation with v1 validation | project | as predicted 2026-12-31: 0.777 against 0.834 |
| J2 | The sex classes "pass" partly because sex is tied to capture session | 2 | Sex accuracy on v2 validation, where sessions do not cross | project | as predicted 2026-12-31: 0.395 for rice black bug, against 0.920 |
| J3 | The dataset's labels are correct enough to serve as reference counts | 1 | Expert adjudication of the ranked label-audit list | pest expert | open |
| J4 | Rule A's crowded-tray advantage for r50-v5 is real | 1 | More crowded trays from new sessions, and repeated seeds of both recipes | project | reopened 2026-12-29: not clear |
| J5 | r50-v5 counts better than RF-DETR-M | 1 | Three seeds per architecture on split v2, t interval clustered by session | project | not shown to differ, 2026-12-31 |
| J6 | r50-v5 meets the three quality gates on held-out test | 1 | Not re-testable on v1: the look is spent | — | met on the point estimate; interval caveat |
| J7 | r50-v5's test result was the split's single prospective look | 0 | Dated look ledger from here on (`data/test_looks.json`) | project | contradicted by the docs' own count |
| J8 | The wave-2 selection rules were fixed before any wave-2 result | 2 | The private working history | — | holds (Closed) |
| J9 | The review flag marks counts less than about 74% likely to be real | 1 | Refit calibration on v1 validation, per species | project | open |
| J10 | The phone app produces the same counts as the PC pipeline | 1 | Run the fixture photos on an Android device | project | open |
| J11 | Stopping the threshold grid at 0.50 did not bias the comparison | 1 | Extend the grid above 0.50 on validation | project | open |
| J12 | The figures in the app's Settings describe the shipped model at its threshold | 2 | none needed | — | holds, with a one-photo note |

## Conjectures

Entries that have been settled stay here with their outcome filled in, so that the evidence and the prediction can still be read. The Closed table below lists the results.

### J1. The v1 figures are optimistic because of shared capture sessions

- **Level.** 2 for the exposure: recomputed from the committed v1 manifest with the repository's own session rule by a reader other than the author of the split. On split v2 the recipe scored 5.7 points lower (see Outcome), on different photos, so how much of that is optimism from shared sessions still has no figure of its own.
- **Evidence.** 238 of 253 v1 validation photos (94.1%) and 248 of 252 v1 test photos (98.4%) share a capture session with v1 training families (`notebooks/split-v1/data/split_manifest.json`, `src/rice_pest_detector/sessions.py`). The evaluation record already calls the v1 figures within-session ([evaluation-record.md](evaluation-record.md), "What this changes").
- **Not shown before the runs.** How much any figure drops when sessions do not cross. Seed noise (J5) is about 0.03 in count accuracy, so a drop smaller than that cannot be seen with one run.
- **Why it matters.** Every published figure, the model cards and release gate 1 rest on v1.
- **Test.** Train the r50-v5 recipe on split v2 train, with three seeds; evaluate on split v2 validation only (the v2 test split stays unread until a look is pre-registered in the ledger). The seeds, the out-of-fold threshold and the run rules were fixed 2026-12-29, before any run ([evaluation-record.md](evaluation-record.md), "Split v2 runs").
- **Prediction.** Expected: mean v2 validation count accuracy at least 0.03 below v1's out-of-fold 0.834. Refuted if the v2 mean is 0.81 or higher (within r50-v5's v1 seed range). Between the two: undecided.
- **Outcome.** 2026-12-31: as predicted. The mean over three seeds is 0.777 (0.763, 0.775 and 0.794) on split v2 validation, 5.7 points below 0.834. The two sets hold different photos, and finding nothing scores 0.277 on v2 against 0.474 on v1, so this does not show how much of the drop comes from shared sessions ([evaluation-record.md](evaluation-record.md#split-v2-results-2026-12-31-validation-only), "Split v2 results").

### J2. The sex classes pass partly because sex is tied to session

- **Level.** 2: the session prior was computed by this pass from the committed manifest and training labels; the models' sex accuracy was recomputed from the committed run histories (`runs/run-r50v5/history.jsonl`, `runs/run-dfine-l/history.jsonl`).
- **Evidence.** Guessing sex from the majority sex among the same session's training boxes, with no image, gets 0.797 (rice black bug) and 0.787 (white stemborer) of v1 validation boxes right; guessing the overall majority sex gets 0.613 and 0.561. r50-v5 reaches 0.920 and 0.960 on matched detections (D-FINE-L 0.904 and 0.956).
- **Not shown.** The models may use the session's appearance (lighting, tray, background) rather than the insect. The prior explains a large share of the accuracy, not all of it.
- **Why it matters.** The README says the sex classes now pass; if that is session identity, counts by sex would not be reliable on a new trap. The app shows species totals only.
- **Test.** Sex accuracy among matched detections on split v2 validation, for models trained on v2 train.
- **Prediction.** Expected: rice black bug sex accuracy below 0.88 on v2. Refuted if it is 0.90 or higher. Between: undecided.
- **Outcome.** 2026-12-31: as predicted, and by far more than expected. r50-v5's mean over three seeds is 0.395 for rice black bug (0.390, 0.387 and 0.408) and 0.907 for white stemborer; RF-DETR-M gets 0.363 and 0.921. One session (`ses0058`), labelled all female and called almost all male, holds nearly half of the matched rice black bugs. Without it and `ses0059`, r50-v5 gets about 0.76 (looked at afterwards). Whether the models read the session or those labels are wrong is not known; it is a question for the expert in J3 ([evaluation-record.md](evaluation-record.md#split-v2-results-2026-12-31-validation-only), "Split v2 results").
- **Next test, fixed 2026-12-31 before any answer.** The pest expert gives the sex of 40 rice black bugs, mixed together and shown without label, score or session. 20 come from `ses0058` and `ses0059`: if 16 or more are judged male, the labels are wrong; if 16 or more are judged female, the models are wrong; otherwise undecided. The other 20 are a control from other sessions, 10 labelled female and 10 male: if the expert agrees with fewer than 16 of those labels, sex cannot be read reliably from these photos and the question stays undecided, whatever the first 20 show. An answer of "cannot tell" is allowed. It counts as neither sex, and in the control as not agreeing. All 40 are labelled boxes on validation photos of split v2, never test photos, drawn with random seed 20270101; insects within 1% of the photo's side from an edge are left out, and the control takes one bug from each of 10 sessions for each sex (a session may serve both). The list of the 40 bugs, with those of J3 and J10, was drawn on 2026-12-31 and is published once the answers are in; until then, its SHA-256 is `95f887a9b0f6d334907108e56d4a6991e8633665de2ea408e9b749455fe75f04`.

### J3. The labels are correct enough to serve as reference counts

- **Level.** 1: one audit run (2026-12-18) under a rule written before the models ran ([decisions.md](decisions.md), 2026-12-18; [label-audit-2026-12-18.md](label-audit-2026-12-18.md)). Its counts were re-derived from the CSV by a second reader; the inference was not repeated.
- **Evidence.** On the 505 v1 validation and test photos, the three models disagree with 1,896 labels or label gaps; 655 are flagged by all three models and 387 by two ([label-audit-2026-12-18.md](label-audit-2026-12-18.md); the public CSV lists the 883 validation rows). 217 of the 580 "missed" boxes that at least two models agree on touch an image edge, which may be a labelling convention for cut-off insects.
- **Not shown.** Model disagreement is not a label error: the three models share training data and biases, so their agreement is not independent evidence. The train split was not audited. No suspect has been adjudicated.
- **Why it matters.** Count accuracy and MAE compare against these labels; a systematic gap (such as edge insects) shifts every count figure.
- **Test.** A pest expert adjudicates the 100 highest-ranked suspects (all flagged by three models), recording real error, edge convention or model error.
- **Prediction.** Expected: at least 30 of the 100 are real label errors or an edge convention that should be written down. Refuted (labels fine) if fewer than 10 are. Between: undecided.
- **Change, 2026-12-31, before any answer.** 31 of the 100 highest-ranked suspects are now test photos of split v2, which stay unread. They are skipped and the next suspects in rank are used; all 100 are still flagged by three models (60 possible missed labels and 40 possible wrong classes, as they fell in rank order; not a quota). A missed label is an edge convention when the expert sees a black bug or stemborer that the photo's edge cuts off, even if it can be identified, and a real error when the expert sees one that is not cut off. A wrong class is a real error when the expert names another species or the other sex. An answer of "cannot tell" counts as neither.
- **Outcome.**

### J4. Rule A's crowded-tray advantage for r50-v5 is real

- **Level.** 1 (2 until 2026-12-29). The figures were reproduced from the per-photo record, but the gain is not separated from noise: both t intervals include 0, and each model is one training run.
- **Evidence.** Rule A uses 18 validation photos with 30 or more white stemborers; its bootstrap resamples photos. Those 18 photos come from 10 capture sessions, one of which holds 5. A sign test on the quoted 12 better / 5 worse gives p = 0.144.
- **Not shown.** Photos from one session are not independent, so a photo-level interval is too narrow. The interval's quoted upper end, −0.17, is close enough to zero that a session-level interval could cross it.
- **Why it matters.** Rule A is one of the reasons r50-v5 was chosen.
- **Test.** Recompute per-photo white stemborer errors for r50-v5 and the comparison model on the 18 photos (CPU, validation only, from the published ONNX files), then bootstrap over sessions.
- **Prediction.** Expected: the session-level 95% interval includes 0. Refuted if it stays entirely below 0. Between: none.
- **Outcome.** Refuted, 2026-12-18: the session-level 95% interval is −8.54 to −0.39 (10 sessions, 10,000 resamples, seed 20261017), entirely below 0; r50-v5 was better on 12 of the 18 photos, worse on 5. Rule A's result survives the independence threat. The same resampling leaves both rule B intervals across 0 (RF-DETR-M −0.44 to 3.57; D-FINE-L −1.00 to 0.64), so rule B's outcome does not change either. Record: the per-photo validation errors in the run records (`dense_wsb_bootstrap*.json`, kept outside this repository because they list photos); script kept with the pass's working files.
- **Correction, 2026-12-29.** Reopened: the advantage is not clear. A percentile bootstrap is too narrow with 18 photos or 10 sessions. The two-sided 95% paired t interval on the same differences is −7.11 to +0.67 by photo and −8.02 to +1.57 by session, and one photo carries much of the mean. This check came after the result and is not part of rule A, which was met as written; r50-v5 stays the demo model (owner). Rule B's outcomes do not change. The test, prediction and outcome above are those of 2026-12-18. Figures: [evaluation record](evaluation-record.md), "Crowded-tray comparisons rechecked (2026-12-29)".
- **Next test.** Compare r50-v5 and r50-1 on crowded trays from sessions not used so far, with repeated training seeds of both recipes. It is not planned yet, so it has no prediction. The number of sessions and seeds, the interval and the prediction are written here before any of that data is read.

### J5. r50-v5 counts better than RF-DETR-M

- **Level.** 1 (2 until 2026-12-29): three seeds per model are too few to separate a gain from noise. Every seed figure in the evaluation record was recomputed from the nine committed run records (six in `docs/kaggle-runs/seed-runs/`, three in the editions' own folders), and two of them again by a second reader.
- **Evidence.** r50-v5's validation count accuracy is 0.846 and 0.814 on two repeat seeds; RF-DETR-M's is 0.830 and 0.822. The published runs differ by three photos (0.834 against 0.846, `docs/evaluation-record.md`, wave 2); the three-seed means differ by 0.005 before rounding (0.823 against 0.829, about 1.3 photos; the first was given as 0.824 until 2026-12-22). Both gaps are inside r50-v5's seed range of 0.036.
- **Not shown.** With three seeds per model, a two-sided rank test cannot go below p = 0.10, even where the ranges of four-class mAP50 or crowded-tray error do not overlap. A paired t test can, but on 2 degrees of freedom it leans on assumptions three values cannot check.
- **Why it matters.** The selection rules chose r50-v5, which stands as a rule outcome; the implied "it counts best" does not follow.
- **Test.** Fixed 2026-12-29 (owner), before any of these runs. It replaces two earlier plans that were never run: "five more seeds per architecture", and six new seeds per architecture on split v1, which could have shown only a gap of about 3 points, on photos that share capture sessions with training. Now: three new training seeds on split v2, the same three for both models, each run counted at its own out-of-fold threshold. For each validation photo, take the share of seeds that count it right, r50-v5 minus RF-DETR-M. The figure judged is the mean with a two-sided 95% t interval clustered by capture session. The full rules are in [evaluation-record.md](evaluation-record.md), "Split v2 runs". The result speaks for these photos only, and no result changes the demo model automatically.
- **Prediction.** Expected: the interval includes 0, read as "not shown to differ". Refuted if it lies entirely above 0 (r50-v5 better). If it lies entirely below 0, RF-DETR-M counts better on these photos.
- **Outcome.** 2026-12-31: as predicted, not shown to differ. r50-v5 minus RF-DETR-M is +2.9 points, 95% interval −0.3 to +6.1, clustered by session. The claim that r50-v5 counts better is still not supported, and equality is not shown either ([evaluation-record.md](evaluation-record.md#split-v2-results-2026-12-31-validation-only), "Split v2 results").

### J9. The review flag marks counts less than about 74% likely to be real

- **Level.** 1: the Platt fit is in `runs/run-r50v5/calibration_val.json` (a = 2.303, b = −0.265, on the shipped ONNX file, 2,857 matched detections), so the 0.743 follows from a record; the fit pools both species and has not been rerun.
- **Evidence.** The calibration record pools both species. The card itself says the 74% pools both species: near the flag, detections were real 91% of the time for rice black bug and 67% for white stemborer.
- **Not shown.** A per-species fit; and whether the fit holds on photos outside validation.
- **Why it matters.** The app tells the user which counts to check; for white stemborer, the species on crowded trays, the flag is weaker than its stated level.
- **Test.** Refit the calibration on v1 validation per species with `tools/calibrate_scores.py`, and commit the record.
- **Prediction.** Expected: the per-species probabilities at `review_below` differ by at least 0.15. Refuted if they differ by less than 0.05.
- **Outcome.**

### J10. The phone app produces the same counts as the PC pipeline

- **Level.** 1: one committed record (`docs/kaggle-runs/dfine-l/onnx-v4-app-runtime.json`), aggregates only, run with ONNX Runtime 1.28.0 on Windows x64, not on Android.
- **Not shown.** Android's ONNX Runtime build, the app's own image decoding and EXIF handling on a phone.
- **Why it matters.** The app's numbers are only as good as their agreement with the evaluated pipeline.
- **Test.** Run the committed fixture photos through the app on an Android device and compare counts and review flags with the Python fixture.
- **Prediction.** Expected: identical counts and flags on every fixture photo. Refuted by any difference in a kept count.
- **Change, 2026-12-31, before any phone count.** The photos are 20 validation photos of split v2, drawn with random seed 20261231 (in the list whose SHA-256 is in J2), counted by app version 1.0.5 and by the PC pipeline with the same r50-v5 file at threshold 0.48. It passes only if both species counts and the review flag match on all 20; any difference, a review flag included, is a failure and refutes the prediction above. The step that differs is then looked for. Two of the photos have an insect scoring within 0.01 of the threshold, where a tiny difference can change the count.
- **Outcome.**

### J11. Stopping the threshold grid at 0.50 did not bias the comparison

- **Level.** 1: the fold thresholds were reproduced by the 2026-11-01 review; no record covers thresholds above 0.50.
- **Not shown.** Whether D-FINE-L, whose scores run higher, would count better above 0.50. It would still have failed rule B on its crowded-tray interval, but that is inferred from the rule text, not measured.
- **Test.** Extend the out-of-fold threshold grid to 0.80 for all three models on v1 validation.
- **Prediction.** Expected: no model's best out-of-fold threshold lies above 0.50. Refuted if D-FINE-L's does and its count accuracy rises by more than 0.01.
- **Outcome.**

## Open questions

| ID | Question | Why the data cannot answer | What would |
| :--- | :--- | :--- | :--- |
| Q3 (J7) | Was r50-v5's look the split's single prospective look? | The r50-v5 card said "second use" (lines 178 and 367, corrected to "third use" on 2026-12-22) and says "evaluated five times" (line 268). The documents list five reads of the v1 test split; r50-v5's was the third. The first is dated by `runs/run-r18/test_metrics.json` (2026-10-13). | The test-look ledger keeps the count in code from here on. |

## Closed

| ID | Claim | Outcome | Date | Record |
| :--- | :--- | :--- | :--- | :--- |
| J1 | The v1 figures are optimistic because of shared capture sessions | As predicted: r50-v5's recipe averages 0.777 on split v2 validation, against 0.834 on v1. How much of the gap comes from sessions, and how much from different photos, is not separated. | 2026-12-31 | `docs/split-v2-runs/comparison.json` |
| J2 | The sex classes pass partly because sex is tied to capture session | As predicted: on new sessions r50-v5 gives the right sex for 0.395 of matched rice black bugs (0.920 on v1) and 0.907 of white stemborers (0.960). Session look or wrong labels in two sessions (mostly `ses0058`): not separated. | 2026-12-31 | `docs/split-v2-runs/sex-check.json` |
| J5 | r50-v5 counts better than RF-DETR-M | Not supported: +2.9 points, 95% interval −0.3 to +6.1. Not shown to differ, which is not the same as equal. | 2026-12-31 | `docs/split-v2-runs/comparison.json` |
| J12 | The figures in the app's Settings describe the shipped model at its threshold | Confirmed: the app catalogue, the manifests, the evaluation record and the recomputed figures agree. Settings shows the out-of-fold 0.834, while the app counts at a fixed 0.48, where the figure is 0.838 (one photo); the evaluation record already notes this. | 2026-12-18 | `app/assets/model_catalog.json`, `models/*.manifest.json` |
| J6 | r50-v5 meets the three quality gates on held-out test | Met on the point estimate: `runs/run-r50v5/test_metrics.json` gives count accuracy 0.8492 (214 of 252), species mAP50 0.943, bound to checkpoint `e0ae635d…`, the v1 manifest and the test annotation hash. The exact 95% interval on count accuracy is [0.799, 0.891]: its lower end sits just under the 0.80 gate, so "meets the gate" holds for the estimate, not the interval. Not re-testable on v1. | 2026-12-18 | `runs/run-r50v5/test_metrics.json` |
| J8 | The wave-2 selection rules were fixed before any wave-2 result | Confirmed from the project's private working history: the rules were committed on 2026-10-17 at 02:48 UTC (`0500987`), 31 minutes before the first wave-2 training session started (03:19 UTC, its environment log); the first results were committed at 11:02 UTC (`71d6dc9`) and the test look at 23:45 UTC (`856c432`). The rule text is unchanged between pre-registration and the test look. Git times are recorded by the committer, so the cross-check with the Colab environment logs is what makes the order credible. | 2026-12-18 | private history; `runs/run-*/env-*.txt` |
| J4 | Rule A's crowded-tray advantage for r50-v5 is real | Closed 2026-12-18 as holding at session level (bootstrap interval −8.54 to −0.39). **Reopened 2026-12-29:** a t interval includes 0, so the advantage is not clear (see J4). | 2026-12-18, reopened 2026-12-29 | J4 |
| O1 | "No run was repeated, so no seed-to-seed variance has been measured" (model cards) | Refuted by the repository's own records: two repeat seeds per model are committed in `docs/kaggle-runs/seed-runs/`. | 2026-12-18 | J5 |

## Corrections the documents need

These are wording fixes the pass found; none changes a rule or a figure. The owner approved all six on 2026-12-22.

1. The r50-v5 card called its test look the split's "second use" (lines 178, 367); it was the third of five (Q3). Corrected 2026-12-22, with the matching counts in the RF-DETR-M (fourth) and D-FINE-L (fifth) cards.
2. The three model cards say seed variance was never measured; repeat seeds are committed (O1, J5). Corrected 2026-12-22: the cards now give the three-seed ranges.
3. The model cards and release gate 1 do not say that their figures come from split v1, which let sessions cross splits (J1). Corrected 2026-12-22, in the cards and the README's release gate 1.
4. README "the sex classes now pass" needs J2's caveat. Corrected 2026-12-22.
5. The inference contract and README call the Windows ONNX Runtime check an "app runtime" check; it did not run on a phone (J10). Corrected 2026-12-22: the wording was in the evaluation record's D-FINE-L version 4 table and the README's pipeline diagram; the inference contract names no runtime version.
6. The two D-FINE-L seed records lack the `seed` and `validation` keys the other four carry (`docs/kaggle-runs/seed-runs/dfine-l-seed2026111{4,5}-verification.json`). Corrected 2026-12-22: `seed`, `validation` and `best_epoch` were filled in from each record's own comparisons and the evaluation record. Their fit time and list of nondeterministic operations were not kept, so those two keys stay absent.

## Literature

Searched 2026-12-18 with the Semantic Scholar index. Only papers whose text was read are cited as support.

| Entry | Finding | Reference |
| :-- | :-- | :-- |
| J1 | Supported as a general fact: training and test samples from the same units are a named form of leakage that makes performance estimates optimistic ("[L3.2] Nonindependence between training and test samples"), and the split should follow the dependency structure. For this dataset, the recipe scored 5.7 points lower on split v2, on different photos, so the effect of sessions alone is not separated. | Kapoor and Narayanan (2023), *Patterns*, doi:10.1016/j.patter.2023.100804 |
| J3 | Supported as a method: detection label errors fall into missing annotations, wrong classes and spurious labels, the three kinds this audit used, and the authors confirm errors by review (459 found in Cityscapes). Nothing found on edge-of-frame conventions for insect traps. | Penquitt et al. (2025), arXiv:2508.17930 |
| J4 | Resampling photos when photos cluster in sessions is the known failure that cluster resampling addresses. The standard reference was found but its text was not available to read, so it is not cited as support. | Field and Welsh (2007), *JRSS B*, doi:10.1111/j.1467-9868.2007.00593.x (found, not read) |
| J5 | Supported: comparisons between learning algorithms need several runs with randomised sources of variance, and pairing the runs of the two algorithms raises the power of the comparison. | Bouthillier et al. (2021), *MLSys*, arXiv:2103.03098 |

## How this pass was run

Claims were listed from the README, model cards, evaluation record, decision log, inference contract and app catalogue (27 claims); the owner chose eleven of them, plus the labels, to trace. Each figure was traced to its record and recomputed with a script kept outside the repository. Figures marked level 2 were recomputed by a second reader. The literature check is above. Still to do in this pass: the independent review; this file will be updated with its result.

## Adding an entry

1. State one claim that a named test could show to be false.
2. Cite the aggregate record behind it, and say what that record does not show.
3. Have a reader who did not write the entry recompute its figures from the cited record, and say here who did.
4. Never use the locked test split as evidence, and never change a gate or threshold from an entry.
5. Write the prediction before the deciding test runs. When it has run, fill in the outcome and add a line to Closed, whichever way it went.
