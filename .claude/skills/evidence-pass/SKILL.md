---
name: evidence-pass
description: Checks whether what a project says about its data and models is supported, by listing its claims, tracing each to a recomputed record, grading it on an evidence ladder, naming the threats (leakage, confounds, selection, seed noise, small samples, many comparisons), checking the literature, and keeping a register of untested claims with the test that would decide each. Use when the owner asks for an evidence pass, a claim audit, a conjecture register, "is this result real", "how scientific is this", or before an ML result goes into a report, a model card or a release.
---

# Evidence pass

Copied from the evidence-pass skill at agent-workspace 9b53a6b, cleaned for this public repository.

The `verifier-pass` skill checks that code follows its rules. This skill checks the other half: whether what the project says about its data and models is true. Code can be correct and a claim built on it still be wrong. Worked example: this repository's `docs/evidence-register.md`, which grades twelve claims about the data and the three published models (J1 to J12).

Four words are used in a fixed sense:

- A **claim** is one sentence the project states or implies about its data or models.
- A **conjecture** is a claim at levels 1 to 3 of the ladder below: it has evidence, and its deciding test has not run.
- A **result** is a claim at level 4.
- An **open question** is a claim the data in hand cannot support either way, whatever figures surround it. It has no level.

## The evidence ladder

| Level | Name | Means |
| :-- | :--- | :--- |
| 0 | Asserted | No figure behind it, or the figure cannot be traced to a record |
| 1 | Computed once | One run, one seed, one split |
| 2 | Reproduced | A reader other than the author recomputed the figure from the record with their own script |
| 3 | Stable | Holds across seeds on every split the claim covers, and each threat in step 3 is either checked or named as open |
| 4 | Tested | The deciding test ran on data not used to form the claim, with the prediction written first |

Each level includes the ones below it: a claim that holds across seeds but that nobody else recomputed is at level 1. Three rules settle the cases the table leaves open:

- **Who counts as another reader.** Any person or agent that did not produce the figure and that works from the record, not from the author's script. You are that reader for a subagent's figure, and a subagent is for yours. A same-vendor agent counts here, because recomputing is mechanical; it does not count as independent review in step 8.
- **A level describes the figures.** A claim that adds a cause the figures do not measure stays at level 1 until a test of that cause runs.
- **A test without a prediction written first is not level 4.** Record its outcome and keep the claim at level 3 or below.

A claim at level 0 is removed or restated as an open question. Most claims in a working project sit at 1; the pass is done well if each one leaves with an honest level, not a higher one.

## Steps

### 1. List the claims

Read the README, the report's summary, the model card and anything sent to people outside the project. Write each claim as one sentence, with what someone would do differently if it were false: "The model counts insects, not the capture session; if false, it fails on photos from a new session." Include claims the wording implies, such as "ready for field use".

Done when every claim has a consequence. Show the owner the list and ask by multiple choice which claims matter; the choice is the owner's.

### 2. Trace each claim to its record, and recompute it

For each claim the owner chose, find the committed record behind its figure: file and key, the commit that produced it, the split, the number of independent units and the seeds. Then recompute the figure from the record with a short script kept outside the repo. Reading a figure is not verifying it.

- A figure with no record is level 0.
- A figure that does not match its record is a finding. Report it; do not reconcile it.
- Count independent units, not rows. Photos of one capture session, turns of one conversation and frames of one video are one unit.

Done when every chosen claim has a record and a recomputed figure, or is marked level 0.

### 3. Name the threats

Go through the table for each claim. Say which threats apply, which were checked and how, and which cannot be checked with the data in hand.

| Threat | Question to ask |
| :--- | :--- |
| Leakage | Could one unit, or two near-copies, sit on both sides of a split? |
| Selection on the same data | Was the model, epoch or threshold chosen on the split the figure comes from? |
| Confound | Is any recorded variable (device, operator, date, site, batch) linked to the label? Measure the link and store the measurement |
| Seed noise | How far does the figure move when only the seed changes? One seed cannot say |
| Small sample | What is the exact interval on the count of independent units? Would the claim survive its lower end? |
| Many comparisons | How many models, subsets or metrics were looked at before this one was reported? |
| Search over settings | Did a hyperparameter search pick this setting? How many trials ran (pruned and failed ones too), was the search space written down before the first trial, were trials scored on grouped folds, and was the winner rerun on more seeds against the default? A setting picked from many trials and not rerun goes no higher than level 1 (ml-lifecycle, "Hyperparameter search") |
| Proxy mismatch | Was the figure measured on the thing that ships, or on a stand-in (a probe head, a synthetic input, another device)? |
| Post-hoc rules | Was any rule, gate or tie-break changed after results were seen? Is it labelled so? |

Done when each claim has a line per threat that applies. A threat that cannot be checked is not a failure; a threat that is not named is.

### 4. Check what can be checked now

Run the cheap checks on data the project already holds: seed repeats, a leave-one-group-out run, a probe that predicts the confound from the features, a randomisation check, an exact interval in place of a bootstrap.

- A check that costs compute or reads restricted data needs the owner's yes first.
- Never read a locked test set for an evidence pass, and never use one as evidence for a conjecture.
- A check that finds nothing is recorded with its size: "no drop larger than 0.04 on 31 units" is a result; "no effect" is not.

Done when each open threat from step 3 is checked, waiting on the owner's yes, or recorded as not checkable with the data in hand.

### 5. Check the literature

For each claim that rests on a general fact ("this score separates unknown inputs poorly", "this architecture shows this artefact"), search for prior work and for evidence against it, with a literature search tool whose results you can check. Record what supports the claim, what contradicts it, and what you could not find. Cite only papers whose existence and content you checked.

A claim that turns out to be already known is closed as known, with the reference.

Done when each such claim has a line: supported, contradicted, or nothing found, with the search used.

### 6. Search for claims nobody made (optional)

Give one subagent an open mission inside a valid delegation brief: read the committed records and report anything unusual that would change what the project believes if it were true.

- Keep the search on committed aggregate files. Restricted or personal data stays out, and so does any locked test set.
- Each thing it returns is a candidate: one claim, its figures with file and key, what they do not show, and the test that would decide it.
- Ask how many comparisons it made. On a small dataset most apparent patterns are chance, so a candidate found among many comparisons goes no higher than level 2 until its deciding test runs, however stable its figures look.
- Recompute every figure yourself. Candidates are proposals until the review in step 8 has read them; only then do they count as entries.

Done when every candidate is recomputed and either dropped with a reason or held for step 8.

### 7. Write the register

Keep one register per project, in the repo, built from [REGISTER.md](REGISTER.md). Each entry holds the claim, its level, the evidence, what the evidence does not show, why it matters, and the deciding test with who can run it.

- **Grade importance by the decision it changes.** An entry that would change which model ships outranks one that would change a sentence.
- **Write the prediction before the test.** For each deciding test record the expected result and the result that would refute the claim; a result between the two is undecided. The prediction must be committed before the run: ask the owner for the commit, and if a run is already under way say so in the entry.
- **A reader other than the author recomputes each entry's figures.** You do it for a subagent's candidate; the step 8 reviewer does it for entries you wrote.
- **Closed entries stay.** A refuted claim is marked refuted, with the result, and kept. A register that holds only survivors hides how often the project is wrong.
- **The register changes no rule.** It sits apart from any pre-registered gate or threshold. A change of rule goes through the project's decision log, labelled post-hoc if results were seen.

Done when every chosen claim and every held candidate has an entry, an open question or a recorded reason for leaving it out.

### 8. Independent review

A reviewer who did not write the register recomputes its figures from the records and argues against each claim. Which reviewer depends on what may leave the machine:

- **A reviewer from another vendor or another person.** This is the only independent review. It sends the register and its records to another service or person, so ask the owner first, and ask separately whether aggregates derived from restricted data may go. Restricted or personal data itself never goes.
- **A same-vendor subagent, or a model running on this machine.** Use this when the owner has not approved a remote route or the content must stay on this machine. It is a second read, not an independent review: call it that in the report.

Reproduce every finding before acting on it. Done when every finding is fixed, refused with a reason, or listed as open, and the report says which kind of review ran.

### 9. Report

Give the owner a table: each claim, its level before and after the pass, the threats still open, the deciding test and who can run it. Then list what was refuted or found already known, what was not checked and why, and what only the owner or the data owner can confirm.

Commit, push, PR, a remote review route, any message to the data owner and any run on restricted data each need the owner's yes, asked together by multiple choice.

Done when the report is sent and nothing outward has happened without that yes.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
