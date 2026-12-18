# Conjecture register (template)

Copy this file into the project's docs folder and fill it in. Delete this paragraph and the notes in angle brackets.

**Status:** <version, date, commit it was written against>. Aggregate figures only.

A **conjecture** is a specific claim that the project's results support but whose deciding test has not run. An **open question** is a claim the data in hand cannot support either way. Levels follow the evidence ladder, each including the ones below it: 0 asserted, 1 computed once, 2 reproduced (by a reader other than the author), 3 stable, 4 tested (with the prediction written first).

This register is exploratory. It changes no pre-registered gate, rule or threshold. No entry was built from a locked test set, and no test listed here may read one.

## Summary

| ID | Claim | Level | Deciding test | Who | Status |
| :--- | :--- | :-- | :--- | :--- | :--- |
| J1 | <one sentence a named test could show to be false> | <0-4> | <the test> | <project or data owner> | <open, confirmed, refuted, known> |

## Conjectures

### J1. <the claim>

- **Level.** <0-4, and the one line that justifies it: runs, seeds, who recomputed it>
- **Evidence.** <figures, each with the record or report section it comes from>
- **Not shown.** <threats still open: leakage, selection, confound, seed noise, sample size, comparisons, proxy, post-hoc>
- **Why it matters.** <the decision that changes if it is false>
- **Test.** <the experiment that would decide it, and who can run it>
- **Prediction.** <written before the test runs: the expected result, and the result that would refute the claim; anything between is undecided>
- **Outcome.** <empty until the test has run; then the result, its date and its record>

## Open questions

| ID | Question | Why the data cannot answer | What would |
| :--- | :--- | :--- | :--- |
| Q1 | <question> | <reason> | <data or test needed> |

## Closed

| ID | Claim | Outcome | Date | Record |
| :--- | :--- | :--- | :--- | :--- |
| <ID> | <claim> | <confirmed, refuted or already known, with the figure or reference> | <date> | <file or section> |

## Adding an entry

1. State one claim that a named test could show to be false.
2. Cite the aggregate record behind it, and say what that record does not show.
3. Have a reader who did not write the entry recompute the figures from the cited record, and say in the register who did.
4. Never use a locked test set as evidence, and never change a gate or threshold from an entry.
5. Write the prediction before the deciding test runs. When it has run, fill in the outcome and move the entry to Closed, whichever way it went.
