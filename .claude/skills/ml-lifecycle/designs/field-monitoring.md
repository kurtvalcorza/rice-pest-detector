# Field monitoring design (draft)

Copied from the ml-lifecycle skill's field monitoring design at agent-workspace 9b53a6b, cleaned for this public repository. The original applied the method to another project's app; that application is left out here, and only the method is kept. This repository's own application of it is `docs/designs/field-monitoring.md`.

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

## 6. Decision triggers

A trigger opens a question for a person; it never changes a model. Fix every number before the first report is read, in the project's decision log, and set a minimum window (for example 50 uses for that model version) below which no trigger fires.

| Signal value (per model version, per window) | Question to a person | Next stage |
| :-- | :-- | :-- |
| Unknown share more than double the first agreed window's share | Are users meeting classes or conditions the data lacks? | Ask for donated photos (level 4); dataset card DC8 gaps; then a new dataset version |
| Retake share high, or concentrated on one device | Is the capture threshold right for this device? | Recalibrate the capture check, not the model |
| One class takes more than twice its expected share of accepted results, or never appears | Look-alike confusion or a label problem? | [label-audit](../../label-audit/SKILL.md) on that class |
| Accepted confidence mass moving into the band just above the threshold | Drift between training photos and field photos | Collect donated photos; compare with the dataset card DC7 confounds |
| A device not on the tested list | Does the model hold on this camera? | A device holdout check; the supported-device list |
| Any record with unknown weights or a model version that has no release record | Is an unreleased or expired model in use? | Release gate (stage 8) |
| Latency 90th percentile above the release's gate | Does the release still meet it? | Release gate |

A retraining decision needs labelled field data or a dataset change, not a monitoring number alone. Monitoring can justify collecting data; the dataset version and the locked evaluation justify a new model.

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
