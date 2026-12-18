# Field monitoring design (paper exercise)

Status: design only, 2026-12-18. Nothing in this document is built into the app, and nothing here changes it. It applies a field-monitoring method (stage 10 of the ML lifecycle) to this repository's demo app, to see what fits and what does not. Every decision below belongs to the project owner.

Citations of the form `path:line` refer to this repository at commit `f54932e7ad0b6b66b7f328f7d06efab93c4d4dde`.

## 1. Purpose and non-goals

Purpose: describe a small, privacy-first way to see how a released detector behaves on real trap photos, so a person can decide when to audit labels, collect a field set, or retrain. It is groundwork for release gate 2, "Field validation on phone photos" (`README.md:294`), and release gate 5, "Data protection" (`README.md:297`).

Non-goals:

- No automatic retraining, threshold change or model swap. Every trigger here is a question to a person.
- No accounts, no backend and no background upload. The app promises that nothing is sent unless the user shares (`app/lib/l10n/app_en.arb:57`; `README.md:559`).
- Not a pest-surveillance or pest-alert system. The project rules that out (`README.md:10`), and the app gives counts only, never advice (`app/lib/counting/counting.dart:1`). Monitoring numbers describe the model, not pest pressure in a field, and must never be read or reported as the latter.
- Not a substitute for the test look or the release gates. Field photos are unlabelled; they show change, not accuracy.

## 2. What the app knows today

### Network code and permissions

The app does have network code, unlike the offline-only app the method was written for:

- `INTERNET` is declared for every build type (`app/android/app/src/main/AndroidManifest.xml:6`), with the stated reason that the app downloads models from Kaggle (`app/android/app/src/main/AndroidManifest.xml:2-5`).
- `http` is a dependency (`app/pubspec.yaml:45`). It is used in two places, both model downloads: the pinned-model download (`app/lib/model/model_store.dart:206-209`, through `fetchToFile`, `app/lib/model/model_store.dart:83`) and the Settings catalogue download (`app/lib/app/model_catalog.dart:56-60`). Catalogue URLs must be `https` (`app/lib/model/published_models.dart:35-37`).
- A search of `app/lib` for `http`, `Uri.`, `Socket`, `firebase`, `analytics`, `telemetry`, `upload`, `device_info` and `package_info` finds only those two download paths and the catalogue URL check. No request carries scan data. The README says the same: "no network call except the explicit model download, and it has no analytics" (`README.md:559`).
- `share_plus` is a dependency (`app/pubspec.yaml:43`). Sharing happens only when the user taps "Share the counts" on a result (`app/lib/ui/result_screen.dart:49-58`), through the Android share sheet (`app/lib/app/platform_services.dart:47-52`).
- Android backup is off (`app/android/app/src/main/AndroidManifest.xml:11-13`; `docs/decisions.md:24`), so history is not copied to cloud backup or a new phone.

So a network path exists, but it only ever downloads. Sending anything would be new code, not a new permission.

### Per-scan record

After each successful count the home screen builds one `HistoryEntry` and saves it (`app/lib/ui/home_screen.dart:105-112`). Its stored fields (`app/lib/storage/history.dart:51-56`):

| Field | Meaning | Source |
| :-- | :-- | :-- |
| `id` | microsecond timestamp used as an id | `app/lib/app/services.dart:89` |
| `takenAt` | exact time of the count, stored in UTC | `app/lib/storage/history.dart:52`, `app/lib/ui/home_screen.dart:108` |
| `photoPath` | path of the app's private copy of the photo | `app/lib/ui/home_screen.dart:108`, `app/lib/app/platform_services.dart:29-30` |
| `counts` | counted detections per species, `RBB` and `WSB` | `app/lib/counting/counting.dart:29`, `app/lib/storage/history.dart:28` |
| `reasons` | review flags: `lowConfidence` (a counted detection scored below `review_below`) and `crowded` (more than 30 counted) | `app/lib/counting/counting.dart:9`, `:12`, `:30-33` |
| `threshold` | counting threshold used | `app/lib/ui/home_screen.dart:109`, `app/lib/app/services.dart:98` |
| `modelId` | the model's display label (not unique) | `app/lib/storage/history.dart:32-33`, `app/lib/inference/detector.dart:16-18` |
| `modelSha256` | SHA-256 of the model file; null for a replay or an entry written before the field existed | `app/lib/storage/history.dart:35-37`, `app/lib/inference/detector.dart:20-21` |
| `modelRegistryId` | registry id (folder under `models/`); null outside the registry | `app/lib/storage/history.dart:38`, `app/lib/inference/detector.dart:23-24` |
| `notValidated` | counted with a model other than the default | `app/lib/storage/history.dart:47-49`, `app/lib/app/services.dart:114-115` |

### What the record does not hold

- **Per-detection scores, classes and boxes.** The detector returns every detection above the floor of 0.02 (`app/lib/inference/contract.dart:9`, `app/lib/inference/onnx_detector.dart:67`), each with a class, score and box (`app/lib/inference/postprocess.dart:7-13`). Counting keeps only per-species totals and the flags (`app/lib/counting/counting.dart:28-34`); none of the scores reach the record (`app/lib/storage/history.dart:51-56`). Confidence bands therefore cannot be computed from history today.
- **Sex classes.** The model has four classes (`app/lib/inference/contract.dart:11`); the app maps them to two species (`app/lib/inference/contract.dart:13-14`).
- **`review_below`.** The flag is stored, the value that raised it is not. It comes from the active model's manifest (`app/lib/app/services.dart:101-102`; e.g. `app/assets/model_catalog.json:13`), or from the default 0.64 for the pinned and side-loaded models (`app/lib/app/bootstrap.dart:40`, `:62`; `app/lib/counting/counting.dart:8`).
- **Latency.** The count path does not time inference (`app/lib/ui/home_screen.dart:105-106`). Only the compare screen uses a stopwatch (`app/lib/ui/compare_screen.dart:80-84`), and it saves nothing to history (`app/lib/ui/compare_screen.dart:3`).
- **Failed counts.** A photo that is too small, too large or unreadable, or whose count fails, shows a message, writes no record and has its copy deleted (`app/lib/ui/home_screen.dart:118-130`). The "retake" rate is invisible.
- **Model version.** The Kaggle version number appears only in the download URL (`app/assets/model_pin.json:1`; `app/assets/model_catalog.json:4`, `:30`, `:56`). The manifest has no version field (`app/lib/model/model_manifest.dart:41-45`). The stored `modelSha256` is what identifies the exact file.
- **App version and phone model.** The app version is in `app/pubspec.yaml:19` but is not recorded; there is no device-information package (`app/pubspec.yaml:30-47`).

### Photos and retention

- The photo itself is kept: the picker's file is byte-copied into app-private storage (`app/lib/app/platform_services.dart:24-30`) and stays as long as its history entry.
- The picker asks for full metadata (`app/lib/app/platform_services.dart:24`) and the copy is not re-encoded (`app/lib/app/platform_services.dart:23`, `:29`), so whatever EXIF the camera wrote stays in the kept file, and in the file attached when the user shares (`app/lib/app/platform_services.dart:51`). Whether that includes GPS depends on the camera settings (inferred; not checked on a phone).
- History is one JSON file in app-private storage (`app/lib/storage/history.dart:69`; `docs/decisions.md:7`). There is no cap: each count is prepended to everything kept (`app/lib/storage/history.dart:88`).
- `HistoryStore.delete` removes an entry and its photo (`app/lib/storage/history.dart:91-98`), but no screen in `app/lib/ui` calls it, so a user cannot clear history from the app today (search of `app/lib` for `history.delete`: no hits).
- The home screen lists every entry (`app/lib/ui/home_screen.dart:190-200`).

### Model modes

The app runs in `none`, `demo` or `published` mode (`app/lib/app/services.dart:26-35`). The pinned model is `"kind": "demo"` (`app/assets/model_pin.json:1`), and every catalogue model is `"validated": false` (`app/assets/model_catalog.json:26`, `:52`, `:79`). The project's own rule is that every model carries the "not validated" tag (`docs/decisions.md:10`). In practice every field count today comes from a demo model.

## 3. Candidate signals

All signals are counts or histograms over a reporting window, computed on the phone from history. "Today" means history already holds the input; "needs code" means an app change.

| Signal | Detects | Input today? | Privacy cost |
| :-- | :-- | :-- | :-- |
| Counts per photo, per species: total, mean, and a histogram (0, 1-5, 6-15, 16-30, over 30) | Drift in what traps catch versus the training data; a class over- or under-detected after a release | Today (`counts`) | Low as histograms. A per-photo series could hint at one site's catch; report windows, not photos. |
| Empty-photo rate (both species counted 0) | Photos that are not trap photos, or a model that stopped detecting; a broken release (empty rate jumps after a model change) | Today (`counts`) | Low |
| Review-flag rate, split by `lowConfidence` and `crowded` | Scores moving toward the threshold (drift); denser trays than the data | Today (`reasons`) | Low |
| Confidence-band histogram of counted detections (e.g. 10 bands from the threshold to 1.0), per species | Score mass moving toward the threshold; a release with shifted scores | Needs code: scores are not stored (section 2) | Low |
| Near-threshold count: detections between the floor and the threshold | Insects the model sees but does not count; a threshold set wrong for field photos | Needs code | Low |
| Sex-class split per species | Whether the two sex classes the app hides behave as on test | Needs code: classes are reduced to species before storage | Low |
| Failed-count rate by reason (too small, too large, unreadable, model error) | Capture problems; a phone whose photos the decoder rejects | Needs code: failures write no record | Low |
| Latency median and 90th percentile | A phone that misses the latency target (release gate 6, `README.md:298`) | Needs code | Low |
| Model identity: `modelId`, `modelSha256`, `modelRegistryId`, `notValidated`, and the threshold used | Which model produced the numbers; side-loaded or unexpected models in use | Today | Low |
| App version | Which app build produced the numbers | Needs code | Low |
| Phone model | Per-phone drift; a camera unlike any tested | Needs code and a new dependency | Medium: a rare phone plus a time bucket can point to one person. Report only phones with enough scans, otherwise "other". |
| Time bucket (ISO week) | Trend; change aligned with a release | Today, coarsened from `takenAt` | Low at week level. Exact times are never reported: with a light trap, a time series shows when someone visits it. |

Not a signal: the photo, its path, its EXIF, and the entry `id` (a microsecond timestamp, `app/lib/app/services.dart:89`). None of them goes into any report.

## 4. Privacy options

A ladder from least to most data leaving the phone. Each rung includes the ones below it.

### Level 0: nothing leaves the phone

- What: a local summary screen (planned) shows the section 3 signals for the user's own history.
- Consent: none needed.
- Retention: history as today (no cap, no in-app clear; section 2).
- Who sees it: the phone's user.
- Cost: no central view.

### Level 1: user-exported aggregate summary

- What: an "Export summary" action (planned) writes one JSON file plus a readable text copy with the section 3 histograms for a chosen window, shown on screen first, then sent through the share sheet the app already uses (`app/lib/app/platform_services.dart:47-52`). No per-photo rows, no photos, no exact times, no photo paths.
- Consent: per export, by the act of sharing after seeing the contents.
- Retention: at the receiver, a fixed period to be agreed (proposal: until the next model decision plus one year).
- Who sees it: the project team, in the project's agreed storage.
- Small-cell rule: any cell under 5 photos shown as "<5".

### Level 2: opt-in scheduled aggregate upload

- What: the level 1 file sent on a schedule to a project endpoint.
- Consent: an opt-in switch, off by default, revocable.
- Cost: the permission exists (section 2), but it is granted for downloads only (`app/android/app/src/main/AndroidManifest.xml:2-5`) and the in-app notice says nothing is sent unless the user shares (`app/lib/l10n/app_en.arb:57`). Both texts, the README privacy section (`README.md:559-561`) and the release gate 5 review (`README.md:297`) would change. It also needs an endpoint nobody has designed.

### Level 3: opt-in per-photo records without photos

- What: history rows (counts, flags, model fields, week bucket), with `id`, `photoPath` and exact time removed.
- Consent: per export, rows shown first.
- Cost: rows are more identifying than counts; a sequence of rows shows one trap's visits.

### Level 4: opt-in photo donation

- What: the user picks specific results, typically flagged or empty ones, and donates the photo with its record. This is the only rung that can feed release gate 2: "a consented set of phone photos taken in the field, labelled by experts" (`README.md:294`).
- Consent: per photo, with the photo shown. Removal on request until the photo enters a dataset version; after that, removal means a new version.
- Required before it exists: EXIF stripped (at least GPS and device serials) from the donated copy, since the kept file keeps the camera's metadata (section 2); a dataset card for field photos with its own terms and collection protocol; labels from named experts.
- Who sees it: the people labelling and the training team.

## 5. Recommended option

Level 0 and level 1 now; level 4 later, only as the consented field set that release gate 2 already asks for.

1. Level 1 sends nothing by itself. It reuses the share sheet, so the privacy notice (`app/lib/l10n/app_en.arb:57`) stays true as written.
2. Four useful signals need no new stored field: count histograms, empty-photo rate, review-flag rate and model identity (section 3, "Today").
3. The signals that matter most for a detector, confidence bands and near-threshold counts, need one app change: store a compact score summary per count (a band histogram, not raw detections). Failed-count reasons and latency are small additions to the same change. They can wait until the first level 1 reports show whether anyone uses the app in the field.
4. The app is a teaching demo, not made for farmers and not validated in the field (`README.md:15`; `docs/decisions.md:9`). The user population is a workshop and a few testers, so manual export costs little and an upload service would be more machinery than data.
5. Levels 2 and 3 are not recommended: they change the app's privacy promise for little extra signal at this scale.

## 6. Decision triggers

A trigger opens a question for a person; it never changes a model. The numbers are proposals, to be fixed before the first report is read. No trigger fires on a window with fewer than 50 counted photos for that model file (`modelSha256`).

| Signal value (per model file, per window) | Question to a person | Next step |
| :-- | :-- | :-- |
| Empty-photo rate above 20%, or more than double the first agreed window | Are users photographing things that are not traps, or traps unlike the training ones? The training data has no pest-free images (`README.md:139`), so the model's behaviour on empty trays is untested. | Ask for donated empty photos (level 4); add empty trays to the next dataset version |
| `lowConfidence` flag rate more than double the first window | Are field photos drifting from the training photos (camera, light, trap design)? | Level 4 donations of flagged photos; compare with the model card's exclusions |
| `crowded` flag rate above 25% | Are field trays denser than the data? Crowded trays are the known weak case (`README.md:287`). | Collect dense trays; check the dense-tray count error |
| One species' mean count per photo changes by more than half after a model change with the same traps | Did the release change detection, not the catch? | Compare models on the same photos in the compare screen; release gate review |
| Any `modelSha256` not in `app/assets/model_catalog.json` or `app/assets/model_pin.json`, or null | Is a side-loaded or unknown model producing counts? | Release gate review |
| `notValidated` share above zero in a report meant for field validation | Are counts coming from a non-default model? | Exclude them from field-validation numbers |
| Latency 90th percentile above the gate 6 target, once set (proposed 5 s, `README.md:298`) | Does the model meet the phone target? | Release gate 6 |
| Failed-count rate above 10% on one phone (after the needs-code change) | Does the decoder or the size limit reject this camera's photos? | Fix capture or decoding, not retraining |

A retraining decision needs labelled field photos or a dataset change, not a monitoring number alone. Monitoring can justify collecting data; the dataset version and a new held-out look justify a new model. The test split is already spent for rule-based looks (`README.md:287`), so field photos are also the most likely source of that new held-out set.

## 7. Link to the release record

Every report names the model file that produced it, so a number cannot drift loose from its model:

- `modelSha256`, which the app already stores per count. A report covering two model files is two reports. `modelId` is only a display label, and two models can share one (`app/lib/inference/detector.dart:16-18`); never group by it alone.
- The model's id and version. The id is the manifest `id` for catalogue models (`app/assets/model_catalog.json:6`, `:32`, `:58`); the version is the Kaggle version in the catalogue URL. The app needs no new field to find either: `modelSha256` matches the `sha256` beside the URL in the bundled catalogue (`app/assets/model_catalog.json:14`, `:40`, `:66`) or the pin (`app/assets/model_pin.json:1`).
- This repository has no release record file yet (no `release.json` in `git ls-files`). When one exists, the workspace release-gate fields apply: the report's `modelSha256` is one of the record's `weights[].sha256` (RG5), and the record's `model.id` and `model.version` (RG2), code commit (RG3) and dataset content hash (RG4, from the dataset card) follow from it. The dataset hash is looked up, never sent from the phone.
- The app version (needs code) and the report window.

Example report header (placeholder values only):

```json
{
  "report_schema": 1,
  "window": {"from_week": "2027-W02", "to_week": "2027-W05"},
  "app_version": "<pubspec version>",
  "model_id": "<manifest id>",
  "model_sha256": "<64 hex>",
  "release": {"model_id": "<RG2 model.id>", "model_version": "<RG2 model.version>"},
  "photos": {"counted": 0, "empty": 0, "flag_low_confidence": 0, "flag_crowded": 0},
  "count_histogram": {"RBB": {"0": 0, "1-5": 0, "6-15": 0, "16-30": 0, "over 30": 0}},
  "suppressed_cells": "counts under 5 shown as \"<5\""
}
```

All values are placeholders, not results.

## 8. Open questions

For the project owner:

1. Level 0 and level 1 now, level 4 only as the release gate 2 field set: yes, or a different rung?
2. Should the app store a compact score summary per count (band histogram and near-threshold count), failed-count reasons and latency? That is the one app change most signals need.
3. Should history get a cap and an in-app clear, given that the user cannot remove entries today and photos are kept?
4. Should the kept photo, or at least the shared one, have its EXIF location stripped? This bears on release gate 5 even without monitoring.
5. Who receives exported summaries, where are they stored, and for how long?
6. Is a small-cell limit of 5 enough for count histograms from a handful of traps?
7. For a field set (level 4): who labels the photos, under what terms are they collected, and does a donated photo carry a licence compatible with publishing the model trained on it?
