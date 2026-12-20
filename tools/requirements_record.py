# Copied from agent-workspace skills/requirements-record (SPEC 0.1, commit bf0e7e1). Do not edit here; update the
# skill and copy it again.
"""Check a project's requirements record, the stage 0 file that fixes the release gates before any result is read.

Stdlib only, Python 3.11+. The record is `docs/requirements.md` in the project repo. Commands:

    requirements.py check <record>                 PASS, or FAIL with one `- problem` line each
    requirements.py fixed <record> [--repo DIR]    each gate's fixed date as a JSON list (warnings on stderr)

Rules (SPEC.md holds the full text; RQ numbers match):

    RQ1  Identity         section `## Identity`: project, record owner, date of first approval
    RQ2  Users and use    section `## Users and use`
    RQ3  Out of scope     section `## Out of scope`
    RQ4  Gates            section `## Gates` holds exactly one fence with the info string `toml gates`. Each
                          `[[gate]]` is a metric gate (id, metric, op ">=" or "<=", threshold a finite number, split,
                          unit, basis "point", "ci_lower" or "ci_upper", blocking a bool) or a manual gate (id,
                          kind "manual", description, blocking). Either may carry fixed_from (file, commit 7-40 hex,
                          date a TOML date). Ids match [a-z0-9-]+ and are unique; unknown keys fail
    RQ5  Done             section `## Done`
    RQ6  Constraints      section `## Constraints`
    RQ7  Change log       section `## Change log`
    RQ8  Links            optional, not checked here

Fingerprint: SHA-256 of the gate's canonical JSON (threshold cast to float, fixed_from left out), so comments,
whitespace and `1` versus `1.0` change nothing.

Clock: change_kind says how an edit treats a gate's fixed date: "same", "tighter" (keeps the clock) or "reset"
(looser threshold, changed op, metric, split, unit, basis or kind, blocking true to false). When several fields
change, "reset" wins.

Fixed dates: fixed_gates walks the record's mainline git history (first parents, each merge diffed against its first
parent, following renames), oldest first, and gives each current gate its own clock: first appearance, or the
verified fixed_from commit of the latest version (edits count until a reset), moved forward by every reset; a
fixed_from kept after a reset is ignored with a warning. Dates are the committer date as a UTC calendar day. It
refuses a shallow clone, missing git, an uncommitted record, a bad fixed_from, a version git cannot read (or that is
not UTF-8) and a last version whose gates differ from the committed file; a version that is not a valid record is
skipped with a warning.

Exit codes: 0 ok; 1 the record fails or the dates cannot be worked out; 2 bad arguments.
"""

from __future__ import annotations

import hashlib
import json
import math
import argparse
import re
import subprocess
import sys
import tomllib
from datetime import UTC, date, datetime
from pathlib import Path

RQ_HEADINGS = ("## Identity", "## Users and use", "## Out of scope", "## Gates", "## Done", "## Constraints",
               "## Change log")
GATE_INFO = "toml gates"
OPS = (">=", "<=")
BASES = ("point", "ci_lower", "ci_upper")
METRIC_KEYS = {"id", "metric", "op", "threshold", "split", "unit", "basis", "blocking", "fixed_from"}
MANUAL_KEYS = {"id", "kind", "description", "blocking", "fixed_from"}
FIXED_FROM_KEYS = {"file", "commit", "date"}
# Fields whose change resets a gate's clock, whatever the new value is.
RESET_FIELDS = ("op", "metric", "split", "unit", "basis", "kind")


class RecordError(Exception):
    """The record cannot be read as a requirements record (no or several gates blocks, bad TOML)."""


def _text(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _number(value: object) -> bool:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))  # an int too big for a float overflows: not a finite number
    except OverflowError:
        return False


def extract_block(text: str) -> str:
    """Return the body of the one fence whose info string is exactly `toml gates`."""
    blocks: list[str] = []
    fence = ""  # the opening backtick run while inside any fence
    info = ""
    body: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not fence:
            opened = re.match(r"^ {0,3}(`{3,})(.*)$", line)
            if opened and "`" not in opened.group(2):
                fence, info, body = opened.group(1), opened.group(2).strip(), []
        elif re.fullmatch(r" {0,3}`{%d,}\s*" % len(fence), line):
            if info == GATE_INFO:
                blocks.append("\n".join(body) + "\n")
            fence = ""
        else:
            body.append(line)
    if len(blocks) != 1:
        raise RecordError(f"gates: found {len(blocks)} fenced blocks with the info string `{GATE_INFO}`, need exactly 1"
                          if blocks else f"gates: no fenced block with the info string `{GATE_INFO}`")
    return blocks[0]


def parse_gates(block: str) -> list[dict]:
    try:
        data = tomllib.loads(block)
    except tomllib.TOMLDecodeError as err:
        raise RecordError(f"gates: not valid TOML: {err}") from err
    gates = data.get("gate")
    if not isinstance(gates, list) or not all(isinstance(g, dict) for g in gates):
        raise RecordError("gates: need at least one [[gate]] table")
    return gates


def _validate_fixed_from(label: str, value: object) -> list[str]:
    if not isinstance(value, dict):
        return [f"{label}.fixed_from: must be a table with file, commit and date"]
    problems = [f"{label}.fixed_from: unknown key {k!r}" for k in sorted(value.keys() - FIXED_FROM_KEYS)]
    if not _text(value.get("file")):
        problems.append(f"{label}.fixed_from.file: must be a non-empty string")
    commit = value.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        problems.append(f"{label}.fixed_from.commit: must be 7 to 40 hex characters")
    when = value.get("date")
    if not isinstance(when, date) or isinstance(when, datetime):
        problems.append(f"{label}.fixed_from.date: must be a TOML date like 2026-10-02, not quoted")
    return problems


def validate_gates(gates: list[dict]) -> list[str]:
    """Every problem with the gates, as "field: what is wrong"; empty when they are valid."""
    problems: list[str] = []
    seen: set[str] = set()
    if not gates:
        return ["gates: need at least one gate"]
    for index, gate in enumerate(gates, start=1):
        gate_id = gate.get("id")
        label = f"gate {gate_id}" if _text(gate_id) else f"gate #{index}"
        if not isinstance(gate_id, str) or not re.fullmatch(r"[a-z0-9-]+", gate_id):
            problems.append(f"{label}.id: must match [a-z0-9-]+")
        elif gate_id in seen:
            problems.append(f"{label}.id: duplicate id")
        else:
            seen.add(gate_id)
        manual = "kind" in gate
        allowed = MANUAL_KEYS if manual else METRIC_KEYS
        problems += [f"{label}: unknown key {k!r}" for k in sorted(gate.keys() - allowed)]
        if manual:
            if gate["kind"] != "manual":
                problems.append(f"{label}.kind: must be \"manual\" when present")
            if not _text(gate.get("description")):
                problems.append(f"{label}.description: must be a non-empty string")
        else:
            for key in ("metric", "split", "unit"):
                if not _text(gate.get(key)):
                    problems.append(f"{label}.{key}: must be a non-empty string")
            if gate.get("op") not in OPS:
                problems.append(f"{label}.op: must be \">=\" or \"<=\"")
            if not _number(gate.get("threshold")):
                problems.append(f"{label}.threshold: must be a finite number")
            if gate.get("basis") not in BASES:
                problems.append(f"{label}.basis: must be one of {', '.join(BASES)}")
        if not isinstance(gate.get("blocking"), bool):
            problems.append(f"{label}.blocking: must be true or false")
        if "fixed_from" in gate:
            problems += _validate_fixed_from(label, gate["fixed_from"])
    return problems


def canonical(gate: dict) -> dict:
    """The gate without fixed_from and with threshold as a float (-0.0 as 0.0), the form that is fingerprinted.
    Call it on validated gates only: a threshold too big for a float raises OverflowError."""
    out = {k: v for k, v in gate.items() if k != "fixed_from"}
    if "threshold" in out:
        out["threshold"] = float(out["threshold"]) + 0.0  # + 0.0 turns -0.0 into 0.0
    return out


def fingerprint(gate: dict) -> str:
    text = json.dumps(canonical(gate), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def change_kind(old: dict, new: dict) -> str:
    """How an edit treats a gate's clock: "same", "tighter" (keeps it) or "reset" (results must be re-read)."""
    if fingerprint(old) == fingerprint(new):
        return "same"
    if any(old.get(k) != new.get(k) for k in RESET_FIELDS):
        return "reset"
    if old.get("blocking") is True and new.get("blocking") is False:
        return "reset"
    if "threshold" in old and "threshold" in new:
        before, after = float(old["threshold"]), float(new["threshold"])
        if (new["op"] == ">=" and after < before) or (new["op"] == "<=" and after > before):
            return "reset"
    return "tighter"


def check_sections(text: str) -> list[str]:
    headings = {line.strip() for line in text.replace("\r\n", "\n").split("\n")}
    return [f"{h}: section missing" for h in RQ_HEADINGS if h not in headings]


def check_text(text: str) -> list[str]:
    """Every problem with a record's text: sections, the gates block and each gate."""
    problems = check_sections(text)
    try:
        problems += validate_gates(parse_gates(extract_block(text)))
    except RecordError as err:
        problems.append(str(err))
    return problems


class HistoryError(Exception):
    """The gates' fixed dates cannot be worked out from git: no git, shallow clone, uncommitted record or a bad
    fixed_from."""


def _git(repo: Path, *args: str) -> str:
    """Run git with paths shown as they are (core.quotePath=false); its output must be UTF-8."""
    try:
        done = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=repo, capture_output=True,
                              check=False)
    except OSError as err:
        raise HistoryError(f"git: cannot run git ({err})") from err
    if done.returncode != 0:
        raise HistoryError(f"git {' '.join(args)}: {done.stderr.decode('utf-8', 'replace').strip()}")
    try:
        return done.stdout.decode("utf-8")
    except UnicodeDecodeError as err:
        raise HistoryError(f"git {' '.join(args)}: the output is not UTF-8 text ({err.reason} at byte "
                           f"{err.start})") from err


def _unquote(name: str) -> str:
    """A path as git prints it: names with a quote, a backslash or a control character come C-quoted even with
    core.quotePath=false."""
    if not (len(name) >= 2 and name[0] == name[-1] == '"'):
        return name
    escapes = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}
    out, body, i = bytearray(), name[1:-1], 0
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body):
            if re.fullmatch(r"[0-7]{3}", body[i + 1:i + 4]):
                out.append(int(body[i + 1:i + 4], 8))
                i += 4
                continue
            if body[i + 1] in escapes:
                out.append(escapes[body[i + 1]])
                i += 2
                continue
        out += body[i].encode("utf-8")
        i += 1
    return out.decode("utf-8", "surrogateescape")


def _utc_day(iso: str) -> str:
    return datetime.fromisoformat(iso.strip()).astimezone(UTC).date().isoformat()


def _versions(repo: Path, rel: str) -> list[tuple[str, str, str]]:
    """(sha, UTC day, path at that commit) for every mainline commit that changed the record, oldest first. The
    walk follows first parents only and diffs a merge against its first parent, so a merge that changes the record
    is a version of its own, dated when the change reached the mainline."""
    out = _git(repo, "log", "--first-parent", "--diff-merges=first-parent", "--follow", "--name-only",
               "--format=%H%x09%cI", "--", rel)
    found: list[tuple[str, str, str]] = []
    for line in out.split("\n"):
        if re.fullmatch(r"[0-9a-f]{40}\t\S+", line):
            sha, when = line.split("\t")
            found.append((sha, _utc_day(when), ""))
        elif line and found and not found[-1][2]:
            found[-1] = (*found[-1][:2], _unquote(line))
    for sha, _, path in found:
        if not path:
            raise HistoryError(f"git log: no path of {rel} listed for commit {sha[:7]}")
    return found[::-1]


def _added_clock(sha: str, day: str, gate: dict) -> tuple[str, str, str, dict | None]:
    """The clock of a gate not reset since the commit that added it: that commit, or the gate's fixed_from (verified
    once the walk ends), which wins when present in the version walked."""
    ref = gate.get("fixed_from")
    return (sha, day, "first appearance", None) if ref is None else (sha, day, "fixed_from", ref)


def _verify_fixed_from(repo: Path, label: str, ref: dict) -> tuple[str, str]:
    """The full sha and ISO day of a fixed_from commit, after checking it exists, touched the file and was
    committed on the stated UTC day."""
    commit = _git_or_none(repo, "rev-parse", "--verify", "--quiet", f"{ref['commit']}^{{commit}}")
    if commit is None:
        raise HistoryError(f"{label}.fixed_from: commit {ref['commit']} does not exist in this history")
    commit = commit.strip()
    touched = _git(repo, "show", "--diff-merges=first-parent", "--name-only", "--format=", commit).split("\n")
    if ref["file"] not in (_unquote(name) for name in touched):
        raise HistoryError(f"{label}.fixed_from: commit {ref['commit']} did not touch {ref['file']}")
    day = _utc_day(_git(repo, "show", "-s", "--format=%cI", commit))
    if day != ref["date"].isoformat():
        raise HistoryError(f"{label}.fixed_from: commit {ref['commit']} was committed on {day} (UTC), "
                           f"not {ref['date'].isoformat()}")
    return commit, day


def _git_or_none(repo: Path, *args: str) -> str | None:
    try:
        return _git(repo, *args)
    except HistoryError:
        return None


def _change_log(text: str) -> str:
    match = re.search(r"^## Change log[ \t]*$(.*?)(?=^## |\Z)", text.replace("\r\n", "\n"), re.M | re.S)
    return match.group(1) if match else ""


def fixed_gates(repo: Path, record: Path) -> tuple[list[dict], list[str]]:
    """Each current gate with its fingerprint and the commit and UTC day its current rule took effect.
    Returns (entries, warnings); raises HistoryError rather than guess."""
    repo = Path(repo).resolve()
    record = Path(record)
    record = (record if record.is_absolute() else repo / record).resolve()
    try:
        rel = record.relative_to(repo).as_posix()
    except ValueError as err:
        raise HistoryError(f"{record} is not inside {repo}") from err
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise HistoryError("shallow clone: the history is incomplete. Run `git fetch --depth=1000 origin <branch>` "
                           "(or `git fetch --unshallow`) and try again")
    if _git(repo, "status", "--porcelain", "--", rel).strip():
        raise HistoryError(f"{rel} has uncommitted changes (or is untracked): commit it first")
    versions = _versions(repo, rel)
    if not versions:
        raise HistoryError(f"{rel} was never committed")

    warnings: list[str] = []
    prev: dict[str, dict] = {}
    # id -> (gate as of the clock, commit, day, reason, fixed_from to verify or None)
    clocks: dict[str, tuple[str, str, str, dict | None]] = {}
    last: list[dict] | None = None  # the gates of the last version walked
    for sha, day, path in versions:
        short = sha[:7]
        try:
            text = _git(repo, "show", f"{sha}:{path}")
        except HistoryError as err:
            raise HistoryError(f"{short}: cannot read {path} at this commit, so its gates cannot be compared: "
                               f"{err}") from err
        try:
            gates = parse_gates(extract_block(text))
            problems = validate_gates(gates)
            if problems:
                raise RecordError("; ".join(problems))
        except RecordError as err:
            warnings.append(f"{short}: version skipped for the clocks: {err}")
            continue
        last = gates
        now: dict[str, dict] = {g["id"]: g for g in gates}
        new_clocks: dict[str, tuple[str, str, str, dict | None]] = {}
        for gate_id, gate in now.items():
            if gate_id not in prev:
                new_clocks[gate_id] = _added_clock(sha, day, gate)
            elif change_kind(prev[gate_id], gate) == "reset":
                new_clocks[gate_id] = (sha, day, f"reset in {short}", None)
            elif clocks[gate_id][2].startswith("reset"):
                new_clocks[gate_id] = clocks[gate_id]
            else:  # no reset since the gate was added: its latest fixed_from, if any, dates it
                new_clocks[gate_id] = _added_clock(*clocks[gate_id][:2], gate)
        prev, clocks = now, new_clocks

    try:
        text = record.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise HistoryError(f"{rel}: cannot read: {err}") from err
    current = parse_gates(extract_block(text))
    problems = validate_gates(current)
    if problems:
        raise HistoryError(f"{rel}: " + "; ".join(problems))
    if last != current:
        raise HistoryError(f"{rel}: the last version walked in the history does not hold the gates of the "
                           "committed file, so the clocks cannot be worked out")
    log = _change_log(text)
    entries: list[dict] = []
    for gate in current:
        sha, day, reason, ref = clocks[gate["id"]]
        if ref is not None:
            sha, day = _verify_fixed_from(repo, f"gate {gate['id']}", ref)
        elif "fixed_from" in gate:
            warnings.append(f"gate {gate['id']}: fixed_from is ignored: the gate was reset in {sha[:7]}, "
                            "which dates its current rule")
        if reason.startswith("reset") and not re.search(rf"(?<![a-z0-9-]){re.escape(gate['id'])}(?![a-z0-9-])", log):
            warnings.append(f"gate {gate['id']}: reset in {sha[:7]} has no entry naming it under `## Change log`")
        entry = {k: v for k, v in gate.items() if k != "fixed_from"}
        if "fixed_from" in gate:
            entry["fixed_from"] = {**gate["fixed_from"], "date": gate["fixed_from"]["date"].isoformat()}
        entry.update(fingerprint=fingerprint(gate), fixed_commit=sha, fixed_date=day, reason=reason)
        entries.append(entry)
    return entries, warnings


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.record)
    try:
        problems = check_text(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as err:
        print(f"FAIL {path}: cannot read: {err}")
        return 1
    if problems:
        print(f"FAIL {path}: {len(problems)} problem(s)")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print(f"PASS {path}")
    return 0


def cmd_fixed(args: argparse.Namespace) -> int:
    record = Path(args.record).resolve()
    repo = Path(args.repo).resolve() if args.repo else None
    try:
        if repo is None:
            folder = record.parent
            if not folder.is_dir():
                return _fail(f"{record}: folder not found")
            repo = Path(_git(folder, "rev-parse", "--show-toplevel").strip())
        entries, warnings = fixed_gates(repo, record)
    except (HistoryError, RecordError) as err:
        return _fail(str(err))
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(json.dumps(entries, indent=2))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="requirements.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="check a requirements record")
    c.add_argument("record")
    c.set_defaults(func=cmd_check)
    f = sub.add_parser("fixed", help="print each gate's fixed date from git history as JSON")
    f.add_argument("record")
    f.add_argument("--repo", help="the project's git repo (default: the one that holds the record)")
    f.set_defaults(func=cmd_fixed)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
