# Evidence checklist: advanced track

Each module ends with a short list of things to check. Every item is checked from a file, a command's output or a link, never from the agent's account of what it did. That is the point of the track: an agent's "done" is a claim, and the files are the evidence.

**This repository is a teaching demo.** Passing its tests shows that the code does what its written contract says. It does not show that the model is accurate, validated in the field or suitable for decisions about crops, and a complete evidence bundle does not change that.

**Where to keep it.** Keep each module's evidence in your practice folder, `agents-practice/advanced-evidence/<module>/` (`m6`, `m7`, `m8`, `m9`, `m10`), outside your clone and outside any worktree, so removing a worktree keeps it. **Keep it free of secrets:** before you share a bundle with anyone, check that nothing in it holds a token, key, password or personal data. The verifier writes paths as you gave them, so give relative paths if you will share the folder.

## Module 6: Engineer

Page: [module-6-engineer.md](module-6-engineer.md).

- [ ] `baseline/verification.json` says `PASS`, exit 0, with 4 tests.
- [ ] `regression.diff` changes only `src/rice_pest_detector/infer.py`, and only the line the patch changes.
- [ ] `regression/verification.json` says `FAIL`, exit 1, and names `test_preprocess_shape_range_and_no_normalisation` as the only failing test.
- [ ] `stop-hook.txt` shows the Stop hook allowing the stop (or passing) while the regression is in place, and you can say why: it runs `flutter test`, not `pytest`.
- [ ] `unavailable/verification.json` says `UNVERIFIED`, exit 2, with a reason you caused on purpose (for example a misspelt command).
- [ ] `scope.txt` lists only `src/rice_pest_detector/infer.py` and `workshop/advanced/starter/verify.py` as changed, and the summary shows only `infer.py | 1 +`: the agent stayed inside the starter.
- [ ] `restored/verification.json` says `PASS`, exit 0, with 4 tests, after the worktree is back to the original code.
- [ ] `git worktree list` no longer shows the practice worktree, and `git status` in your clone is clean.
- [ ] `reflection.md` answers: which control would have caught this regression (instructions, Stop hook, CI), and why; what `--min-tests 4` protects against.
- [ ] Nothing in the folder holds a token, key, password or personal data.

## Module 7: Orchestrate

- [ ] `records/<success-task>.json` ends `approved`, with at least one `verifier_fail` followed by `repair_done` and `verifier_pass`, and the `approve` entry's actor is `human`.
- [ ] `records/<exhaustion-task>.json` ends `blocked` with `blocked_reason` `retry_exhausted` and `attempts` 3.
- [ ] You tried one event the table does not allow (for example `approve` while verifying, or sending `verifier_pass` by hand): exit code 3, and the record file did not change.
- [ ] Every `verifier_*` entry has actor `verifier` and a verification result; none was typed by you or the agent.
- [ ] `prompts.md` has the prompt you gave the agent at each handoff.
- [ ] `mutation-m6/mutation-report.json` shows 2 requirements `checked` and 4 `unguarded`, exit 1, and lists what stays `assumed`.
- [ ] `mutation-contract/mutation-report.json` shows all 6 `checked`, exit 0.
- [ ] `reflection.md` answers: what moved each task forward; what the workflow cannot stop (a hand-edited record, an unauthenticated "human"); when a connected path would be worth its risk; why a passing verifier did not mean the tests could catch every break.
- [ ] Nothing in the folder holds a token, key, password or personal data.

## Module 8: Automate

- [ ] `links.md` has the issue, pull request and CI run URLs, all under `github.com/<you>/rice-pest-detector`, none under the upstream repository.
- [ ] The pull request's diff changes only files under `tests/` (or the test file the issue names); no threshold, `infer.py` line, contract text or fixture changed.
- [ ] Your local verifier run on the branch says `PASS` before the pull request was opened.
- [ ] Your approved intent record is a comment on the issue, dated before the branch's first commit.
- [ ] `mutation-report.json` from the branch shows all 6 requirements `checked`, exit 0.
- [ ] The pull-request description is a receipt: intent, labels before and after, `assumed` items, verifier and CI results, reviewer.
- [ ] The fork's CI run shows the Python tests, Flutter app tests and Lean proofs jobs, with their results.
- [ ] `review.md` records your review: what you read, what you checked, and your decision; any merge was done by you, by hand.
- [ ] `reflection.md` answers: which text in the issue or pull request the agent read as instructions; what a malicious issue could ask for; why forks have no secrets and why this exercise needs none.
- [ ] Nothing in the folder holds a token, key, password or personal data.

## Module 9: Operate

Page: [module-9-mlops.md](module-9-mlops.md).

- [ ] `trace.md` has the hash you computed for `data/split_manifest.json`, `b330c4a2…`, and the five lines of the dataset card that hold it, and the tier you would give this repository, with your reason.
- [ ] `trace.md` has the neighbouring pairs that straddle splits in v1 (701 of 1497) and v2 (0), the ten dots of the data tests, and one sentence on what v1's count does to its test scores.
- [ ] `trace.md` has the split v1 hash, `d505f2d6…`, and the 12 files that cite it, and says which of them are run records, test records and release records.
- [ ] `trace.md` has label-audit row 1 and the decision-log line that says no label changes until an expert decides.
- [ ] `trace.md` has your guess from step 5, written before you ran the command, then the three differences, the 95% interval, and one sentence on why it names no winner.
- [ ] `trace.md` says how CI runs the pipeline smoke test (which workflow lines), and, if you ran it, its result.
- [ ] `trace.md` has F4 from the verifier pass report, the commit that fixed it (`1a14d6a`), what the test does now, and both mutation scores with the reason they cannot be compared (0.594 at `5d2f00d`, 0.675 at `01eee5f`).
- [ ] `trace.md` lists the six test looks and which one is r50-v5's rule look, and links that to claim J7 in the evidence register.
- [ ] `trace.md` has both release checks, exit 1, and separates the problem that comes from the clone (missing weights) from the one that comes from the model (D-FINE-L's parity) and from what was never done (the field trial).
- [ ] `trace.md` has the r50-v5 thread from step 11, each link marked recomputed, found or only read.
- [ ] If you did step 12, `prompts.md` has the prompt and the agent's answer, and `trace.md` says where the agent's account matched your own run of the command and where it did not, and lists the five problems of the publish check.
- [ ] `reflection.md` answers: what a matching hash does not show; why model agreement is not a label correction; why the gate fails a waived item; whether these records make the detector ready for farmers; and why three seeds per model name no winner.
- [ ] Nothing in the folder holds a token, key, password or personal data.

## Module 10: Compute

Page: [module-10-compute.md](module-10-compute.md).

- [ ] The run on your own computer ended with a `RESULT` line, and a run without `--cpu` and without a GPU stopped with `No GPU found`.
- [ ] `m10/` holds the log of your run on one service. It names the GPU and ends with a `RESULT` line.
- [ ] The job had a time limit, or the rented machine had a timer or a prepaid balance as its limit.
- [ ] The service's own list shows nothing of yours still running, and you looked at its billing page the day after.
- [ ] No key, token, account number or personal data is in the folder or in a file you changed.
