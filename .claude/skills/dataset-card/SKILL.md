---
name: dataset-card
description: 'Writes or updates a dataset card for an ML project''s training data: one version of one dataset, pinned by a content hash, with its provenance and terms, collection protocol, independent unit and counts, label history, splits and leakage guards, known confounds and gaps. Use when the owner asks for a dataset card, datasheet or data documentation, when a dataset is built, relabelled or rebuilt, or before a model card, report or release cites the data.'
---

# Dataset card

Copied from the dataset-card skill at agent-workspace a221165, cleaned for this public repository.

The model card says what a model does. This skill writes the matching record for the data it learnt from, so that a claim, a run or a model can be traced to the exact data version behind it. Worked example: this repository's `docs/dataset-card.md`, filled from the manifest that `src/rice_pest_detector/manifest.py` builds and the hash that `_sha256_json` in `src/rice_pest_detector/train.py` computes.

[SPEC.md](SPEC.md) lists what a card holds (DC1 to DC12). [TEMPLATE.md](TEMPLATE.md) is the blank card.

## How it fits with the other skills

- **evidence-pass** step 2 traces each claim to a record. The card's content hash is that record for the data: a claim whose run cites no hash is level 0 for the data it rests on.
- **verifier-pass** checks the code that builds splits and guards locked sets. The card states those rules (DC6) in words a domain person can confirm.
- **model-dependabot** inventories what a model depends on. A dataset with no DOI or Hub id gets a `[[datasets]]` entry holding only the card's content hash as `sha256`; the tool then records it as a declared dataset with no public source, which is true. This repository's entries are in `models/dependabot/`.
- Experiment tracking: each run's `config.json` should carry the same content hash, so the dashboard can group runs by data version.

## Steps

### 1. Find the machine record

Locate the manifest the project builds and the function that hashes it. The card is only as good as this hash: it must change when any file's bytes or any split assignment changes. If the project has no such hash, report that first; the card waits until one exists.

Done when the hash function is named with its file and line, and you have checked that it covers file hashes and splits.

### 2. Respect the data terms before reading anything

Read the project's data rules and the data owner's terms before opening any data. Work from the manifest's aggregates and the build's warnings, not from the files. Folders or splits an agent must not read stay closed (in this repository: the locked test split); counts that need them come from a run in an environment the terms allow.

Done when you can say where each figure in the card will come from and that every source is allowed.

### 3. Fill the card from the sources

Copy [TEMPLATE.md](TEMPLATE.md) to the project's `docs/dataset-card.md`. Fill counts, hashes and warnings by computing them from the manifest with a short script kept outside the repo, not by copying them from reports. Fill provenance, terms, protocol and label history from the project's decision log and from the owner; mark each fact only the owner or the data owner can confirm.

Done when every MUST section is filled or says "none known", and every figure has its source.

### 4. Check it

- Recompute the content hash from the manifest by following only the recipe written in DC1, and compare it with DC1's hash. If the recipe is not enough to recompute it, fix the recipe.
- Check every class count adds up to the manifest's totals.
- Search the card for anything DC2 forbids: file names, accession ids, people, places.

Done when the hash recomputed from DC1's recipe matches, the counts add up, and the search finds nothing.

### 5. Link it

Point the model card, the run configs and the model-dependabot manifest at the hash; add the version to DC12. Commit, push and any message to the data owner need the owner's yes, asked together by multiple choice.

Done when every document that cites the data names this hash, or is listed as still citing an older one.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
