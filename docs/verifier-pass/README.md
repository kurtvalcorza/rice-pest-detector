# Verifier pass, December 2026

**Status:** 2026-12-19, on branch `mlops/e2e-2026-12-18`. Complete: the mutation rerun on the final code is in [Mutation testing](#mutation-testing).

A verifier pass checks whether the code does what the project says it does. It states the rules, tests the ones the owner chose with the cheapest tool that could break them, plants bugs to show the tests catch them, measures the suite with mutation testing, and ends with an independent review. The rule list is [rules-2026-12-18.md](rules-2026-12-18.md): 40 rules (R1–R40) and 9 integrity checks (I1–I9), each with the file and line that enforces it, read at `f54932e`.

## What was checked

| Group | Rules | How |
| :-- | :-- | :-- |
| Split and capture sessions | R1, R4, R24 | Hypothesis properties of split v2 and of capture sessions; the calibration folds measured against capture groups |
| Locked test split | R9, R10, R11 | Hypothesis over each field of the test identity; a committed test-look ledger (`data/test_looks.json`, `tools/test_look.py`); `evaluate`'s alignment check made a `ValueError` so `python -O` cannot strip it |
| Parity and app contract | R18, R22, R26, R32 | Properties of ONNX parity pairing; the Kaggle-run verifier's artefact checks; one review-flag fixture read by both the Python and the app tests; app tests of the model hash and stamp |
| Pipeline and integrity | I1, I2, I3, I5 | A CPU pipeline smoke test on synthetic photos; crash tests of the manifest writes; workflow action pins; secret and vulnerability scans |

## Defects found

F1 to F4 were each pinned by a strict xfail, and R32 by a skipped app test marked DEFECT, so fixing one turns its test from expected-fail to pass. F5 was found unpinned (its test counted the crash as "not verified"); it is fixed in `e3c59c8`, and its test now fails on a crash. All six are now fixed and their tests pass: F1, F4 and R32 in `75c698b`, `1a14d6a` and `02cf6fa` (the app hashes each model once per launch), F2 and F3 in `36e9db2` and `27b7861`. The notebooks keep the run-time `tools/export_onnx.py`, frozen in `notebooks/split-v1/tools/`, so the F2 fix does not change any notebook. Each Kaggle `declaration.json` records the builder that wrote it (`generator`), so it changes when `tools/build_notebook.py` does.

| ID | Rule | Defect | Test |
| :-- | :-- | :-- | :-- |
| F1 | R18 | A Kaggle `run_summary.json` without its `best.pt` entry still verifies. Fixed in `75c698b` | `tests/test_verify_kaggle_run_artifacts.py` |
| F3 | I5 | A crash during writes 2 to 5 of `manifest.prepare` leaves the new split manifest beside the old annotations; a write cut mid-file leaves truncated JSON. Fixed in `27b7861`: all five outputs go to temporary files, then `os.replace` | `tests/test_manifest_crash.py` |
| F5 | R18 | A summary without the `model.onnx` entry makes the verifier raise `KeyError` instead of reporting FAILED. Fixed in `e3c59c8` (also `null`, which raised `TypeError`): both report FAILED | `tests/test_verify_kaggle_run_artifacts.py` |
| F2 | R26 | `_iou` returns 1.0 for two zero-area boxes anywhere (`tools/export_onnx.py:92`). Fixed in `36e9db2`: 1.0 only when the corners match, else 0.0 | `tests/test_parity_properties.py` |
| F4 | I2 | `build-apk.yml` uses `actions/checkout@v7` and `actions/setup-java@v5`, tags not commits (`tests.yml` was pinned in this pass). Fixed in `1a14d6a` | `tests/test_action_pins.py` |
| R32 | R32 | The app loads a model without re-hashing it when its size and modified time match the saved stamp (`app/lib/model/model_registry.dart:131-142` at `862442e`); a file swapped with its time set back loads unverified. Fixed in `02cf6fa`: each model is hashed once per launch and no stamp is trusted | `app/test/model_stamp_test.dart` |

Measured, decision open: **R24.** On split v1 validation, 25 of the 33 capture sessions that hold two or more validation families fall in more than one calibration fold (51 families); grouped the way split v2 groups (near-duplicates and capture sessions together), 33 of 40 groups do (201 families). So the out-of-fold thresholds and Platt fits were partly tuned on photos from the sessions they were scored on.

## Planted bugs

Every new check was shown to catch a bug planted in the code it guards, each by the test named in advance (`plant.py` with `expect`): 28 of 28 caught, none flaky or caught by an unexpected test (Python checks 16, test-look ledger 4, app contract 4, ledger tool 2, CI smoke 2). Every file was restored and compared byte for byte.

## Mutation testing

mutmut 3.10.0 over 14 rule-enforcing modules (5,467 mutants), leaving out the tests that compare generated sources with committed files, which fail on any mutated copy.

| Commit | Killed | Timeout | Survived | No test | Score |
| :-- | --: | --: | --: | --: | --: |
| `5d2f00d`, before this pass's tests | 3,244 | 2 | 1,342 | 879 | 0.594 |
| `01eee5f`, final code: the changed functions only (1,858 mutants) | 1,255 | 0 | 603 | 0 | 0.675 |

Both rechecks were clean on the first run (200 of 200 sampled catches real, 2 of 2 timeouts real). `sessions.py` had no survivors and `split.py` seven. The weakest files were `verify_kaggle_run.py` (497 survivors), `train.py` (242), `manifest.py` (135) and `metrics.py` (70); no test reaches `check_lock_coverage.py`, and 459 mutants of `calibrate_scores.py` had no test. Possible gaps for R5, R6, R8, R9, R13, R14 and R31 stay possible: the rerun covered only the code this pass changed.

The rerun mutated only the functions this branch changed: the test-look ledger in `train.py` (`check_test_look`, `_atomic_write_text`, `evaluation_id`), `sessions.capture_position`, `tools/test_look.py` and `tools/verify_kaggle_run.py`. Its score is not comparable with the first row, which covers 14 modules. Both rechecks were clean: 100 of 100 sampled catches real, an unknown mutant name passing as the control, and no timeouts. `capture_position` had no survivors; `verify_kaggle_run.py` holds 495 of the 603, 231 of them in its `main`.

A first rerun across all 14 modules stopped at its time limit with 660 timeouts and no score. They were not catches: mutmut's default `fork` isolation forks each mutant from a process that has already run the suite with PyTorch, and in that child the pipeline smoke test hangs until the CPU-time signal ends it. One recorded timeout passed its 33 tests in 13 s when run directly. Raising `timeout_multiplier` to 60 did not help; `process_isolation = "forkserver"` did (that mutant then survived in 41 s), and the rerun used it.

## Integrity baseline

- **Secrets:** gitleaks, files and all 86 commits: none.
- **Known vulnerabilities (osv-scanner):** `requirements.txt` 12 (httpx and httpcore); the Kaggle lock 30 (filelock 4.2.4); `app/pubspec.lock` 0. Rerun on 2026-12-19 (osv-scanner 2.8.0): `requirements.txt` 0, the Kaggle lock the same 30, `app/pubspec.lock` 0. Reachability of each finding: [`docs/osv-triage-2026-12-19.md`](../osv-triage-2026-12-19.md).
- **Branch coverage:** not run (pytest-cov is not installed in the test environment).

## Runs

| Command | Commit | Result | Exit code | Time |
| :-- | :-- | :-- | :-- | :-- |
| `pytest -q` (Linux, WSL) | `5d2f00d` | 659 passed, 1 skipped | 0 | 222 s |
| `pytest -q` (Windows) | `5d2f00d` + CI smoke test | 662 passed, 1 skipped | 0 | 815 s |
| `pytest` (Windows) | `4c48d7e` | 771 passed, 1 skipped, 12 xfailed | 0 | 1,091 s |
| `pytest` (Windows) | `dc70c7d` | 774 passed, 1 skipped, 12 xfailed | 0 | 992 s |
| `pytest` (Windows) | `34881c6`, final | 816 passed, 1 skipped, 12 xfailed | 0 | 697 s |
| `flutter test` in `app/` | `5d2f00d` | 172 passed | 0 | |
| `flutter test` in `app/` | `34881c6`, final | 200 passed, 1 skipped | 0 | |
| `tools/build_notebook.py --check-all` (Windows) | `34881c6`, final | 8 of 14 match; the 6 seed-run folders differ only by line endings. After the `.gitattributes` rule for `notebooks/kaggle/seed-runs/*/*.json`, a fresh Windows clone gives 14 of 14 (exit 0) | 1 | |
| mutmut | `5d2f00d` | score 0.594 | 0 | 78 min |
| mutmut, changed functions | `01eee5f` | score 0.675 (forkserver isolation) | 0 | 76 min |

The one skipped Python test needs a GPU. The 12 xfailed tests are the strict expected failures that pin defects F1 to F4 above. Three tests added after `4c48d7e` (a ledger missing a key, and the ledger written as UTF-8 on Windows) bring the count to 774, confirmed by the run at `dc70c7d`; the review fixes and P3 follow-ups add 42 more (816 at `34881c6`). The skipped app test is the R32 defect. `--check-all` passes on Linux CI; on Windows with `core.autocrlf` the six seed-run JSON files are checked out with CRLF line endings (they are committed with LF), so they differed from a fresh build until `.gitattributes` gave them `eol=lf`.

## Independent review

Three reads of the branch, each checked against the source before anything was changed:

- **agy (Gemini 4 Hydrogen, a different vendor), whole branch before the history rewrite (`4c48d7e` after it, same code):** 7 findings. Fixed: the ledger written in the locale's encoding (recording a look on Windows turned its "…" into byte 0x85), a ledger missing a key raising `KeyError`, the R24 figures mislabelled as capture sessions, J5 mixing two gaps, the evidence register's claim that no test annotation was read, the stale README count and this report's claim that F5 was pinned.
- **Fable (same vendor, a second read), whole branch:** stopped early, as briefed, on the label audit's test-split rows. The owner then chose to publish validation rows only and to record the audit as the ledger's sixth look; the branch's history was rewritten before any push so no commit holds the test rows.
- **Fable, code and tests at `dc70c7d`:** 14 findings, 2 at P2. Fixed: the CLI's default source could not be read back by the committed-ledger test, so a new look now needs `--source path:line`; the UTF-8 test only held on Windows, and now pins the encoding of the read and the write on any machine (each removal was planted and caught, including with `PYTHONUTF8=1`); a mistyped ledger path started a new ledger, a missing input gave a traceback, a non-finite threshold recorded a new row every time and a malformed ledger crashed (all now refused); the ledger is written with LF endings; the smoke test's SYNTHETIC guard and the R24 measurement now assert something that can fail. P3 follow-ups, all fixed: action-pin forms the checker did not parse (`faea92a`), an impossible date in a timestamp-shaped name raising `ValueError` in `group_sessions` (`4ca0b20`), `model.onnx` recorded as `null` or missing raising instead of FAILED (`e3c59c8`, F5), split-v2 (`eadda6e`) and parity (`653e27c`) property tests too loose to fail on their own, the Dart stamp test's fixture not separating the check order (`3a14eae`), and two recorders writing at once losing a look (`e1a83e4`).

## Not checked

- 30 of the 40 rules and 5 of the 9 integrity checks: the owner chose four groups, and the rest keep the checks they already had.
- Linux CI on this branch, and any run on a phone (the app tests ran as host tests on Windows).
- The Kaggle driver and notebook builder do not consult the test-look ledger yet: both are embedded in the committed notebooks, which must stay as they ran. The next notebook edition gets it.
- Mutation gaps outside the functions this branch changed are still possible gaps; none of the 603 survivors in the rerun has been triaged.
- The rerun's 1,155 catches outside the sample of 100.

## Decisions that are the owner's

The R24 fold grouping, whether and when to fix each defect above, and the D-FINE-L parity waiver (see [releases/README.md](../../releases/README.md)).
