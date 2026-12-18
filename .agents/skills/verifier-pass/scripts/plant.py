"""Plant one bug at a time, run the tests, restore the file, and list the bugs no test caught.

    python plant.py bugs.json --cwd WORKTREE --test "python -m pytest -q -x"

bugs.json: [{"id": "B1", "file": "src/a.py", "old": "x <= 1", "new": "x < 1", "expect": "test_limit"}, ...]
`old` must occur exactly once in the file. `expect` is optional: text the failing test's line must contain (a test
name), so a catch by some other test is reported UNEXPECTED instead of caught.

After each catch the file is restored and the tests run once more: if they fail without the bug too, the catch is
reported FLAKY. One clean run finds a test that fails every time; a test that fails one run in eight usually passes
it, which is what `expect` is for. --no-recheck skips the clean run.

Every run's output is saved to a folder beside bugs.json (bugs-runs/ for bugs.json; --log-dir to choose another),
one file per run: baseline.log, <id>.log, <id>-recheck.log. "caught by" quotes the first failure lines; a runner that
prints expected ERROR lines on every run (Godot/GUT) is quoted by its own failure lines ("[Failed]") first.

Exit code 0: all caught; 1: some survived, were flaky or were caught unexpectedly; 2: could not run.
Run it in a worktree with the files committed: a killed run can leave a bug planted.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def run(command: str, cwd: Path, timeout: int, log: Path | None = None) -> tuple[bool, str, str]:
    """Return whether the tests passed, the first lines that name the failures, and every such line."""
    # A timeout must kill the tests too, not just the shell: the tests hold the output pipe, and waiting
    # for it would outlast the timeout with the bug still planted. kill_tree() does that: on Linux through
    # the session started here, on Windows with taskkill /T, which follows child processes on its own.
    # No `with` block: closing the pipes on the way out would wait for a child that still holds them.
    proc = subprocess.Popen(command, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                            start_new_session=sys.platform != "win32")
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        try:  # a child that escaped the kill can hold the pipes open: give it 5 s, then leave them
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        save(log, "timed out\n")
        return False, "timed out", "timed out"
    save(log, out + err)
    lines = [ANSI.sub("", x) for x in (out + err).splitlines()]
    # A failed test outranks an ERROR line: some runners print expected ERROR lines on every run.
    strong = [x for x in lines if x.startswith("FAILED") or "[E]" in x or "[Failed]" in x]
    weak = [x for x in lines if x.startswith("ERROR") and x not in strong]
    failures = strong + weak
    named = failures or [x for x in lines if x.strip()][-1:]
    return proc.returncode == 0, " | ".join(x.strip()[:160] for x in named[:3]), "\n".join(failures)


def save(log: Path | None, text: str) -> None:
    """Keep a run's output; a log that cannot be written must not stop the pass."""
    if log is None:
        return
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(text, encoding="utf-8", errors="replace")
    except OSError as error:
        print(f"could not save {log}: {type(error).__name__}: {error}", flush=True)


def log_name(name: str) -> str:
    return re.sub(r"[^\w.-]", "_", name)


def kill_tree(proc: subprocess.Popen[str]) -> None:
    """Kill the shell and everything it started."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bugs", type=Path)
    ap.add_argument("--test", required=True, help="test command; exit code 0 must mean every test passed")
    ap.add_argument("--cwd", type=Path, default=Path("."))
    ap.add_argument("--timeout", type=int, default=600, help="seconds per run")
    ap.add_argument("--no-recheck", action="store_true", help="do not rerun the tests on the restored file after a catch")
    ap.add_argument("--log-dir", type=Path, help="folder for each run's output (default: <bugs stem>-runs beside bugs.json)")
    args = ap.parse_args()

    stdout_reconfigure = getattr(sys.stdout, "reconfigure", None)
    if stdout_reconfigure:  # test output the console cannot encode must not crash the report
        stdout_reconfigure(errors="backslashreplace")
    if not args.cwd.is_dir():
        print(f"--cwd {args.cwd} is not a folder")
        return 2

    planted = []
    try:  # bad input is "could not run" (2), never "survived" (1)
        bugs = json.loads(args.bugs.read_text(encoding="utf-8-sig"))
        if not isinstance(bugs, list):
            raise TypeError("bugs.json must hold a list of bugs")
        if not bugs:
            raise ValueError("bugs.json holds no bugs")
        root, seen = args.cwd.resolve(), set()
        for bug in bugs:
            name, old, new, expect = str(bug["id"]), bug["old"], bug["new"], bug.get("expect")
            if name in seen:
                raise ValueError(f"{name}: two bugs share this id")
            seen.add(name)
            if not (isinstance(old, str) and isinstance(new, str)):
                raise TypeError(f"{name}: `old` and `new` must be strings")
            if expect is not None and not (isinstance(expect, str) and expect):
                raise TypeError(f"{name}: `expect` must be a non-empty string")
            path = args.cwd / bug["file"]
            if not path.resolve().is_relative_to(root):
                raise ValueError(f"{name}: {bug['file']} is outside --cwd")
            original = path.read_bytes()
            swapped = swap(original.decode("utf-8"), old, new)
            if swapped is None:
                print(f"{name}: `old` occurs {original.decode('utf-8').count(old)} times in {bug['file']}, "
                      "or is empty or equals `new`")
                return 2
            planted.append((name, path, original, swapped.encode("utf-8"), expect))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:  # ValueError: bad JSON, bad UTF-8
        print(f"could not read the bugs: {type(error).__name__}: {error}")
        return 2

    logs = args.log_dir or args.bugs.with_name(f"{args.bugs.stem}-runs")
    args.logs = logs
    passed, detail, _ = run(args.test, args.cwd, args.timeout, logs / "baseline.log")
    if not passed:
        print(f"the tests fail before any bug is planted: {detail}")
        return 2

    groups: dict[str, list[str]] = {"survived": [], "flaky": [], "unexpected": []}
    for name, path, original, changed, expect in planted:
        planted_ok, failed = False, ""
        try:
            write(path, changed)
            planted_ok = True
            passed, detail, failures = run(args.test, args.cwd, args.timeout, logs / f"{log_name(name)}.log")
        except OSError as error:
            failed = f"{type(error).__name__}: {error}"
        finally:
            restored = restore(name, path, original)
        if not restored:
            return 2
        if failed:
            print(f"{name}: could not {'run the tests' if planted_ok else 'plant the bug'}: {failed}")
            return 2
        clean = None if passed or args.no_recheck else run_clean(args, name)
        if clean is False:
            return 2
        if passed:
            verdict = "survived"
        elif clean == "fails":
            verdict = "flaky"
        elif expect is not None and expect not in failures:
            verdict = "unexpected"
        else:
            verdict = "caught"
        if verdict == "caught":
            print(f"{name}: caught by {detail}", flush=True)
        elif verdict == "survived":
            print(f"{name}: SURVIVED", flush=True)
        elif verdict == "flaky":
            print(f"{name}: FLAKY, the tests fail without the bug too: {detail}", flush=True)
        else:
            print(f"{name}: UNEXPECTED, caught by {detail}, not by {expect}", flush=True)
        if verdict != "caught":
            groups[verdict].append(name)
    caught = len(planted) - sum(len(g) for g in groups.values())
    print(f"{caught} of {len(planted)} caught" + "".join(f"; {k}: {', '.join(v)}" for k, v in groups.items() if v))
    return 1 if any(groups.values()) else 0


def run_clean(args: argparse.Namespace, name: str) -> str | bool:
    """Rerun the tests on the restored files: "passes" or "fails", or False when they could not start."""
    try:
        passed, _, _ = run(args.test, args.cwd, args.timeout, args.logs / f"{log_name(name)}-recheck.log")
    except OSError as error:
        print(f"{name}: could not rerun the tests without the bug: {type(error).__name__}: {error}")
        return False
    return "passes" if passed else "fails"


def swap(text: str, old: str, new: str) -> str | None:
    """Replace `old`, which must occur exactly once, keeping the file's own line endings.

    An `old` written with LF also matches a CRLF file: it is tried again with CRLF endings.
    """
    if not old or old == new:
        return None
    tries = [(old, new)]
    if "\r\n" in text and "\n" in old.replace("\r\n", ""):
        tries.append((to_crlf(old), to_crlf(new)))
    # Exactly once counts every spelling: once as LF and once as CRLF in a mixed file is twice.
    if sum(text.count(o) for o, _ in tries) != 1:
        return None
    o, n = next((o, n) for o, n in tries if text.count(o))
    return None if o == n else text.replace(o, n)  # o == n: only the line endings differed, a no-op


def to_crlf(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\n", "\r\n")


def write(path: Path, data: bytes) -> None:
    """Write the file and drop its cached bytecode: Python trusts a .pyc whose source has the same
    size and whole-second mtime, so a same-size bug planted and restored within a second would keep running."""
    path.write_bytes(data)
    if path.suffix == ".py":
        caches = {path.parent / "__pycache__"}
        try:  # PYTHONPYCACHEPREFIX keeps the bytecode in a tree of its own
            caches.add(Path(importlib.util.cache_from_source(str(path.resolve()))).parent)
        except NotImplementedError:
            pass
        for cache in caches:
            for pyc in cache.glob(f"{path.stem}.*.pyc"):
                pyc.unlink(missing_ok=True)


def restore(name: str, path: Path, original: bytes) -> bool:
    try:
        try:
            current: bytes | None = path.read_bytes()
        except FileNotFoundError:  # the tests deleted or moved it: write it back
            current = None
        if current != original:  # a plant write that failed may have changed nothing
            write(path, original)
        return True
    except OSError as error:
        print(f"{name}: COULD NOT RESTORE {path} ({type(error).__name__}: {error}): the bug is still in the file")
        return False


if __name__ == "__main__":
    sys.exit(main())
