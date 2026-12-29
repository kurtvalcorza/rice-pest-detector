# Field monitoring design (draft)

Copied from the ml-lifecycle skill's field monitoring design at agent-workspace bd7e2f9, cleaned for this public repository. The original applied the method to another project's app; that application is left out here, and only the method is kept. This repository's own application of it is `docs/designs/field-monitoring.md`.

Status: design only. Nothing in this document is built into any app. Every decision it asks for belongs to the project owner, and to the data owner for anything its terms govern.

## 1. Purpose and non-goals

Purpose: a small, privacy-first way to see how a released model behaves on real field photos, so a person can decide when to audit labels, build a new dataset version or retrain. This is stage 10 of the [ml-lifecycle](../SKILL.md) map.

Non-goals:

- No automatic retraining, threshold change or model swap. Every trigger here is a proposal to a person.
- No accounts, no backend service and no background upload in the first version, unless the app's own design already has them.
- No collection of who used the app, where, or for which case.
- Not a replacement for the locked test look or the release gate (stage 8). Field data is unlabelled; it shows change, not accuracy.

## 2. What the app knows today

Before proposing a signal, list what the app already records and sends, each with its `path:line`:

- **Network code and permissions.** Which packages can send data, which permissions the app declares, and every place a request is made. Search the app's source for `http`, `socket`, `Uri.`, `firebase`, `analytics`, `telemetry`, `upload` and `share`, and record what the search finds.
- **Per-use record.** The fields the app stores after each use (result, confidence, model identity, time), where they are written, and how many records are kept.
- **What the record does not hold.** Fields a signal below would need and that would be new code.
- **Photos and retention.** Whether photos are kept, where, for how long, and whether backup copies them off the device.

## 3. Candidate signals

All signals are counts or histograms over a reporting window, computed on the device from its records. Mark each "today" (the record already holds the input) or "needs code".

| Signal | Detects | Privacy cost |
| :-- | :-- | :-- |
| Count of results by outcome (for example retake, unknown, accepted) | Drift (the unknown share rises), a broken release (a jump right after a model change), capture problems | Low: counts only. Small windows reveal how busy one user was. |
| Confidence-band histogram (for example 10 bands, separately for accepted and rejected) | Drift: mass moving toward the threshold; an uncalibrated model's scores spreading | Low |
| Predicted-class histogram over accepted results | A class over- or under-predicted (label problem, look-alike confusion), a new class being forced into a known one | Low to medium: with few users it can show what one user saw. Suppress small cells. |
| Retake reasons and a sharpness histogram | A capture threshold set wrong for a device | Low |
| Latency median and 90th percentile | A device that misses a latency gate; a slow release | Low |
| Device model | A new device outside the tested list; per-device drift | Medium: a rare device plus a time bucket can point to one person. Report only devices with enough uses; otherwise "other". |
| App version and model identity (variant, version, weights SHA-256) | Which release produced the numbers; old or unexpected models still in use | Low |
| Time bucket (ISO week) | Trend over time; a change aligned to a release | Low at week level; exact times are not reported. |
| Photo hash list | Duplicate uses; matching a donated photo to its record | Medium: a hash of a known photo can be matched. Never in an aggregate report. |
| Image size and brightness bands (pixel dimensions after orientation; mean brightness of the decoded photo) | Input drift: a new camera, lens, zoom or lighting, read from the photo before the model sees it | Low as bands. Exact dimensions with a rare device can point to one person; report bands only. |
| Session count (a session is a run of uses on one device with no gap over 30 minutes) | The unit the section 6 tests count; how many independent occasions a window holds | Low: a count, derived from the record times on the device; only the count leaves it. Small counts show how busy one user was; the small-cell rule applies. |
| Model age: weeks since the release was approved (release-gate RG13 `date`) and since the newest photo in its dataset version was taken (dataset-card DC2 dates); share of uses on a model older than the newest release | Staleness: the field has moved on from the data the model learned; old releases still in use | Low. It can be worked out at the receiver from the model fields and the release record, so the device needs no new field. |

Output-side and input-side signals. The outcome, confidence and class histograms read the model's outputs. Shift detection on a model's soft outputs "works well across a wide variety of shifts" (Rabanser et al. 2019, arXiv:1810.11953), so they stay the main signals. Sharpness, image size, brightness and device model read the photo itself. They can point to a cause, such as a camera or lighting change, that an output shift alone does not name; that is inferred, not from a source. The ML Test Score asks a team to know when a model is too stale (Breck et al. 2017, DOI 10.1109/BigData.2017.8258038, Monitor 4); model age is the cheapest form of that check.

## 4. Privacy options

A ladder from least to most data leaving the device. Each rung includes the ones below it. "Data terms" means what the data owner's terms would have to allow.

### Level 0: nothing leaves the device

- What: a local summary screen shows the section 3 counts for the user's own history.
- Consent: none needed; nothing is sent.
- Retention: the app's existing history, clearable by the user.
- Who sees it: the device's user.
- Cost: no central view; depends on users reporting numbers.

### Level 1: user-exported aggregate summary

- What: a button writes one summary file (JSON plus a readable copy) with counts and histograms for a chosen window. The user reviews it on screen and hands it over by a channel they choose. No per-use rows, no photo hashes, no exact times.
- Consent: per export, by the act of exporting after seeing the contents.
- Retention: at the receiver, a fixed period agreed in advance, then deleted.
- Who sees it: the project team, in the project's agreed storage.
- Data terms: must allow field-use aggregates to be stored with the project's other aggregates. Suppress small cells (for example any cell under 5 shown as "<5").

### Level 2: opt-in scheduled aggregate upload

- What: the level 1 file sent automatically, for example weekly, to a project endpoint.
- Consent: an explicit opt-in switch, off by default, with a plain statement of what is sent; revocable at any time.
- Retention: as level 1, plus server logs, which must not keep IP addresses beyond what transport needs.
- Who sees it: as level 1, plus whoever runs the endpoint.
- Data terms: as level 1, plus approval of the hosting location. It needs a network path and a backend.

### Level 3: opt-in per-use records without photos

- What: the record rows (outcome, confidence, model fields, week bucket), with photo hashes and exact times removed, exported by hand or uploaded.
- Consent: opt-in per export, with the rows shown first.
- Retention: a shorter fixed period than level 1, then reduced to aggregates.
- Who sees it: a named analyst list.
- Data terms: must allow per-use field results to leave the device. Rows are more identifying than counts: a sequence of rows shows one user's day.

### Level 4: opt-in image donation

- What: the user picks specific results, typically unknown or doubtful ones, and donates the photo with its record, with location data stripped.
- Consent: per image, at donation time, with the photo shown. A donor can ask for removal until the image enters a dataset version; after that, removal means a new dataset version.
- Retention: donated images become candidate training or evaluation data. They need their own dataset card (dataset-card DC2 terms, DC3 collection protocol).
- Who sees it: the experts who label them and the training team.
- Data terms: must say who owns donated photos and whether they can join training, validation or only evaluation sets. Labels come from experts with authority (label-audit step 5).

## 5. Choosing a rung

Pick the lowest rung that gives the signals the next decision needs, and say why each higher rung is not chosen. The questions that decide it:

1. Does the app already have network code? If not, level 2 and above are new machinery, not a setting.
2. Are aggregates already allowed to leave the data owner's environment (dataset-card DC2)? Aggregates and hashes may move between tools; rows and images may not without the terms.
3. Which signals that matter for retraining can be computed from fields the app already stores?
4. How many users are there? With few users, manual export costs little and an upload service is more machinery than data.
5. Only level 4 gives labelled field data, which is what a retrain needs. Prefer a path where an image leaves only when a person already chooses to send it.

**The ladder is per project.** Each project names its current rung, and the rung it aims for, in its requirements record (the Constraints section; in this repository `docs/requirements.md`), so a later project reuses this design and picks its own rung. Levels 2 and 3 are used only where the data owner's terms allow them.

## 6. Decision triggers

A trigger opens a question for a person; it never changes a model. All numbers below are proposals; fix each one in the project's decision log before the first report is read.

The rows in the table below are of three kinds:

- **Tested rows** (tests 1 to 6) compare a window with a reference. None of them runs on a window with fewer than 50 uses or fewer than 10 sessions for that model version; such a window is reported as "too small to test". Test 3 may need a larger floor (see "Cells" below).
- **Single-record rows** (marked "no test": an untested device model, unknown weights or a model version with no release record, model age measured from dates, calibration stale) have no use or session floor. Each is a fact about one record or one release, not a figure over many uses. They fire on any window; the device-model and unknown-model rows fire on one record.
- **Window rows without a test** (the latency 90th percentile, a gate; the share of uses on a model older than the newest release) are figures over many uses. On a handful of uses a percentile or a share fires on noise. They use the same floor as the tested rows: 50 uses and 10 sessions, counted for what the row covers (for latency, that device and model version). A smaller window is reported as "too small to test". The floor is the design's own choice, not sourced.

Triggers on a share or a histogram are statistical tests against a fixed reference, not fixed ratios. A ratio such as "more than double" on a small window fires on noise and has no false-alarm budget. Each test runs as follows.

1. **Reference.** For each release, run the shipped model file (its weights SHA-256 in the release record, RG5) once on a reference split of validation photos, through the same quality gate, threshold and outcome code as the app. Keep the counts it gives (outcomes, confidence bands, accepted classes, and the input bands once they exist), per independent unit where the split records one (dataset-card DC4), with the release evidence, named by that hash. A new model file needs a new reference. Do not use the locked test split: that would be a test look. Do not use the first field window: it is not a known-good state, and a shift present from day one would become the baseline.
   - **Which split.** The reference split must be disjoint from the photos the calibration and the threshold were fitted on: the splits named in release-gate RG7 `calibration_data.split` and `threshold_basis.split`. Photos the calibration or threshold saw give a reference that is in-sample: its Unknown share and confidence bands are better behaved than any fresh sample, even one with no shift, so tests 1, 4 and 5 lean towards firing. The simplest way is to hold back part of the validation split, by independent unit, before calibration and threshold choice.
   - **If no disjoint split exists** (the release fitted both on the whole validation split), the reference may still be used, but the report names the split and says the reference is in-sample for calibration and threshold. A reader then treats a firing of tests 1, 4 or 5 as weaker evidence of shift, and the next release holds back a reference split. The direction of this bias is inferred, not measured.
2. **Expect a lab-to-field gap.** Validation photos are often taken under other conditions than field use (curated or lab photos), so early windows may differ from the reference for that reason alone, and for the in-sample reason of step 1 when it applies. A firing there is still a question for a person, not noise to tune away.
3. **Count sessions, not uses.** Uses by one person are not independent: a session repeats the same subject, light and device. So the unit of every test is the whole session on the field side and the whole independent unit on the reference side (the image, where the split records no unit). Counts stay whole numbers of uses; they are never divided by session size, because a non-integer count fits no exact table test. Rabanser et al. (2019, arXiv:1810.11953) list correlation between adjacent time steps as open work, so no reviewed source gives a ready method; the procedure in step 4 is the design's own choice.
4. **Test.** Each test is a permutation test over whole units, the same for shares and histograms. It compares the model's outputs on two samples, the kind of two-sample test Rabanser et al. found effective; they also found aggregated univariate tests about as good as multivariate ones.
   1. Fix the cells before the window is read (see "Cells" below).
   2. Compute the statistic on use counts. For a single share (unknown, retake): the absolute difference between the field share and the reference share. For a histogram: the Pearson chi-square statistic of homogeneity on the 2 × k table of field and reference use counts over the k fixed cells. A cell's expected count in one sample is that cell's pooled share (field and reference together) times that sample's total uses. The statistic is the sum, over all 2k entries, of (observed − expected)² / expected. Because the expected counts scale with each sample's total, the statistic stays comparable when the two totals differ, as they do after every shuffle. It is computed the same way after each shuffle and used only as the permutation statistic, not read off a chi-square table.
   3. Pool the field sessions and the reference units. Shuffle which units are labelled field and which reference, keeping each unit's uses together and the number of field units fixed. Recompute the statistic. Repeat B times (proposal: B = 9,999, with the random seed recorded in the report).
   4. The p-value is (1 + the number of shuffles with a statistic at least the observed one) / (1 + B).
   5. Assumption: with no shift, a field session and a reference unit are interchangeable. They differ in size (a session may hold many uses, a reference unit a few images), so the test is approximate. A simulation on synthetic data (2026-12-19; 2,000 repetitions per scenario, B = 999; heavy-tailed session sizes against reference units of 3 to 8 images; within-unit correlation rho of 0, 0.05 and 0.2) measured how approximate, at the per-test alpha of 0.01:
      - the single-share test came closer but did not hold everywhere: false alarms 0.006 to 0.019; the worst case, 0.019 (95% interval 0.013 to 0.025), is about twice alpha, at 100 reference units and rho = 0.2;
      - the four-cell chi-square did not: 0.040 (95% interval 0.031 to 0.049) at the floor window with 100 reference units and rho = 0.2, four times its alpha, with 0.025 already at rho = 0.05; with 30 reference units it stayed at or below 0.017;
      - power at the floor window was low: a shift of +0.05 on a share of 0.10 was caught 5% to 9% of the time by the share test, at most 27% with 40 sessions.
      Until the histogram rows are fixed, treat their alarms as provisional and read the share rows first. That the inflation comes from unequal unit sizes with many more reference units than sessions is inferred from the pattern, not isolated.
      A session-level statistic was considered for widely differing unit sizes and is not recommended: compute each unit's share (for a histogram, its share in each cell), then compare the mean over field units with the mean over reference units, permuted the same way. That alternative is the design's own choice, not sourced, and the same simulation found it no safer: 0.029 for the share and 0.062 for the histogram (L1 distance between mean cell shares), because a one- or two-use session gives a noisy share. A design-effect-adjusted (Rao-Scott) chi-square was tried in the same simulation (2026-12-19; first-order form, Pearson X2 divided by the mean of the two groups' estimated design effects; the design-effect formula from Fox, Hogan and Davis 2017, DOI 10.1111/risa.12667, which cites Rao and Scott 1992; the Rao-Scott originals were not read, so the form is UNVERIFIED) and did not hold alpha 0.01 either: as the permutation statistic it failed in the same 5 of 12 no-shift scenarios as the plain chi-square (worst 0.042), and against the chi-square table in 8 of 12 (worst 0.076). It is not adopted. A divisor weighted by each group's share of uses might do better; that is untested.

   **Cells.** Fix them from the reference alone, before any field data is read. Never merge cells after seeing field counts.
   - Ordered bands (confidence, sharpness, brightness): merge neighbouring bands until each band's expected count at the window floor (reference share × 50 uses) is at least 5.
   - Classes have no order, so neighbouring has no meaning. Pool every class whose expected count at the window floor is under 5 into one "other" cell, decided in advance. Every other class keeps its own cell.
   - Pooling at the 50-use floor can leave fewer than 2 cells (then test 3 can never fire), or an "other" cell whose own expected count is under 5. Then test 3 needs a larger window. Raise test 3's use floor in steps (proposal: 50 uses at a time) and redo the pooling at each step from the reference shares, until at least 2 cells each have an expected count of at least 5, "other" included when it exists. Compute this floor from the reference before any field data is read, and print it in the report. A window below test 3's floor reports test 3 as "too small to test"; the other tests keep the 50-use floor. If no floor meets the rule (the reference holds fewer than 2 accepted classes), test 3 is not run and the report says so. The step size is the design's own choice, not sourced.
   - Pooling can hide a class that never appears. So the report also lists, by name, every accepted class with a field count under 5, shown as "<5" under the section 4 rule, beside its reference share. A class with a large reference share on that list is a question for a person even when test 3 does not fire.
   - The expected-count rule keeps the statistic stable. It does not meet the section 4 small-cell rule, which applies to the observed counts the report shows.
5. **Alpha and correction.** Proposal: a family-wise alpha of 0.05 per model version per window (nominal: it holds only if each test holds its own alpha, which the simulation in step 4.5 found it does not in every scenario), split across every test run in that window by Bonferroni: with k tests, each runs at 0.05/k. k is the number of tested rows the app can compute (four of the six below until the input-side tests have their inputs), fixed before field data is read: a test reported "too small to test" in a window still counts in k, which keeps each test's alpha known in advance and errs on the conservative side; the input-side tests raise k when the app stores their inputs. Fix alpha and k before the window is read. Over 12 monthly windows with no real change, expect at most about 0.6 false alarms a year (12 × 0.05).
6. **Report.** Each test gives the field sessions and uses, the reference split and its units, the statistic, B and the seed, the p-value, the per-test alpha and which cells moved. A firing names cells; it does not name a cause.

| Signal value (per model version, per window) | Question to a person | Next stage |
| :-- | :-- | :-- |
| Test 1: unknown share differs from the reference | Are users meeting classes or conditions the data lacks? | Ask for donated photos (level 4); dataset card DC8 gaps; then a new dataset version |
| Test 2: retake share differs from the reference. Once device model is recorded, read the per-device counts after a firing; they are not a separate trigger | Is the capture threshold right for this device? | Recalibrate the capture check, not the model |
| Test 3: accepted-class histogram differs from the reference; read which classes moved, including a class that never appears | Look-alike confusion or a label problem? | [label-audit](../../label-audit/SKILL.md) on that class |
| Test 4: accepted confidence-band histogram differs from the reference, for example mass moving into the band just above the threshold | Drift between training photos and field photos | Collect donated photos; compare with the dataset card DC7 confounds |
| Tests 5 and 6 (need code): sharpness or brightness bands differ from the reference | Has the camera, lens or lighting changed? | Recalibrate the capture check; a device holdout check |
| A device not on the tested list (no test: one record is enough) | Does the model hold on this camera? | A device holdout check; the supported-device list |
| Any record with unknown weights or a model version that has no release record (no test) | Is an unreleased or expired model in use? | Release gate (stage 8) |
| Latency 90th percentile above the release's gate on a device (a gate, not a test; needs the window floor of 50 uses and 10 sessions on that device) | Does the release still meet it? | Release gate |
| Model age above an agreed limit (proposal: 12 months since the newest photo in its dataset version), or more than a quarter of uses on a model older than the newest release (no test; the age by date has no floor, the quarter-of-uses share needs the window floor of 50 uses and 10 sessions) | Is the model stale, or are users not updating? | Ask users to update; plan a new dataset version |
| Calibration stale: a device model, deployment site or season that the calibration photos did not cover (no test) | Does the release's calibration (release-gate RG7) still hold here? | A person records the RG7 calibration as stale for that device, site or season (an entry in RG7 `stale`; the photos it was fitted on are the set named by RG7 `calibration_data.content_sha256`). Recalibration on labelled photos from it ships as a new release through the release gate, never as an in-place change |

The calibration-stale row applies only to a release with a fitted calibration; an uncalibrated release (RG7 `not_applicable`) should already show its results as uncalibrated. If the app records no location, a new site is known only when someone tells the team, not from the app. A season counts as new when the report's weeks fall outside the dates the calibration photos were taken (dataset-card DC2 dates). The reason for the row: a calibration fitted on in-distribution validation data, temperature scaling included, degrades as shift grows (Ovadia et al. 2019, arXiv:1906.02530; recalled, not checked against the paper).

### Label requests

Donated photos (level 4) are chosen by the user and will lean toward unknown and doubtful results. They suit dataset building, not an estimate of field accuracy.

1. For a fixed random fraction of uses that pass the quality gate (proposal: 1 in 20), the app asks the user to donate the photo for labelling. The draw is made before the result is shown and does not depend on the outcome.
2. Consent is as for level 4: per image, with the photo shown, and the user may decline.
3. Count how many were asked and how many agreed, by outcome, so a refusal pattern shows in the report.
4. Estimate field accuracy (ML Test Score Monitor 7, prediction quality on served data; Breck et al. 2017) only from these random-request labels, never from donated photos. Give the number of labelled requests beside any such figure.
5. This needs code, and the data terms of level 4 (section 4; the data-owner questions in section 8).

A retraining decision needs labelled field data or a dataset change, not a monitoring number alone. Monitoring can justify collecting data; the dataset version and the locked evaluation justify a new model. Nothing in this section retrains, recalibrates or swaps a model on its own.

## 7. Link to the content hash and release record

Every report names the model that produced it, so a number can never drift loose from its model:

- The model's variant, version and weights SHA-256. A report covering two models is two reports.
- The release the model came from, identified by the release record's `model.id` and `model.version` (release-gate RG2). The weights SHA-256 is one of the release record's `weights[].sha256` (RG5), and the record gives the code commit (RG3) and the dataset content hash (RG4, dataset-card DC1).
- The app version and the report window.

Example report header (placeholder values only):

```json
{
  "report_schema": 1,
  "window": {"from_week": "2027-W02", "to_week": "2027-W05"},
  "app_version": "0.1.0+1",
  "model_variant": "<variant>",
  "model_version": "<model version>",
  "weights_sha256": "<64 hex>",
  "release": {"model_id": "<release-gate RG2 model.id>", "model_version": "<RG2 model.version>"},
  "results": {"retake": 12, "unknown": 31, "accepted": 57},
  "suppressed_cells": "counts under 5 shown as \"<5\""
}
```

The counts in the example are invented placeholders, not results. The dataset content hash is not in the report itself: it is looked up from the release record, so the device never needs to know it.

## 8. Open questions to settle before building

For the owner: which rung; who receives summaries and where they are stored; which new record fields are worth new code; how much history the app keeps, since a summary can only cover what is kept.

For the data owner: whether field-use aggregates may be stored with the project's other aggregates, and for how long; whether field photos may be donated for training or evaluation, and who owns them; who labels donated photos and signs the labels; whether the minimum cell size is enough.
