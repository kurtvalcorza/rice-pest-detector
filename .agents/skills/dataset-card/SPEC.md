# Dataset card spec

Version 0.1 (draft, 2026-12-18). A dataset card is the human record of one version of one dataset: where it came from, on what terms, how it was collected and labelled, how it was split, and what is known to be wrong with it. The machine record (the manifest) holds the per-file facts; the card points to it by hash and never repeats it file by file.

Each item has an ID. **MUST** items are required for a card to be complete. **SHOULD** items may be left out only with a one-line reason in the card. Write "none known" rather than leaving a MUST item empty: an empty section reads as "not checked".

## DC1 Identity and version (MUST)

- A dataset id that stays the same across versions, and a version label.
- The **content hash** that pins this version: a SHA-256 written as 64 lowercase hex characters, over every file's own hash and its split assignment, so that changing one image or moving one image between splits changes it. In this repository it is `manifest_sha256`, computed by `_sha256_json` in `src/rice_pest_detector/train.py`.
- The command and the code commit that built the manifest, and the build date.
- The hash in this section is the one that model cards, run configs, release records and the model-dependabot `[[datasets]]` entry cite. Each cites the version the model was trained on, from its run config, not the card's newest version: after a relabel, an older model still cites the older hash, which DC12 keeps listed.

## DC2 Provenance and terms (MUST)

- Who owns the data, who collected it, and over what dates.
- The licence or agreement it is used under, and what it allows: who may see it, where it may be stored, whether derived aggregates may leave the agreed accounts.
- Where the data lives, as a location class ("the data owner's cloud storage", "a public archive record") and never a path that reveals contents.
- Access rules agents must follow, such as folders they must not read from a given machine.

## DC3 Collection protocol (MUST)

How the raw files were produced: instruments or phones, capture settings, preparation of the subject (for trap photos: how the tray was set out and lit), who captured, and any written protocol. State what varied without being recorded.

## DC4 Units and counts (MUST)

- The **independent unit**: what counts as one independent observation for splits, intervals and bootstraps. In this repository it is the split group (families merged by near-duplicate images or by capture session), not the photo.
- Counts per class and per split, in units and in files.
- The minimum units per class the pipeline enforces, and the classes dropped for falling below it.

## DC5 Labels (MUST)

- Where each label comes from (a reference collection, an expert's call, a model's pseudo-label) and who assigned it.
- How disagreements were settled (adjudication files and who signed them).
- Every relabel since the first version: date, what changed, how many units, and why. A relabel creates a new version (DC1).

## DC6 Splits and leakage guards (MUST)

- How units are assigned to splits, and the seed.
- Which near-duplicate and same-source checks run, with their thresholds.
- Which splits are locked, and what guards them (in this repository, the split rule keeps each group in one split, and the test-look ledger `data/test_looks.json` with `tools/test_look.py` refuses an unrecorded look at the test split).

## DC7 Known confounds (MUST)

Each recorded variable that is linked to the label (device, site, operator, date, batch), with the measured strength of the link and where the measurement is stored. Each suspected confound that is not recorded. An unmeasured confound is listed as such, not omitted.

## DC8 Gaps and known errors (MUST)

Classes, conditions or populations the data does not cover; files excluded and why (pointing to the exclusion list); open warnings from the build. This is the section a reader uses to decide where the model must not be trusted.

## DC9 Intended use (MUST)

What the dataset may be used for under DC2's terms, and uses that are out of scope.

## DC10 Derived datasets (SHOULD)

Datasets built from this one (holdout manifests, subsets, augmented copies), each with its own content hash and the command that derives it. A derived dataset whose terms differ from the parent's gets its own card.

## DC11 Links (SHOULD)

Model cards, evidence-pass registers and run records that cite this version's hash; the model-dependabot manifests that list it.

## DC12 Change log (MUST)

One line per version: date, version, content hash, what changed. Earlier versions stay listed after a new one is made.

## What a card must never hold

Restricted or personal data: no image, no file name that identifies a person or place beyond what DC2 permits, no sample or collection ids unless the terms allow them. Counts and hashes are aggregates; rows are not. If a fact can only be stated by quoting restricted data, state that it exists and where an authorised reader finds it.
