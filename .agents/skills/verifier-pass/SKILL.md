---
name: verifier-pass
description: Checks whether a project's code does what it claims, by stating its important rules and testing them with property tests, type checks, mutation testing, model checking (TLA+/Quint), contracts (CrossHair) or proofs (Lean), plus integrity checks (vulnerable dependencies, secrets, data at rest, crash-safe writes), then an independent review. Use when the owner asks for a verifier pass, formal verification, property or mutation testing, or "is what we are doing right" about code.
---

# Verifier pass

Copied from the verifier-pass skill at agent-workspace ed0724d, cleaned for this public repository.

A verifier proves the code follows a rule. It cannot say the rule is the right one, so step 1 matters most. Worked example: this repository's `docs/verifier-pass/README.md`, with its rule list `docs/verifier-pass/rules-2026-12-18.md`.

A **planted bug** is a deliberate small fault in the code. A check counts only after it has caught one: tests that pass on correct code have shown nothing yet.

## Steps

### 1. List the rules

Read the README, decision log and the code that refuses, gates, splits, locks or records. Write each rule as one sentence a domain person could confirm, with the harm if it breaks: "No capture session is in both train and test; a leak would inflate the accuracy." Offer the integrity candidates in [INTEGRITY.md](INTEGRITY.md) that match the project's code: lockfiles, stored data, artifacts, crash-safe writes.

**Optional: an open-ended search first.** This step lists only rules the project already claims. To find ones nobody wrote down, do this before writing the list: give one subagent an open mission inside a valid delegation brief: read the code, the decision log and the committed results, and report anything unusual that would change what the project believes about its code or data if it were true. Use it when the project has results as well as code (a model, a benchmark, a study); skip it for a plain library.

- Keep the search on committed files. Restricted or personal data stays out, and so does any locked test set.
- Each thing it returns is a candidate, not a finding: one claim a named test could show to be false, the evidence with its file and line (or key, for a data record), what the evidence does not show, and the test that would decide it.
- Check every figure against its source yourself. Ask how many comparisons the search made: on a small dataset most apparent patterns are chance.
- A candidate about the code joins the rule list if a tool in step 2 could break it. A candidate about the data or the model is shown to the owner with the rule list. It joins the project's own list of untested claims, apart from any pre-registered gate, only after a reviewer who did not find it has read it, and is reported in step 8 as unchecked. The [evidence-pass](../evidence-pass/SKILL.md) skill is the full method for those.

Done when every rule has a harm, a file and line that enforces it (or "nothing does"), and the check it has today. Show the owner the list and ask by multiple choice which rules matter; the choice is the owner's.

### 2. Pick the cheapest tool that can break each rule

| The rule is about | Tool |
| :--- | :--- |
| Every input to a function | Property tests: Hypothesis (Python), `kiri_check` (Dart), fast-check (TypeScript) |
| A small pure Python function | CrossHair contracts |
| Wrong types crossing a boundary | mypy or `tsc --strict` |
| Overlapping runs, retries, locks, sync delay, crashes | TLA+ (`tla2tools.jar`, which needs Java) or Quint. When TLC runs out on integers or large ranges, Apalache checks the spec symbolically up to N steps (`quint verify` uses it), but only once every variable and constant has a `\* @type:` comment, which TLC ignores. Apalache's `check --length=N --inv=Name Spec.tla` exits 0 when nothing is violated, 12 on a violation (trace in `_apalache-out`), and anything else is a tool or type error, never a catch |
| Arithmetic or logic true for all sizes | Lean 4 (`lake`) |
| Rust: panics, overflow, unsafe code | Kani (bounded; needs a `#[kani::proof]` harness per check, no loop invariants; Linux only); Verus proves code against `requires`/`ensures` specs you write |
| C or C++: memory safety, assertions | CBMC or ESBMC (bounded model checking: also check the unwinding assertions pass, or bugs past the bound go unseen) |
| Whether the existing tests notice faults | Mutation testing |
| Dependencies, secrets, stored data, crash-safe writes, model vs real code | See [INTEGRITY.md](INTEGRITY.md) |

When a rule has no exact expected answer, as with a model's output, state a **metamorphic relation**: a change to the input whose effect on the output is known (Xie et al. 2011, DOI:10.1016/j.jss.2010.11.920, use them to test ML classifiers; Segura et al. 2016, DOI:10.1109/TSE.2016.2532875, survey the method). Each is a candidate for a Hypothesis property:

- Input order: shuffling the items in a batch or a file list leaves each item's predicted class the same and its scores equal within a stated tolerance (batched and threaded kernels can change the last bits), and its split and record exactly equal.
- Re-encoding: saving an image again without changing its pixels (another lossless encoder or compression level, other metadata) leaves its predicted class the same and its scores equal within a stated tolerance, and any rule keyed on the pixels gives exactly the same answer.
- Class names: permuting the class-name sidecar together with the label indices and the model's output columns leaves every named prediction unchanged. Permuting one without the others must be caught.
- Accidents of the run: a cold or a warm cache, one worker or several, files listed in another order, and a resumed or an uninterrupted run give the same answer. List what is allowed to differ, such as times. A cached result that differs from a fresh one means the cache key leaves out something the result depends on.

No study found measures how many faults such relations catch in data-pipeline code, so each needs a planted bug in step 5 like any other check.

Most projects need property tests, types and mutation testing. Add a model only where things overlap in time, and Lean only for a rule worth the upkeep. Give a Lean project a `lean-toolchain` file: without one, `lake` follows elan's `stable` and downloads about 3.5 GB whenever a new release is out. Adding a dependency needs a line in the PR saying so.

Done when each chosen rule has one tool, and each rule left out has a reason.

### 3. Baseline, in a worktree

Work in a new `git worktree` in a temp folder outside the repo: other sessions often hold the main checkout. Record the full suite's pass, skip and fail counts with the real exit code before any change.

Run the integrity baseline from [INTEGRITY.md](INTEGRITY.md) here too, on every pass: osv-scanner, gitleaks with `--redact`, and branch coverage of the rule-enforcing files. Record the counts; a missing tool is reported as not run.

Passing counts show the tests still pass, not that the output is unchanged. When the pass will change a CLI or pipeline, also record a **behaviour baseline** from the commit before the change: each scenario's argv, stdout, stderr and exit code, or its results with ids and times removed, plus the `git rev-parse HEAD:src` tree. The recorder refuses to write if `src/` has uncommitted changes or the tree differs; a test replays the scenarios on the new build and compares byte for byte.

### 4. Build the checks

- State the rule independently of the code. A property that calls the function to get its own expected answer always passes. Where the rule is hard to state, compare with a [slow reference](CLAIMS.md#a-slow-reference-as-the-rule).
- Ask of each check whether [a useless implementation could pass it](CLAIMS.md#could-a-useless-implementation-pass): one that returns nothing, or refuses everything. If so, it does not count.
- Never get a pass by [weakening the rule](CLAIMS.md#never-pass-by-weakening-the-rule): a looser tolerance, a narrower generator, a new skip. A rule that cannot be shown to hold is reported as open.
- A test that bad input is refused matches [the reason, and has a valid twin](CLAIMS.md#refused-for-the-right-reason) that is accepted.
- An `assert` that enforces a rule outside the tests disappears under `python -O`: [raise instead](CLAIMS.md#a-guard-that-only-some-builds-run).
- Make the generators reach ties, empty input, one item, limits and a matching pair. Random choice from a list rarely lands on the one combination that matters, so feed it in directly.
- In a model, include cases that must fail, with their expected result.
- Fix the seed so CI repeats, allow an override, and pass with 8 other seeds.
- Block the network in the default run and mark tests that need a real source `live`, so an accidental call fails loudly and results repeat. The snippet and a weekly drift job are in [INTEGRITY.md](INTEGRITY.md).
- In Lean, a proof that builds can still prove nothing. `sorry`, a new `axiom` and `native_decide` all pass `lake build`:
  - Set `warningAsError` in the lakefile, and build an axiom audit as a default target that CI runs with a plain `lake build`. Pattern: this repository's `formal/AxiomAudit.lean`, `formal/lakefile.toml` and the Lean job in `.github/workflows/tests.yml`.
  - Make the audit an allowlist: it fails on any axiom beyond `propext`, `Classical.choice` and `Quot.sound`. Never name the bad ones instead: `native_decide` adds a new axiom for each use, and its name changed between Lean versions (4.37 has no `Lean.ofReduceBool`).
  - Have the audit check that every module is imported and that the theorems the rules need exist by name. Check imports inside the audit, not with a CI grep: `public import` lines defeat a grep. The audit sees only the modules it imports, so walk the source folder and fail on any module missing from its imports, or a proof file nothing imports escapes it. Lake runs that check only when the audit compiles: always in CI from a fresh checkout, not after a cached local build.
  - The audit reads axioms, not what a theorem says. So commit the statements and every definition they use before an agent writes the proofs, then check that the later diff touches proof bodies only. An agent stuck on a proof tends to weaken the statement, or a definition under it.
  - If the project runs Lean code (fixtures, an executable), keep `partial`, `@[implemented_by]` and `@[extern]` out of the definitions the theorems cover: the code that runs would not be the code that was proved.
- For code that guesses (classifiers, matchers, discovery), passing tests on the fixtures it was built from proves little. Measure it on held-out cases under a protocol written before collecting them; see [INTEGRITY.md](INTEGRITY.md).

When a check exposes a real defect, fix it here if it breaks a listed rule. Otherwise report it.

### 5. Plant bugs

`scripts/plant.py` applies each bug, runs the tests and restores the file. Plant at least one per rule and per new check.

```bash
python <this skill>/scripts/plant.py bugs.json --cwd <worktree> --test "python -m pytest -q -x"
```

`--test` runs through the shell, which is `cmd.exe` on Windows: quote inside it with double quotes (`-m "not live"`), since single quotes reach pytest as part of the argument.

Read which test failed in the run's log: every run's output is saved beside bugs.json, in a folder named after it with `-runs` added (`--log-dir` to move it), and `caught by` only quotes the first failure lines. A test that compares sources (generated notebooks, golden copies) fails on any edit and hides a real gap, so leave it out of `--test`. `caught by timed out` means the tests hung, not that a test noticed the bug: find out why it hangs, or rerun it with a longer `--timeout`, before counting it.

Give each bug the test that should catch it, `"expect": "test_limit"` (any text of the failing test's line). A catch by another test is reported UNEXPECTED: a flaky test can make an unrelated bug look caught. After each catch `plant.py` also reruns the tests on the restored file and reports FLAKY if they still fail. That finds a test that fails every time, not one that fails one run in eight, so `expect` is the stronger check. Both count as not caught.

`plant.py` swaps one exact string. To plant a bug that replaces a whole behaviour ("this check trusts every input"), use a throwaway pytest plugin instead, so no source file changes. Patch the name where the code under test looks it up: after `from a import f`, patch `b.f`, not `a.f`.

```python
# plants/plant_b1.py: B1, ok() accepts every input
import mod

def pytest_configure(config):
    mod.ok = lambda x: True
```

```bash
PYTHONPATH=plants python -m pytest -q -x -p no:cacheprovider -p plant_b1
```

A nonzero exit with the expected test named means caught. Delete the plugin afterwards.

Commit `bugs.json` and [rerun it at each later pass](CLAIMS.md#keep-the-plants): a bug that was caught and now survives means a check has gone blind.

Done when every bug is caught, or is shown to change nothing, and the list is committed. Code whose removal changes nothing is dead: delete it.

### 6. Mutation testing (Python)

Read [MUTATION.md](MUTATION.md) first. It covers a disk-filling failure and a false score, both of which happened.

Done when a full run finished at the final commit, every survivor has been read, the ones that matter have a test, and 200 random catches and timeouts were rechecked one at a time.

### 7. Independent review

Hand the review to a reviewer running another vendor's model, or to a person. Send copies of the changed files, the code before, and a brief that asks the reviewer to plant its own bugs. Keep restricted or personal data out, diff context included.

A route is independent only while it runs another vendor's model, so confirm which model answered. If no independent route is available, a same-vendor review is a second read: call it that in the report.

Reproduce every finding. Run the reviewer's surviving bugs against the **full** suite: it usually runs a few files, so it overrates gaps another test already covers. Review the fixes in a second pass; it often finds more.

### 8. Report

Give the owner: rules checked, defects found, tests before and after, the mutation score with its commit and the files it covers, the surviving mutants by name, the integrity baseline counts, what is still unchecked, and what only the owner can confirm. State the model's assumptions as limits. End with the [trust section](CLAIMS.md#the-trust-section-of-the-report): what is shown, trusted, not claimed, and known to be open.

Say what the mutation score does not show. Most real faults are coupled to simple mutants, but not all: 73% in Just et al. 2014, 27% not (details in [MUTATION.md](MUTATION.md)). A high score does not show the tests would catch real faults, so list the survivors, not only the score.

Record the runs as a table, as in this repository's `docs/verifier-pass/README.md` ("Runs"), and put it in the PR or a `validation.md`:

| Command | Result | Exit code | Time |
| :-- | :-- | :-- | :-- |
| `pytest -q` at `5d2f00d`, before the pass | 662 passed, 1 skipped | 0 | 815 s |
| `pytest` at `34881c6`, final | 816 passed, 1 skipped, 12 xfailed | 0 | 697 s |

Exit codes are the command's own, with no pipe in front. Name the commit for each row and explain every skip.

Push, PR, review comment and merge each need the owner's yes, asked together by multiple choice. After a merge, rerun the suites on the merged `main`.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit. The scripts' own test suite was not copied; the scripts are the versions that suite covered at the commit named above.
