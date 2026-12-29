---
name: label-audit
description: Audits the labels of an ML dataset, both class labels (species, pest) and metadata labels the evaluation depends on (device, site, date), by ranking suspect items from out-of-fold model predictions and from evidence in the files themselves, having a person with authority adjudicate, and turning confirmed fixes into a new dataset version without rewriting results already computed. Use when the owner asks for a label audit, "are our labels right", label noise or label errors, when a model confidently disagrees with labels, or before a relabel.
---

# Label audit

Copied from the label-audit skill at agent-workspace bd7e2f9, cleaned for this public repository.

A model can only be as right as its labels, and an evaluation only as fair as the metadata it slices by. This skill finds the labels most likely to be wrong, gets them decided by someone entitled to decide, and records the outcome as a new version of the data. It never relabels anything itself.

Worked example: this repository's `docs/label-audit-2026-12-18.md`, a detection audit of split v1 validation and test with the three published models (the "only a trained model" route in step 3), under a rule recorded in `docs/decisions.md` (2026-12-18) before any model ran. Its ranked list waits for a pest expert; no label has been changed.

Related: [dataset-card](../dataset-card/SKILL.md) records the outcome (DC5, DC12); [evidence-pass](../evidence-pass/SKILL.md) judges whether a result survives the relabel; [ml-lifecycle](../ml-lifecycle/SKILL.md) is the map.

## Rules that hold throughout

- **Decide the rule before seeing what it changes.** Write the rule (which evidence wins, what threshold flags an item) in the project's decision log before running it, as this repository did for its label audit (`docs/decisions.md`, 2026-12-18).
- **Finished results keep the labels they were run with.** A relabel takes effect from the next dataset version. Rescoring an old run with new labels is a new result, reported beside the old one, never in place of it: the report shows the original and the corrected score side by side.
- **The agent ranks; a person with authority decides.** For data someone else owns, that is the data owner's expert; for this repository's labels, a pest expert. Write down who decided each item.
- **Locked test sets are not tuned through relabels.** A relabel inside a locked split is decided from the evidence alone, without looking at whether it raises the score, and the test-look ledger notes it.
- **A flagging pass over a locked test split is a test look.** Running a model over locked test items to find suspect labels uses the test set. Record it in the project's [test-look ledger](../ml-lifecycle/RULES.md#test-look-ledger) before it runs: date, models, split and purpose. Where a project allows only one look at a locked test set, the flagging pass uses that look, unless the project's test-look ledger allows a separate, declared audit look. Decide which it is, and log the decision, before the pass runs. Reusing a holdout adaptively erodes what it can show (Dwork et al., Science 2015, DOI 10.1126/science.aaa9375).
- **Flags for test units come from other models.** Flags for a locked test split come from models other than the one being evaluated, or from an ensemble of several; if the evaluated model's own flags were used, the report says so. Flags sit where a model disagrees with the label, so fixing them with that model's flags can turn its own errors into hits and raise its corrected score. That inflation is inferred for label audits, not measured in one; what is measured is that test labels are often wrong (at least 3.3% on average across ten benchmark test sets), that correcting them left the ImageNet and CIFAR-10 model rankings unchanged, and that the rankings reversed once the share of originally mislabelled test examples rose by 5 to 6 percentage points (Northcutt, Athalye and Mueller, NeurIPS 2021, arXiv:2103.14749). The closest measurement comes from labelling text for subjective themes: crowd workers shown GPT-4's suggested labels agreed with 81 to 87% of them, against about 40% without suggestions, and GPT-4's mean F1 was 0.79 on labels made with its text suggestions, against 0.47 on labels made without (Schroeder, Roy and Kabbara 2025, arXiv:2507.15821, preprint). It did not test images or domain experts.
- **Data stays under its terms.** Where the terms restrict them, item IDs and images stay in the cleared environment and the audit's report holds counts and rates only.

## Steps

### 1. List the labels the evaluation depends on

Class labels, plus every metadata field a split, a slice or a holdout uses (device, site, date, operator, accession). For each, write where it comes from and what independent evidence could check it: the file's own record (EXIF, maker notes, image size, JPEG quantization tables), a second labeller, a reference collection, or the model.

Done when every label field has its source and its possible checks listed.

### 2. Check metadata labels against the files

For each metadata field with file evidence, compare the label with the evidence on every item and count disagreements per value. Group disagreeing items by the independent unit (the sample or capture group, not the photo); one wrong label on a unit can cover dozens of photos.

Done when each field has a disagreement count in units and files, and each disagreement group has the evidence that flags it.

### 3. Rank suspect class labels from out-of-fold predictions

Use predictions the model made on items it did not train on: a grouped cross-validation over the independent unit, never in-sample scores and never folds that split one unit's files. Flag items where the model is confident in a different class (confident learning: Northcutt, Jiang and Chuang, JAIR 2021, DOI 10.1613/jair.1.12125; the `cleanlab` library implements it, but check whether it is installed and pin it as an optional extra before using it). Aggregate to the unit, and rank units by how strongly and how consistently their files disagree.

Rank from more than one model where possible: an ensemble of several models, or agreement across architectures, with units that several models flag ranked higher. ReaL proposed ImageNet labels from 19 models, not one (Beyer et al. 2020, arXiv:2006.07159). With one model only, the ranking still runs: write "single-model ranking" and the model's name in the decision log and in the report.

- **Detection datasets** (boxes, not one class per image): where the detector exposes per-box losses, rank boxes by instance-wise loss against the given labels, the classification loss plus the box regression loss (Schubert et al. 2023, arXiv:2303.06999). In their benchmark of simulated errors (dropped, flipped, shifted and spawned boxes) it is the only method that detects all four types well; it is not best on every type, since softmax entropy beats it in some cases. Where per-box losses are not available, rank by the detector's score or by the entropy of its class probabilities, and write in the report that this ranking misses some error types. Either way, compare the model's confident boxes with the labelled boxes on each image and report three kinds of disagreement separately: a confident box with no matching label (a possibly missed label), a label no prediction matches (a possibly wrong or spurious label), and a match with a different class. Use the project's own matching rule (IoU threshold). ObjectLab (Tkachenko, Thyagarajan and Mueller 2023, arXiv:2309.00832) is another option: it scores each image for three error subtypes, overlooked, badly located and swapped boxes, from one trained detector's predictions, so it ranks images rather than boxes and counts as a single-model ranking.
- **Only a trained model, no cross-validation**: in-sample predictions are biased towards the labels the model learnt, so they miss errors the model memorised. Use them only on splits the model did not train on (validation, test), or label the ranking as in-sample and weaker. Grouped cross-validation is the stronger route, and needs training runs.
- **Locked test split**: this flagging pass is a test look; record it in the [test-look ledger](../ml-lifecycle/RULES.md#test-look-ledger) before running it. Under a one-look rule it uses the one look, unless the test-look ledger allows a separate, declared audit look; log which before the pass runs. Take the flags from models other than the one being evaluated, or from an ensemble across architectures (ReaL proposed labels from 19 models: Beyer et al. 2020, arXiv:2006.07159). If the evaluated model's own predictions flagged its test units, write that in the report. Any rescoring that follows shows the original and the corrected score side by side.

Whichever route is used, write it in the report, with the models that produced the flags.

Done when there is a ranked list of suspect units with the evidence for each, and the estimated noise rate per class with an interval, labelled as a model estimate until step 5 checks it.

### 4. Measure agreement where two labels exist

Where items have been labelled twice, report agreement corrected for chance (Cohen's kappa for two labellers, Krippendorff's alpha for more or for missing labels) per class. Low agreement on a class means its labels need a protocol, not just corrections.

This step covers the double labels that already exist. The adjudication in step 5 makes a second label for a subset of units too; step 5 reports that agreement.

Done when agreement is reported per class with its count, or the absence of double labels is recorded as a gap.

### 5. Adjudicate

Build the review set: the flagged units plus a random sample of non-flagged units from the same split. Write the sample size and the random seed in the decision log before drawing it. Mix the two groups in random order.

Send the review set to the person with authority. Give every unit the same kind of evidence, leave out the model's score where it could sway the call, do not say which units were flagged, and show the given label and one alternative in random order.

Northcutt, Athalye and Mueller (NeurIPS 2021, arXiv:2103.14749) set up their expert review this way: flagged and non-flagged items mixed, which was which hidden, option order randomised, at least two experts per image. The rule below for choosing the alternative is this skill's own, not theirs.

Every unit gets an alternative, so the number of options does not give the flagged ones away. Write the rule in the decision log with the sample size, before drawing the sample. This skill's rule, by flag source:

- **Class labels**: a flagged unit's alternative is its proposed label from step 3; a non-flagged unit's alternative is the class the same predictions or evidence used in step 3 score highest after the given one.
- **Metadata labels flagged from file evidence (step 2)**: a flagged unit's alternative is the value the evidence points to; a non-flagged unit's alternative is a plausible other value chosen by a rule written before drawing, for example a value drawn at random from the other values seen in the split.
- **Detection datasets**: review per box. Show the box with its given class and one alternative class: for a flagged box, the proposed class; for a non-flagged box, the class the predictions score next-highest. Offer "no object here" for every box alike, so a box flagged as possibly spurious looks like any other; such a box, having no proposed class, takes its alternative by the non-flagged rule. Show a candidate box for a possibly missed label to every reviewer the same way, whether it was flagged or drawn in the sample.

Have a second reviewer decide a random subset of the review set, blind to the first reviewer's calls. Report their agreement corrected for chance, as in step 4, with its count, and record how each disagreement was settled.

Record each outcome:

- confirmed error, with the new label;
- confirmed correct;
- neither: the true label is neither the given one nor the alternative shown (for example a third species);
- both: the unit fits more than one label (multi-label);
- undecidable.

Write down who decided each unit. The share of flagged units that turn out to be errors is the audit's precision; report it. Estimate the noise rate and the audit's recall (the share of all errors that the flags caught) from the random sample together with the flagged units: the error rate in the sample, times the number of non-flagged units, estimates the errors the flags missed. Count neither as an error; report both and undecidable separately. Give each estimate with an interval and its counts. A noise rate counted from flagged units alone is a lower bound; call it one.

Done when every unit in the review set has an outcome and a decider, or is listed as still waiting, the two reviewers' agreement is reported with its count, and the noise rate and recall are reported from the random sample, or the absence of the sample is recorded and the noise rate is called a lower bound.

### 6. Make the new version

Apply confirmed fixes in the dataset's build inputs, rebuild, and update the dataset card for the new version: DC1 (new content hash, command, commit, date), DC4 (counts), DC5 (the relabel), DC8 (the audit's estimated noise rates and agreement, with their counts) and DC12 (the new version line). Note which finished results used the old version, and which of them evidence-pass should recheck on the new one.

Done when the new content hash exists, the card records it, and the affected results are listed.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
