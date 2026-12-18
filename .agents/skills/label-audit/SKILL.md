---
name: label-audit
description: Audits the labels of an ML dataset, both class labels (species, pest) and metadata labels the evaluation depends on (device, site, date), by ranking suspect items from out-of-fold model predictions and from evidence in the files themselves, having a person with authority adjudicate, and turning confirmed fixes into a new dataset version without rewriting results already computed. Use when the owner asks for a label audit, "are our labels right", label noise or label errors, when a model confidently disagrees with labels, or before a relabel.
---

# Label audit

Copied from the label-audit skill at agent-workspace 9b53a6b, cleaned for this public repository.

A model can only be as right as its labels, and an evaluation only as fair as the metadata it slices by. This skill finds the labels most likely to be wrong, gets them decided by someone entitled to decide, and records the outcome as a new version of the data. It never relabels anything itself.

Worked example: this repository's `docs/label-audit-2026-12-18.md`, a detection audit of split v1 validation and test with the three published models (the "only a trained model" route in step 3), under a rule recorded in `docs/decisions.md` (2026-12-18) before any model ran. Its ranked list waits for a pest expert; no label has been changed.

Related: [dataset-card](../dataset-card/SKILL.md) records the outcome (DC5, DC12); [evidence-pass](../evidence-pass/SKILL.md) judges whether a result survives the relabel; [ml-lifecycle](../ml-lifecycle/SKILL.md) is the map.

## Rules that hold throughout

- **Decide the rule before seeing what it changes.** Write the rule (which evidence wins, what threshold flags an item) in the project's decision log before running it, as this repository did for its label audit (`docs/decisions.md`, 2026-12-18).
- **Finished results keep the labels they were run with.** A relabel takes effect from the next dataset version. Rescoring an old run with new labels is a new result, reported beside the old one, never in place of it.
- **The agent ranks; a person with authority decides.** For data someone else owns, that is the data owner's expert; for this repository's labels, a pest expert. Write down who decided each item.
- **Locked test sets are not tuned through relabels.** A relabel inside a locked split is decided from the evidence alone, without looking at whether it raises the score, and the test-look record notes it.
- **Data stays under its terms.** Where the terms restrict them, item IDs and images stay in the cleared environment and the audit's report holds counts and rates only.

## Steps

### 1. List the labels the evaluation depends on

Class labels, plus every metadata field a split, a slice or a holdout uses (device, site, date, operator, accession). For each, write where it comes from and what independent evidence could check it: the file's own record (EXIF, maker notes, image size, JPEG quantization tables), a second labeller, a reference collection, or the model.

Done when every label field has its source and its possible checks listed.

### 2. Check metadata labels against the files

For each metadata field with file evidence, compare the label with the evidence on every item and count disagreements per value. Group disagreeing items by the independent unit (the sample or capture group, not the photo); one wrong label on a unit can cover dozens of photos.

Done when each field has a disagreement count in units and files, and each disagreement group has the evidence that flags it.

### 3. Rank suspect class labels from out-of-fold predictions

Use predictions the model made on items it did not train on: a grouped cross-validation over the independent unit, never in-sample scores and never folds that split one unit's files. Flag items where the model is confident in a different class (confident learning: Northcutt, Jiang and Chuang, JAIR 2021; the `cleanlab` library implements it, but check whether it is installed and pin it as an optional extra before using it). Aggregate to the unit, and rank units by how strongly and how consistently their files disagree.

- **Detection datasets** (boxes, not one class per image): compare the model's confident boxes with the labelled boxes on each image and flag three kinds of disagreement: a confident box with no matching label (a possibly missed label), a label no prediction matches (a possibly wrong or spurious label), and a match with a different class. Use the project's own matching rule (IoU threshold) and report each kind separately.
- **Only a trained model, no cross-validation**: in-sample predictions are biased towards the labels the model learnt, so they miss errors the model memorised. Use them only on splits the model did not train on (validation, test), or label the ranking as in-sample and weaker. Grouped cross-validation is the stronger route, and needs training runs.

Whichever route is used, write it in the report.

Done when there is a ranked list of suspect units with the evidence for each, and the estimated noise rate per class with an interval.

### 4. Measure agreement where two labels exist

Where items have been labelled twice, report agreement corrected for chance (Cohen's kappa for two labellers, Krippendorff's alpha for more or for missing labels) per class. Low agreement on a class means its labels need a protocol, not just corrections.

Done when agreement is reported per class with its count, or the absence of double labels is recorded as a gap.

### 5. Adjudicate

Send the ranked units, with their evidence and without the model's score where it could sway the call, to the person with authority. Record each outcome: confirmed error (with the new label), confirmed correct, or undecidable. The share of flagged units that turn out to be errors is the audit's precision; report it.

Done when every flagged unit has an outcome and a decider, or is listed as still waiting.

### 6. Make the new version

Apply confirmed fixes in the dataset's build inputs, rebuild, and update the dataset card for the new version: DC1 (new content hash, command, commit, date), DC4 (counts), DC5 (the relabel), DC8 (the audit's estimated noise rates and agreement, with their counts) and DC12 (the new version line). Note which finished results used the old version, and which of them evidence-pass should recheck on the new one.

Done when the new content hash exists, the card records it, and the affected results are listed.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
