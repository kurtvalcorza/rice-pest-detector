# Integrity checks

The steps in SKILL.md prove the code follows its rules. These checks cover what they cannot see: the code you run is the code you verified, the data stays right when the code is wrong, and a crash leaves no half-written state.

Added 2026-12-15. The tools here are recommendations; the commands below matched osv-scanner 2.7.1's and gitleaks 8.30.1's help text on 2026-12-16. `osv-scanner scan source -r .` exits 128 with "No package sources found" when there is no lockfile to read: exit 128 means nothing was scanned, not a pass. `gitleaks git --redact -v .` exits 1 on any finding, false positives included; list a confirmed false positive by fingerprint in `.gitleaksignore`, then check a planted token is still caught.

Semgrep, Bandit and CrossHair install as `uv tool` installs. `bandit -r scripts -q` and `semgrep scan --config p/python --metrics=off scripts`, run on this skill's `scripts/`, both flag the `shell=True` in `plant.py`, which is deliberate: `--test` is a shell command the caller writes. Semgrep exits 0 even with findings, so add `--error` when the exit code is a gate; it also downloads its ruleset on each run.

## Baseline: run on every pass

Run these in step 3, next to the test baseline, and put their counts in the report.

| Check | Command | Records |
| :--- | :--- | :--- |
| Known-vulnerable dependencies | `osv-scanner scan source -r .` (v2; v1 is `osv-scanner -r .`) | vulnerabilities by package and severity |
| Secrets in code and history | `gitleaks git --redact -v .` (v8.19+; older is `gitleaks detect --redact`) | findings by file and commit |
| CI actions pinned to a commit | the test below, when the repo has `.github/workflows` | unpinned `uses:` lines |
| Code no test reaches | `python -m coverage run --branch -m pytest -q`, then `python -m coverage report -m --include=<files that enforce the rules>` | uncovered branches in rule-enforcing code |

- Always pass `--redact`: a real secret must not land in the transcript or a log.
- A finding is reported, not fixed on the spot: a vulnerable pin or a leaked key is outside the listed rules unless the owner adds it. A leaked key is rotated first; removing it from history does not un-leak it.
- A missing tool is a finding. Say it was not run, and say so in the PR before adding it as a dependency.
- Read the coverage report before mutation testing: an uncovered branch in rule code is a gap mutmut would take 12 minutes to show.
- For TypeScript, use the test runner's coverage (`vitest --coverage`, `jest --coverage`) with branch numbers.

A tag such as `@v4` can be moved to other code; a 40-character commit cannot. Keep the tag in a comment above the line. Adjust the path to the test's folder:

```python
import re
from pathlib import Path

import pytest

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.y*ml"))
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_action_is_pinned_to_a_commit(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        match = USES.match(line)
        if match and not match.group(1).startswith("./"):
            assert re.search(r"@[0-9a-f]{40}$", match.group(1)), f"{path.name}: {line.strip()} is not pinned"
```

Plant: change one pin to `@v4`; the test must fail.

## Offline tests and live drift

The default run makes no network calls, so results repeat and an accidental call fails loudly. Tests that need a real source are marked `live`, excluded by default (`addopts = "-m 'not live'"` in `pyproject.toml`), and run on a schedule. In `tests/conftest.py`:

```python
import socket

import pytest


def _blocked(*args, **kwargs):
    raise RuntimeError("network blocked in tests; mark the test 'live' if it needs a real source")


@pytest.fixture(autouse=True)
def _block_network(request, monkeypatch):
    if request.node.get_closest_marker("live") is not None:
        return
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                        (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, _blocked)


def pytest_configure(config):
    config.addinivalue_line("markers", "live: needs a real source; excluded from the default run")
```

Default tests read recorded answers kept in `tests/fixtures`, written by a script run by hand, never by the tests. Note every trim of a recorded answer beside it.

To catch the real source changing under the recordings, run `pytest -m live` weekly in CI: scheduled and manual only, `permissions: contents: read`, no secrets, JUnit results kept 90 days.

## Candidates for step 1

Offer these as rules when the project has the matching code. Like any rule, each needs a harm and goes in only when the owner picks it. Each needs a planted bug before it counts.

### Supply chain

| Rule | Check | Plant |
| :--- | :--- | :--- |
| Installs are the versions that were tested | Lockfile with hashes: `uv lock`, `pip-compile --generate-hashes`, `npm ci` from `package-lock.json`. CI fails on drift | Edit every hash of one package in the file the install reads (a package passes if any one of its hashes matches); the install must refuse. For a hashed requirements file, install into a new venv with `uv pip install --require-hashes -r` or `pip install -r`; for `uv.lock`, `uv sync --locked`. Three ways the plant goes unnoticed (uv 0.13.15, 2026-12-16): `uv run --with-requirements` does not check hashes; `uv pip install -r` without `--require-hashes` accepts a line with no hash and fetches a missing dependency unpinned; a venv that already has the package is not checked again |
| No known insecure patterns in the code | Semgrep with the registry's Python ruleset (`semgrep scan --config p/python --metrics=off --error`; fetched on each run, so not pinned: save the rules to a file and pass that to `--config` when the result must repeat), Bandit for Python (`bandit -r <src> -q`) | Add a `subprocess(..., shell=True)` with user input; the scan must flag it |
| Shipped artifacts trace back to a commit | Only when the project publishes packages or images: SBOM with Syft, provenance with GitHub `actions/attest-build-provenance`, signing with Sigstore cosign | Verify a rebuilt artifact against a different commit's attestation; it must fail |
| `torch.load` of weights from outside the project runs no code (other loaders, such as `torch.hub.load`, `torch.jit.load`, `pickle.load`, `joblib.load` and `numpy.load(..., allow_pickle=True)`, are not covered by this rule: list any the project uses and check them by hand) | The Semgrep rule below, which counts only when run on Linux (WSL or CI; it skips on Windows), with `--error` in CI. Bandit 1.9.4's B614 flags `torch.load` without `weights_only=True`, but not a `pickle_module` passed with `weights_only=True` | Add `torch.load(path)`, `torch.load(path, weights_only=False)` or a `pickle_module=` argument on a downloaded file; the scan must flag each |

`torch.load` reads a pickle, and a pickle can run any code while it loads. Models saved with unsafe Python serialisation on Hugging Face can be exploited and shared, and many potentially vulnerable ones were found (Casey et al. 2024, arXiv:2410.04490). Malicious code poisoning of pre-trained model hubs has been measured too (Zhao et al. 2024, arXiv:2409.09368).

The rule: a weight file the project did not make itself is never loaded with `torch.load` unless `weights_only=True` is passed, and never with `weights_only=False` or a `pickle_module`. Prefer safetensors. What PyTorch does (docs read 2026-12-19, https://docs.pytorch.org/docs/2.16/notes/serialization.html and the `torch.load` page):

- From 2.6, `torch.load` uses `weights_only=True` only if `pickle_module` is not passed. Before 2.6 the default is False.
- `weights_only=True` loads only tensors, primitive types and dictionaries, plus the classes added to the allowlist with `torch.serialization.add_safe_globals` or the `safe_globals` context. Each added class widens what a file can make the loader build, so review it like the rule.
- `weights_only=False` "can result in arbitrary code execution". The `torch.load` page says never to load data from an untrusted source.
- `weights_only=True` needs the zipfile format, so a checkpoint saved before 1.6 is refused.

So write `weights_only=True` out even on 2.6 or later: the default does not hold once a `pickle_module` is passed, or on an older install. The rule flags every `torch.load` without it, also one written as `from torch import load`. A file the project made itself is marked on its line with `# nosemgrep: torch-load-pickle` and the reason.

```yaml
rules:
  - id: torch-load-pickle
    languages: [python]
    severity: ERROR
    message: >-
      torch.load runs pickle. On a file the project did not make, pass
      weights_only=True and no pickle_module, or load safetensors instead.
    pattern-either:
      - patterns:
          - pattern: torch.load(...)
          - pattern-not: torch.load(..., weights_only=True, ...)
      - pattern: torch.load(..., pickle_module=$M, ...)
```

Save it as a file and pass that to `--config`: `semgrep scan --config <rule file> --metrics=off --error <src>`. Checked 2026-12-19 with Semgrep 1.189.0 in WSL: a file with four plants (no `weights_only`, `weights_only=False`, `weights_only=True` with a `pickle_module`, and a bare `load` from `from torch import load`) gave 4 findings and exit 1; a file with only `weights_only=True` loads and a safetensors `load_file` gave none and exit 0. The same Semgrep on Windows stopped with exit 2 (a `socketpair` error) before it scanned anything that day, so run it in WSL or Linux CI. The source skill's own tests run this rule on both files on Linux; those tests are not copied here.

### Data at rest

| Rule | Check | Plant |
| :--- | :--- | :--- |
| Stored rows obey the rules even when the code has a bug | Database constraints: `CHECK`, `FOREIGN KEY`, `UNIQUE`, `NOT NULL`. Test that the bad insert raises | Drop the constraint in the migration; the test must fail |
| Bad input stops at the boundary | pydantic (Python), zod (TypeScript), pandera for dataframes, with property tests that generate invalid input | Loosen one field's validator |
| Models and datasets are the files that were checked | A sha256 manifest written when the artifact is made and checked on every load | Flip one byte in a copy of the artifact; the load must refuse |

For a model pipeline repo, use model-dependabot instead of hand-rolling the manifest (see its README; this repository's manifests are in `models/dependabot/`). It records a pinned inventory of the weight files (hashed), the locked environment, the base models and the training data. It checks that inventory against advisories and weight-file scans and watches upstream for retractions, licence changes and removals. `model-dependabot inventory audit` says which entries are verified and which are only declared. Either way, the verifier pass still owns the rule that the code *loads* only the recorded files: plant a load of an unrecorded file and check a test refuses it.

### Model to code, and crashes

A TLA+ or Quint model proves the design, not the code. Bridge them:

- Write a Hypothesis stateful test (`RuleBasedStateMachine`) with one `@rule` per model action and one `@invariant` per model invariant, run against the real code. Plant the bug the model already catches (drop a lock, skip a retry check); the stateful test must catch it too. Derandomise the search by default so CI repeats, and let an environment variable run that many random sequences instead.
- Test crash consistency by failing at each write step: patch the write, rename or commit call to raise on its k-th call, for every k. After each failure, a reader must see the old state or the new one, never a mix. A safe file write is temp file in the same folder, `fsync`, then `os.replace`. Plant a plain overwrite in its place.

### Model inputs

For a project that trains a model and serves it somewhere else (an export, an app, a browser).

| Rule | Check | Plant |
| :--- | :--- | :--- |
| Serving prepares an input the same way training does | A property test: for random images (random sizes, RGB and BGR sources, each EXIF orientation tag), the deployed preprocessing and the training transform with augmentation off give the same tensor within a tolerance the rule states. Cover resize, normalisation mean and std, colour order and EXIF orientation. When serving is in another language, save the training transform's tensors for a fixed image set and compare the serving code against those files | Swap the mean and std; swap RGB and BGR; drop the EXIF rotation. Each must fail the test |

Missing or wrong preprocessing is among the most frequent faults in deep learning code (Humbatova et al. 2020, arXiv:1910.11015), and data preparation is the most bug-prone stage (Islam et al. 2019, arXiv:1906.01388). Such faults crash nothing, and ML implementation errors can go unnoticed because their symptoms look like noisy data or poor optimisation (Selsam et al. 2017, arXiv:1706.08605). A smoke run on synthetic data does not catch them, so the rule has to.

### Tooling code

For a project whose `tools/` or `scripts/` folder writes records, exports models or decides anything. Such folders grow past the package they serve, without its checks.

| Rule | Check | Plant |
| :--- | :--- | :--- |
| Scripts that write a record or a release file are type-checked like the package | The type checker's configured paths include the folder; list any excluded file with its reason | Pass a `str` where a tool's function takes a `Path`; the type check in CI must fail |
| Tools import the installed package, not a patched path | Install the project (`pip install -e .` or `uv sync`) and share helpers through a real package. `git grep -n "sys.path" -- tools scripts` returns only listed exceptions, such as a file that must run alone in a notebook | Add a `sys.path.insert` to a tool; the check must flag it |

A large folder need not be fixed at once: record today's count, fail when it rises, and lower it as files are touched.

### Other languages and inputs

| Need | Tool |
| :--- | :--- |
| Mutation testing for TypeScript | Stryker (`npx stryker run`) |
| Mutation testing for Dart | The `mutation_test` package; confirm it still exists and runs before relying on it |
| An HTTP API against its OpenAPI spec | Schemathesis, pointed at a local server only |
| Parsers that read untrusted input | Atheris (Python) or Jazzer.js, when Hypothesis generators do not reach the inputs that matter |

## Code that guesses: held-out evaluation

A classifier, matcher or discovery heuristic passes its tests on the cases it was built from. To know how often it is right, measure it on cases it has never seen.

- Write the protocol before collecting any case: the unit counted, what makes a case positive, the metrics (sensitivity, precision, false closures). Later changes go under "Amendments" with a date and reason; nothing above is edited.
- Exclude every case already in the test fixtures, cases whose state is changing on the day, and cases about a named person.
- The owner approves or strikes the candidates before the set is frozen. Report the scores with the commit they were measured at.

## What none of this checks

Whether the rules are the right ones. Keep the step 1 list in the repo as rule, harm, enforcing line and check ID, so a missing check is visible. Choosing the rules stays with the owner.
