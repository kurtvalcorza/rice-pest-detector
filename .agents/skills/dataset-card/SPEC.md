# Dataset card spec

Version 0.2 (draft, 2026-12-19). A dataset card is the human record of one version of one dataset: where it came from, on what terms, how it was collected and labelled, how it was split, and what is known to be wrong with it. The machine record (the manifest) holds the per-file facts; the card points to it by hash and never repeats it file by file.

Each item has an ID. **MUST** items are required for a card to be complete. **SHOULD** items may be left out only with a one-line reason in the card. Write "none known" rather than leaving a MUST item empty: an empty section reads as "not checked".

## DC1 Identity and version (MUST)

- A dataset id that stays the same across versions, and a version label written MAJOR.MINOR.PATCH. This skill's bump rules:
  1. MAJOR when existing data changes: a label is corrected, a unit or file is edited or removed, a unit moves to another split, or the label set or the independent unit (DC4) changes. Results are not comparable across a MAJOR bump: a corrected test label alone can move a reported metric.
  2. MINOR when units are added and every existing unit keeps its files, label and split.
  3. PATCH for the same data packaged differently: a new file format or serialisation, or card text that changes no file, label or split.

  These follow the Croissant format's recommended scheme, Semantic Versioning 2.0.0 applied to data: PATCH when "the data remains the same", MINOR when "the existing data is the same" and data is added, MAJOR when "the existing data has been changed (edited, removed or shuffled records across splits)" (Croissant spec, https://docs.mlcommons.org/croissant/docs/croissant-spec.html, "Version"). Croissant recommends the scheme rather than requiring it; this skill requires it.
- The **content hash** that pins this version: a SHA-256 written as 64 lowercase hex characters, over every file's own hash and its split assignment, so that changing one image or moving one image between splits changes it. In this repository it is `manifest_sha256`, computed by `_sha256_json` in `src/rice_pest_detector/train.py`.
- The recipe for the content hash, written so a third party can recompute it from the manifest:
  1. Which files are included, and which are left out (the manifest itself, excluded files).
  2. Their order, such as sorted by normalised relative path.
  3. Path normalisation: relative to the dataset root, forward slashes, and a stated Unicode normal form (NFC, NFD, or "none applied").
  4. What is hashed per file (its bytes) and with which hash function.
  5. How the per-file entries (for example path, file hash, split and label) are combined into one byte string: the format, separators and text encoding.
  6. The hash function over that byte string.

  If the project's code computes the hash, name the function and describe what it does; do not write a second recipe beside it. In this repository, `_sha256_json` hashes the whole parsed `split_manifest.json` as `json.dumps(manifest, sort_keys=True)` (sorted keys, Python's default separators), encoded as UTF-8, and each image record carries its file's SHA-256, its split and its boxes (`src/rice_pest_detector/train.py`; `docs/dataset-card.md`, "What the hash covers"). Records keep the order the manifest builder wrote them in.
- The command and the code commit that built the manifest, and the build date.
- The hash in this section is the one that model cards, run configs, release records and the model-dependabot `[[datasets]]` entry cite. Each cites the version the model was trained on, from its run config, not the card's newest version: after a relabel, an older model still cites the older hash, which DC12 keeps listed.

## DC2 Provenance and terms (MUST)

- Who owns the data, who collected it, and over what dates.
- Motivation: why the dataset was made, by whom, and who funded the work. Write "none known" for a funder that is not recorded. Datasheets for Datasets opens with a Motivation section (Gebru et al. 2018, arXiv:1803.09010).
- Personal or sensitive data: yes or no. If yes, what kind, and how consent was obtained. If the question does not apply, write "not applicable" and why (for example: the files show only plant material, with no people, places or personal records). Croissant-RAI has a matching property, `rai:personalSensitiveInformation` (Jain et al. 2024, arXiv:2407.16883). This is a disclosure, not the data: the rules in "What a card must never hold" still apply.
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
- Annotations per item: how many people or passes labelled each unit, and whether that differs across splits.
- Annotator expertise: the kind of expertise behind the labels (a trained entomologist, a student with a key, a crowd worker), not names.
- Machine-annotation tools: every model or tool that proposed or assigned labels, with its version, and which labels it touched. Write "none" if every label came from a person.
- Croissant-RAI records two of these as `rai:annotationsPerItem` and `rai:machineAnnotationTools`; its nearest field for annotators is `rai:annotatorDemographics`, which records demographics, not expertise, so an export keeps expertise out of it (Jain et al. 2024, arXiv:2407.16883). Denton et al. 2021 (arXiv:2112.04554) show that who the annotators are affects the labels and recommend documenting them.
- Every relabel since the first version: date, what changed, how many units, and why. A relabel creates a new version (DC1).

## DC6 Splits and leakage guards (MUST)

- How units are assigned to splits, and the seed.
- Which near-duplicate and same-source checks run, with their thresholds.
- Which splits are locked, and what guards them (in this repository, the split rule keeps each group in one split, and the test-look ledger `data/test_looks.json` with `tools/test_look.py` refuses an unrecorded look at the test split).
- Temporal ordering: whether any training unit was collected after any test unit, and how that is guarded (a date cut-off between splits, or a stated reason dates do not matter). Write "dates not recorded" if they are not. Kapoor & Narayanan 2023 (arXiv:2207.07048) name temporal leakage as type L3.1 in their leakage taxonomy.

## DC7 Known confounds (MUST)

Each recorded variable that is linked to the label (device, site, operator, date, batch), with the measured strength of the link and where the measurement is stored. Each suspected confound that is not recorded. An unmeasured confound is listed as such, not omitted.

For each measured confound, point to the shortcut test that checks whether a model uses it (a confound-only baseline, and beside it either per-class or balanced metrics within each level that holds several classes, or an evaluation where the link between confound and label is broken: one level held out, or a subset in which every level of the confound has the same class balance, so the confound no longer predicts the label; see the "Confound" line in evidence-pass step 3), or write "no shortcut test yet". Overall accuracy at each level is not a shortcut test: when each level is nearly all one class, a model that reads only the confound scores well at every level. A measured link shows the data allows a shortcut; only the test shows whether a model takes it. Geirhos et al. 2020 (arXiv:2004.07780) call a model's use of such a cue shortcut learning.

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

- The maintainer: who answers questions about the data and issues new versions. A role or team is enough where DC2's terms keep people unnamed.
- Erratum policy: an error found in a released version gets an erratum line here, with the date, what is wrong, and the version that fixes it (or "no fix yet").
- Deprecation policy: when a version stops being recommended, mark it deprecated here with the date and the reason. It stays listed, and documents that cite it keep its hash (DC1).

Datasheets for Datasets ends with a Maintenance section (Gebru et al. 2018, arXiv:1803.09010). Croissant-RAI's `rai:dataReleaseMaintenancePlan` covers versioning, maintainers, update timeframes and deprecation (Croissant RAI spec, https://docs.mlcommons.org/croissant/docs/croissant-rai-spec.html).

## Machine-readable form (optional)

A card MAY also be exported as a Croissant JSON-LD record (Akhtar et al. 2024, arXiv:2403.19546). The export is aggregate-only: dataset-level metadata, the version and content hash, counts per split, and the `rai:` fields that match DC2 to DC9. It holds no item-level data: no per-file entries, file names or file hashes. No script ships for it; write it by hand or with the project's own code, and check it against "What a card must never hold".

## What a card must never hold

Restricted or personal data: no image, no file name that identifies a person or place beyond what DC2 permits, no sample or collection ids unless the terms allow them. Counts and hashes are aggregates; rows are not. If a fact can only be stated by quoting restricted data, state that it exists and where an authorised reader finds it.
