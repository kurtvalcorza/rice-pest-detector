# Mutation testing with mutmut

Tested with mutmut 3.10.0 on Python 3.12 in WSL (Linux on Windows), 2026-12-11. The timeout recheck was added 2026-12-16; its separate limit for the no-mutant run was added 2026-12-17. mutmut does not run on Windows itself. This repository's own run is reported in `docs/verifier-pass/README.md` ("Mutation testing").

## Configure

`[tool.mutmut]` in `pyproject.toml`.

- `only_mutate`: the files that enforce the rules. Time a small run before a full one.
- `also_copy`: every folder the tests read. A test that reads a folder mutmut does not copy (`.github/` for a workflow pin test) fails mutmut's first full run and stops it: copy the folder, or leave the test out when it reaches no mutated file.
- `pytest_add_cli_args`: `-x`, `-o tmp_path_retention_policy=none`, and leave out tests that compare sources or depend on real time. That includes a test that reads the code's imports or hashes its files: mutmut adds `import mutmut` to every mutated file, so an import audit against a lock file fails mutmut's clean run in this repository (2026-12-19). Deselect it with `--deselect`, and say why in a comment beside it. mutmut counts any failure as a catch, so a flaky test inflates the score.

mutmut names a mutant after its file path with only a leading `src.` removed (`tools/a.py` gives `tools.a.x_f__mutmut_1`), and switches it on only when the running function's `__module__` matches. Tests that import the code bare from another folder (`sys.path.insert(0, "tools")`, then `import a`) leave every mutant off: mutmut 3.10.0 stops with "tests recorded trampoline hits but none match any mutant key", and an older run may report a score over the few that matched. Use package imports, or an import hook in `tests/conftest.py`, active only under mutmut, that loads each file in `only_mutate` once as its full name:

```python
import importlib.util, os, sys, tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = str(ROOT / "tools")


class _MutatedToolsAsPackage:
    def __init__(self, names):
        self.names = frozenset(names)

    def find_spec(self, name, path=None, target=None):
        return importlib.util.spec_from_loader(name, self) if name in self.names else None

    def create_module(self, spec):
        full = f"tools.{spec.name}"
        if full not in sys.modules:  # loaded once: also after a bare import of a sibling, or a preload
            real = importlib.util.spec_from_file_location(full, os.path.join(TOOLS, f"{spec.name}.py"))
            module = importlib.util.module_from_spec(real)
            sys.modules[full] = module
            try:
                real.loader.exec_module(module)
            except BaseException:
                del sys.modules[full]
                raise
        return sys.modules[full]

    def exec_module(self, module):
        pass


if os.environ.get("MUTANT_UNDER_TEST"):
    globs = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]["only_mutate"]
    sys.meta_path.insert(0, _MutatedToolsAsPackage(Path(g).stem for g in globs if g.startswith("tools/")))
```

Test it in a subprocess with `MUTANT_UNDER_TEST=stats` set and unset: the module's `__name__` is `tools.a` only with it, and a module preloaded as `tools.a` is the same object as a later bare `import a`. Mutants of code the tests reach only through a subprocess (`python tools/a.py`) run as `__main__` and never switch on: they show as "no tests".

Give each mutant run its own temp root in `tests/conftest.py`. Parallel runs otherwise delete each other's temp folders, and the crash counts as a catch:

```python
@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if os.environ.get("MUTANT_UNDER_TEST"):
        config.own_temp_root = tempfile.mkdtemp(prefix="pytest-mutant-")
        os.environ["PYTEST_DEBUG_TEMPROOT"] = config.own_temp_root


def pytest_unconfigure(config):
    if root := getattr(config, "own_temp_root", None):
        os.environ.pop("PYTEST_DEBUG_TEMPROOT", None)
        shutil.rmtree(root, ignore_errors=True)
```

## Run

Check C: first. A WSL job is limited by C:, and `df /` hides that.

1. In Git Bash, `git bundle create <temp-folder>/b.bundle <branch>`.
2. In WSL, clone the bundle into a new `mktemp -d ~/mut-XXXXXX` folder, make a venv, then `uv pip install --require-hashes -r <the project's pinned test requirements>` (pinned test tools; without `--require-hashes`, uv accepts a line that has no hash and fetches a missing dependency unpinned) and `uv pip install mutmut==3.10.0`.
3. From that checkout with the venv active, run `scripts/mutation_run.sh` with `bash`, in the background.

Use a folder under `~/`, not `/tmp` or `/dev/shm`. When WSL stops an idle distro, `/tmp` is emptied, and a finished run's `mutants/` folder and venv go with it. Files in `/dev/shm` take up memory, and the page file grows around such a run.

The script handles what went wrong before:

| Trap | What it does |
| :--- | :--- |
| A mutant that loops forever is stopped with SIGXCPU, and WSL saves a 2 to 9 GB crash dump in `%LOCALAPPDATA%\Temp\wsl-crashes` | `prlimit --core=1`. `ulimit -c 0` is ignored for these dumps |
| mutmut reads the rest of a script piped on stdin | `< /dev/null` |
| A full C: detaches the WSL disk and kills every session in it | Stops the run when C: has under 10 GB free or the folder passes 3 GB. A suite that exports PyTorch or ONNX models in its tests writes more: in this repository each run wrote about 4 GB and the 3 GB guard stopped it. Raise `MAX_USED_MB` for such a suite (12288 there) and keep the 10 GB floor |
| torch, numpy or OpenMP threads spin in mutmut's forked workers and use up the CPU-time limit, so every mutant of that code is counted as a timeout, which inflates the score. | Exports `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1`. |
| Even with one thread, a suite that imports PyTorch can hang in mutmut's default `fork` isolation: each mutant is forked from a process that already ran the suite, and the child blocks (one test sleeping, 2 s of CPU in 400 s) until the CPU-time signal ends it. In this repository (2026-12-19) a run recorded 660 timeouts; one of them passed its 33 tests in 13 s when run directly. Raising `timeout_multiplier` to 60 did not help | Set `process_isolation = "forkserver"` in `[tool.mutmut]` for suites that import PyTorch. The same mutant then finished as survived in 41 s, and a 1,858-mutant run had no timeouts. The timeout recheck below still catches this if it is missed |
| False catches | Reruns 200 random catches one at a time |
| False timeouts, which also count toward the score | Reruns up to 200 random timeouts one at a time: the tests with that mutant switched on (`MUTANT_UNDER_TEST`) and a wall-clock limit of `TIMEOUT_LIMIT_S` (600 s). Tests that pass mean the timeout was false. The tests must pass with no mutant first, or a broken setup would make every timeout look real. That first run has its own limit, `BASELINE_LIMIT_S` (7200 s): a suite slower than 600 s would otherwise be killed and the recheck would never start |

A run stopped part-way leaves a half-written `mutants/` folder. Start again in a new checkout.

## Read the result

- Score = (killed + timeout) / total, quoted with the commit and the files in `only_mutate`: it says nothing about code outside them. The script prints it only after both rechecks are clean. If any recheck finds a false catch or a false timeout, the score is wrong: find the cause and run again.
- What the score means: the share of first-order mutants, one small change each, that the tests catch in those files. It is not the share of real faults they would catch. Just et al. 2014 (DOI:10.1145/2635868.2635929; 357 real faults in 5 Java programs) found 73% of real faults coupled to the mutants that common operators make and 27% not: 10% would need a new or stronger operator, and 17% are not coupled to mutants at all. So a high score does not show real faults would be caught. Report the surviving mutants by name and what each changes, not only the score. The planted bugs of step 5, written per rule, cover some of what mutants miss.
- Read every survivor with `mutmut show <name>`. Ignore changed wording, equivalent code and other-platform branches. Write a test for the rest, then confirm it with `plant.py`.
- To check those tests, don't rerun only the survivors with `mutmut run NAME...`: once the tests have changed, that resets every other mutant's result to pending, and the score then counts only the rerun. Run plain `mutmut run` afterwards to finish the pending ones, and quote the score from that full run.
- A test that uses a fixture with `scope="module"` or wider can be missed. mutmut links code to the tests that ran it, and the fixture's code runs only for the first test that needs the fixture. So for a mutant in that code, mutmut runs only that first test, and a catch by any later test is reported as a survivor. To check a survivor yourself, from `mutants/` with the venv active, run `MUTANT_UNDER_TEST=<name> python -m pytest -q <test file>`: a nonzero exit means the tests catch it. Run it with an unknown name first: that run must pass. This works because the mutant is switched on by that variable, so it changes no result in mutmut's records. For your own new tests, it is also how to confirm each kills its mutant.
- Not every change to a string is equivalent. A dictionary key, a label or a value that is compared changes what the code records. Only messages are safe to ignore.
- Aim to understand the survivors, not to reach 100%.

Delete the WSL folder afterwards by its literal path, from PowerShell: `wsl.exe -d <distro> -- rm -rf --one-file-system /home/<user>/mut-AbC123`. Never build that path from a variable: an empty variable in an `rm` can wipe the whole home folder.
