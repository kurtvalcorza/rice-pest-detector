"""Build and check `release.json`, the one record that says a model version is fit to ship.

Stdlib only, Python 3.12. Four subcommands:

    init   write a skeleton release.json from arguments (unknown facts stay null, so `check` fails on them)
    hash   fill SHA-256, format and size for weight files
    check  validate a release.json against the files under --root; exit 1 with every problem listed.
           `check --git` also recomputes each RG16 gate's fixed_commit and fixed_date from the git history of
           the repository holding --root and fails when they differ, or when the history cannot give them (a
           bad fixed_from, a version git cannot read); without git, on a shallow clone or with an uncommitted
           record it only warns. Without --git, git is never run
    plan   print and write the two-phase commands a person would run to publish to one registry. Runs nothing.

Fields (SPEC.md holds the full text; RG numbers match):

    RG1    schema_version          the integer 2 (1 is accepted at review with a warning that it has no requirements
                                   link; publish requires 2)
    RG2    model                   id, version: non-empty strings
    RG3    code_commit             40 hex characters
    RG4    dataset                 content_sha256 (64 hex, dataset-card DC1); card: optional path whose text holds the hash
    RG4.1  dataset.terms_checked   true once the card's DC2 terms were read and allow the registry; needed when public
    RG5    weights                 path (relative), sha256 (64 hex), format, bytes; one safetensors or onnx file at least
    RG6    export_parity           reference, max_abs_diff <= tolerance; or not_applicable (refused if any exported weight ships).
                                   runtime, precision (fp32, fp16, bf16, int8), device and weights_sha256: each warned
                                   when missing, failed when malformed; weights_sha256 must be one of the RG5
                                   weights' sha256 (parity run on a file that ships); when an exported weight (onnx or
                                   other) ships, it must be an exported weight's sha256, not a checkpoint's
    RG7    calibration             temperature > 0, 0 <= threshold <= 1, checkpoint_sha256; or (detectors) method
                                   "platt", a > 0, b, threshold, checkpoint_sha256; or not_applicable. Warns when
                                   checkpoint_sha256 is none of the shipped weights' sha256. Optional evidence,
                                   warned when missing, failed when malformed or contradictory: calibration_data
                                   (content_sha256, split, never a test split), matching (detectors: iou_threshold,
                                   rule), error_before and error_after (metric, value, interval, units, optional
                                   split never a test split; warned when after >= before, a value is outside its
                                   interval, the units differ, a split is missing, the two splits differ or a
                                   split is the calibration split), reliability_diagram (a file under the root),
                                   threshold_basis (criterion, split, never a test split). A split names a test
                                   split when any of its words starts with "test" (testset, test1, testing).
                                   stale (optional list of scope, value, date, by, reason): warns once per
                                   entry, fails when malformed
    RG8    evidence_pass           path, commit (7-40 hex), date (YYYY-MM-DD)
    RG9    verifier_pass           path, commit, date
    RG10   model_card              path
    RG11   licence                 non-empty string
    RG12   registry                target (null, kaggle, hf, github, drive), handle, revision, url
    RG12.1 registry.public         true or false, required at publish
    RG13   approval                approved_by, date; required at publish
    RG14   quality_floor           optional, noted when missing: metric, minimum, value (finite), split, look;
                                   fails when malformed or value < minimum. split must name a test split (the
                                   floor is read on the locked test set): warned when it does not. look, the
                                   test-look ledger entry of the read: warned when missing, failed when not a
                                   positive integer
    RG15   signature               optional, warned when missing (an unsigned release): bundle (a local file under
                                   the root, not a URL, not a weight, the model card or the record, holding a JSON
                                   object with a mediaType key), tool (name and version), identity, and optional
                                   identity_provider (a URL); fails when malformed. check does not verify the
                                   signature; the publish plan's verify step does
    RG16   requirements            path (the project's requirements record, a local file) and gates, a snapshot of the
                                   record's `toml gates` block as `requirements.py fixed` printed it (each gate's own
                                   fields plus fingerprint, fixed_commit, fixed_date, reason). Warned when missing at
                                   review, failed at publish. The path follows the local path rules, except
                                   that a file not found under the root only warns (the live record is not compared).
                                   Fails when a fingerprint does not match its gate's
                                   fields, a gate is malformed, or the live record loosened a gate (or changed what it
                                   measures) after the snapshot; warns when the live record tightened, added or removed
                                   a gate
    RG17   gate_results            one result per gate of the RG16 snapshot (needs RG16), by `gate` id. Metric gate:
                                   value, split (the gate's), read_on (YYYY-MM-DD), look (a positive integer, needed
                                   on a test split) and interval [low, high] (needed for a ci_lower or ci_upper
                                   gate). Manual gate: met, by, date. Fails when a blocking gate has no result or
                                   misses (the figure its basis names, in its direction), an id is unknown, a split
                                   differs, value lies outside interval, or read_on is before the gate's fixed_date
                                   (equal warns); a non-blocking gate that misses or has no
                                   result warns, and so does an interval with no width on a ci_ gate. Optional source on either result: a
                                   file under the root (relative, no ..), on a metric result optionally #/json/pointer
                                   to a number equal to value; fails when malformed, missing or unequal, or when a
                                   manual result has a pointer; never warned when absent. With RG16, RG14's floor
                                   must match a snapshot gate (op >=, metric, split, threshold = minimum)
    RG18   valid_for               warned when missing at review, failed at publish: tested_on, not_tested and
                                   ends_when, each a list of non-empty strings; only not_tested may be empty; and
                                   field_trial, the result on independent data: path, commit and date like RG8, or
                                   none with the reason there is none (always warned, and
                                   not_tested must then name what that leaves untested). The path may not be the
                                   record, the requirements record, the dataset card, the
                                   model card, the reliability diagram, the signature bundle
                                   or a shipped weight. field_trial missing: warned at
                                   review, failed at publish. Fails when malformed. check does not judge what the
                                   entries say

Local paths are relative to --root (default: the folder holding release.json). Each must name a file, not a
directory, and stay under the root once resolved; "../x" and every absolute path fail, so the release can move.
A file:// URL is absolute, so it fails too. Any other URL is not checked and is reported as such.

`check` prints warnings as "warning: ..." lines; a warning never changes the exit code.

Exit codes: 0 ok; 1 the record fails, or a file cannot be read or written; 2 bad arguments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shlex
import subprocess
import sys
import tomllib
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 2
ACCEPTED_SCHEMA = (1, 2)
TARGETS = ("kaggle", "hf", "github", "drive")
STAGES = ("review", "publish")
SAFE_FORMATS = ("safetensors", "onnx")
# RG6: formats a model is trained and saved in. A shipped weight of any other format (onnx, or `other`
# such as .tflite) is an export, and the parity must be run on one of those.
CHECKPOINT_FORMATS = ("safetensors", "pickle")
FORMAT_BY_SUFFIX = {
    ".safetensors": "safetensors",
    ".onnx": "onnx",
    ".pt": "pickle",
    ".pth": "pickle",
    ".pkl": "pickle",
    ".pickle": "pickle",
    ".bin": "pickle",
    ".ckpt": "pickle",
}
TOP_LEVEL = (
    "schema_version", "model", "code_commit", "dataset", "weights", "export_parity", "calibration",
    "evidence_pass", "verifier_pass", "model_card", "licence", "registry", "approval", "quality_floor",
    "signature", "requirements", "gate_results", "valid_for",
)
KEYS = {
    "model": {"id", "version"},
    "dataset": {"content_sha256", "card", "terms_checked"},
    "weights": {"path", "sha256", "format", "bytes"},
    "export_parity": {"reference", "max_abs_diff", "tolerance", "runtime", "precision", "device", "weights_sha256"},
    "calibration": {"temperature", "method", "a", "b", "threshold", "checkpoint_sha256", "calibration_data",
                    "matching", "error_before", "error_after", "reliability_diagram", "threshold_basis", "stale"},
    "evidence_pass": {"path", "commit", "date"},
    "verifier_pass": {"path", "commit", "date"},
    "registry": {"target", "handle", "public", "revision", "url"},
    "approval": {"approved_by", "date"},
    "quality_floor": {"metric", "minimum", "value", "split", "look"},
    "signature": {"bundle", "tool", "identity", "identity_provider"},
    "requirements": {"path", "gates"},
    "valid_for": {"tested_on", "not_tested", "ends_when", "field_trial"},
    "valid_for.field_trial": {"path", "commit", "date"},
    # RG17: a metric gate's result and a manual gate's result take different keys.
    "gate_results_metric": {"gate", "value", "split", "read_on", "look", "interval", "source"},
    "gate_results_manual": {"gate", "met", "by", "date", "source"},
}
# RG16: the keys `requirements.py fixed` adds to each gate it prints; the rest of an entry is the gate itself.
SNAPSHOT_ONLY = ("fingerprint", "fixed_commit", "fixed_date", "reason")
# RG15: the signing tool's README (github.com/sigstore/model-transparency), read 2026-12-19.
SIGNING_README = "https://github.com/sigstore/model-transparency#model-signing-cli"
# The CLI version the plan's sign and verify lines are written for. At tag v1.1.1 the verify option is spelled
# --identity_provider (src/model_signing/_cli.py and the README); the hyphenated form is unreleased.
SIGNING_CLI_VERSION = "1.1.1"
# RG6: what the parity was run on. Each is optional (warned when missing) and failed when malformed.
PARITY_CONTEXT = ("runtime", "precision", "device", "weights_sha256")
PRECISIONS = ("fp32", "fp16", "bf16", "int8")
# RG7: the classifier form has no `method`; the detector form names one. Keys of one form beside the other fail.
CALIBRATION_METHODS = ("platt",)
CLASSIFIER_ONLY = {"temperature"}
PLATT_ONLY = {"method", "a", "b"}
# RG7 evidence: optional in both fitted forms (warned when missing); `matching` belongs to the detector form only.
EVIDENCE = ("calibration_data", "error_before", "error_after", "reliability_diagram", "threshold_basis")
DETECTOR_EVIDENCE = ("matching",)
EVIDENCE_KEYS = {
    "calibration_data": {"content_sha256", "split"},
    "matching": {"iou_threshold", "rule"},
    "error_before": {"metric", "value", "interval", "units", "split"},
    "error_after": {"metric", "value", "interval", "units", "split"},
    "threshold_basis": {"criterion", "split"},
}
# RG7 stale: a person marks the fitted calibration as not holding for a phone, site or season seen in the field.
STALE_SCOPES = ("phone", "site", "season")
STALE_KEYS = {"scope", "value", "date", "by", "reason"}
# A split names the test data when any of its words starts with this ("test_set", "testset", "test1", "testing").
TEST_PREFIX = "test"
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
SHORT_COMMIT = re.compile(r"[0-9a-f]{7,40}")
URL = re.compile(r"[a-z][a-z0-9+.-]*://", re.I)
FILE_URL = re.compile(r"file://", re.I)
_CHUNK = 1 << 20

# Which release.json field holds what the registry returns, per target.
RECORDS = {
    "kaggle": ("registry.revision", "the Kaggle model instance version number the phase 1 upload made"),
    "hf": ("registry.revision", "the 40-character commit SHA that the phase 1 `hf upload` reports"),
    "github": ("registry.url", "the release page URL that `gh release create` prints"),
    "drive": ("registry.url", "the destination folder path, after its hashes match"),
}


# ---------------------------------------------------------------------------------------------- helpers
def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def format_of(path: str) -> str:
    return FORMAT_BY_SUFFIX.get(Path(path).suffix.lower(), "other")


def _text(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _date(value: object) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _match(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _absolute(value: str) -> bool:
    return Path(value).is_absolute() or PurePosixPath(value).is_absolute() or re.match(r"[A-Za-z]:", value) is not None


def _names_test(value: str) -> bool:
    """True when any word of a split name starts with "test" ("test_set", "testset", "test1", "lockedTestSet").

    Words are split on anything that is not a letter or digit and at a lower-to-upper case change, so "contest"
    and "latest" do not count."""
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return any(word.startswith(TEST_PREFIX) for word in re.split(r"[^0-9a-z]+", words.lower()))


def _resolve_pointer(document: object, pointer: str) -> tuple[bool, object]:
    """Resolve a JSON Pointer (RFC 6901) by hand: (True, the value) or (False, None). "" is the whole document."""
    if pointer == "":
        return True, document
    if not pointer.startswith("/"):
        return False, None
    current = document
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                return False, None
            current = current[token]
        elif isinstance(current, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", token) or int(token) >= len(current):
                return False, None
            current = current[int(token)]
        else:
            return False, None
    return True, current


def load(path: Path) -> dict:
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("release.json must hold a JSON object")
    return record


def dump(record: dict, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------- RG16 gates (copy of requirements.py)
# The functions below are copies of the ones in skills/requirements-record/scripts/requirements.py, kept here
# because skills are copied into other repos on their own and must not import each other. A parity test
# (tests/test_requirements_gates.py) runs both copies on the same fixtures and fails when they differ.
GATE_INFO = "toml gates"
GATE_OPS = (">=", "<=")
GATE_BASES = ("point", "ci_lower", "ci_upper")
METRIC_GATE_KEYS = {"id", "metric", "op", "threshold", "split", "unit", "basis", "blocking", "fixed_from"}
MANUAL_GATE_KEYS = {"id", "kind", "description", "blocking", "fixed_from"}
FIXED_FROM_KEYS = {"file", "commit", "date"}
RESET_FIELDS = ("op", "metric", "split", "unit", "basis", "kind")


class _GatesError(Exception):
    """The record cannot be read as a requirements record (no or several gates blocks, bad TOML)."""


class _GitError(Exception):
    """`check --git` cannot compute the gate clocks (no git, not a repository, shallow clone, record not committed)."""


class _GitContentError(_GitError):
    """The history itself stops the clocks being worked out: a version git cannot read, a bad fixed_from, or a last
    version that does not hold the committed gates. `check --git` fails on it rather than warn."""


def _gate_number(value: object) -> bool:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))  # an int too big for a float overflows: not a finite number
    except OverflowError:
        return False


def _gates_block(text: str) -> str:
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
        raise _GatesError(f"gates: found {len(blocks)} fenced blocks with the info string `{GATE_INFO}`, need exactly 1"
                          if blocks else f"gates: no fenced block with the info string `{GATE_INFO}`")
    return blocks[0]


def _parse_gates(block: str) -> list[dict]:
    try:
        data = tomllib.loads(block)
    except tomllib.TOMLDecodeError as err:
        raise _GatesError(f"gates: not valid TOML: {err}") from err
    gates = data.get("gate")
    if not isinstance(gates, list) or not all(isinstance(g, dict) for g in gates):
        raise _GatesError("gates: need at least one [[gate]] table")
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


def _validate_gates(gates: list[dict]) -> list[str]:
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
        allowed = MANUAL_GATE_KEYS if manual else METRIC_GATE_KEYS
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
            if gate.get("op") not in GATE_OPS:
                problems.append(f"{label}.op: must be \">=\" or \"<=\"")
            if not _gate_number(gate.get("threshold")):
                problems.append(f"{label}.threshold: must be a finite number")
            if gate.get("basis") not in GATE_BASES:
                problems.append(f"{label}.basis: must be one of {', '.join(GATE_BASES)}")
        if not isinstance(gate.get("blocking"), bool):
            problems.append(f"{label}.blocking: must be true or false")
        if "fixed_from" in gate:
            problems += _validate_fixed_from(label, gate["fixed_from"])
    return problems


def _gate_canonical(gate: dict) -> dict:
    """The gate without fixed_from and with threshold as a float (-0.0 as 0.0), the form that is fingerprinted.
    Call it on validated gates only: a threshold too big for a float raises OverflowError."""
    out = {k: v for k, v in gate.items() if k != "fixed_from"}
    if "threshold" in out:
        out["threshold"] = float(out["threshold"]) + 0.0  # + 0.0 turns -0.0 into 0.0
    return out


def _gate_fingerprint(gate: dict) -> str:
    text = json.dumps(_gate_canonical(gate), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _gate_change(old: dict, new: dict) -> str:
    """How an edit treats a gate's clock: "same", "tighter" (keeps it) or "reset" (results must be re-read)."""
    if _gate_fingerprint(old) == _gate_fingerprint(new):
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


# ------------------------------------------------------------------------------------------ git clocks
# A minimal copy of the history walk in requirements.py (`fixed_gates`), kept here so the skills stay independent;
# a parity test pins the two together.
def _git(repo: Path, *args: str) -> str:
    """Run git with paths shown as they are (core.quotePath=false); its output must be UTF-8."""
    try:
        done = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=repo, capture_output=True,
                              check=False)
    except OSError as err:
        raise _GitError(f"cannot run git ({err})") from err
    if done.returncode != 0:
        raise _GitError(f"git {' '.join(args)}: {done.stderr.decode('utf-8', 'replace').strip()}")
    try:
        return done.stdout.decode("utf-8")
    except UnicodeDecodeError as err:
        raise _GitContentError(f"git {' '.join(args)}: the output is not UTF-8 text ({err.reason} at byte "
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


def _record_versions(repo: Path, rel: str) -> list[tuple[str, str, str]]:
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
            raise _GitContentError(f"git log: no path of {rel} listed for commit {sha[:7]}")
    return found[::-1]


def _verify_fixed_from(repo: Path, label: str, ref: dict) -> tuple[str, str]:
    """The full sha and UTC day of a fixed_from commit, after checking it exists, touched the file and was
    committed on the stated day."""
    try:
        commit = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref['commit']}^{{commit}}").strip()
    except _GitError as err:
        raise _GitContentError(f"{label}.fixed_from: commit {ref['commit']} does not exist in this history") from err
    touched = _git(repo, "show", "--diff-merges=first-parent", "--name-only", "--format=", commit).split("\n")
    if ref["file"] not in (_unquote(name) for name in touched):
        raise _GitContentError(f"{label}.fixed_from: commit {ref['commit']} did not touch {ref['file']}")
    day = _utc_day(_git(repo, "show", "-s", "--format=%cI", commit))
    if day != ref["date"].isoformat():
        raise _GitContentError(f"{label}.fixed_from: commit {ref['commit']} was committed on {day} (UTC), "
                               f"not {ref['date'].isoformat()}")
    return commit, day


def _gate_clocks(repo: Path, record: Path) -> dict[str, tuple[str, str]]:
    """Each current gate's (commit, UTC day) its current rule took effect, from git history; the same answer as
    `requirements.py fixed`. Raises _GitError rather than guess (no git, shallow clone, record not committed)."""
    repo = Path(repo).resolve()
    record = Path(record)
    record = (record if record.is_absolute() else repo / record).resolve()
    try:
        rel = record.relative_to(repo).as_posix()
    except ValueError as err:
        raise _GitError(f"{record} is not inside {repo}") from err
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise _GitError("shallow clone: the history is incomplete (git fetch --depth=1000 origin <branch>, or a "
                        "full clone, gives the full history)")
    if _git(repo, "status", "--porcelain", "--", rel).strip():
        raise _GitError(f"{rel} has uncommitted changes (or is untracked)")
    versions = _record_versions(repo, rel)
    if not versions:
        raise _GitError(f"{rel} was never committed")

    prev: dict[str, dict] = {}
    # id -> (commit, day, fixed_from to verify or None, whether the clock was set by a reset)
    clocks: dict[str, tuple[str, str, dict | None, bool]] = {}
    last: list[dict] | None = None  # the gates of the last version walked
    for sha, day, path in versions:
        try:
            text = _git(repo, "show", f"{sha}:{path}")
        except _GitError as err:
            raise _GitContentError(f"{sha[:7]}: cannot read {path} at this commit, so its gates cannot be "
                                   f"compared: {err}") from err
        try:
            gates = _parse_gates(_gates_block(text))
        except _GatesError:
            continue  # a version that is not a valid record is skipped for the clocks, as `fixed` does
        if _validate_gates(gates):
            continue
        last = gates
        now = {g["id"]: g for g in gates}
        new_clocks: dict[str, tuple[str, str, dict | None, bool]] = {}
        for gate_id, gate in now.items():
            if gate_id not in prev:
                new_clocks[gate_id] = (sha, day, gate.get("fixed_from"), False)
            elif _gate_change(prev[gate_id], gate) == "reset":
                new_clocks[gate_id] = (sha, day, None, True)
            elif clocks[gate_id][3]:
                new_clocks[gate_id] = clocks[gate_id]
            else:  # no reset since the gate was added: its latest fixed_from, if any, dates it
                added_sha, added_day = clocks[gate_id][:2]
                new_clocks[gate_id] = (added_sha, added_day, gate.get("fixed_from"), False)
        prev, clocks = now, new_clocks

    try:
        current = _parse_gates(_gates_block(record.read_text(encoding="utf-8")))
    except (_GatesError, OSError, UnicodeDecodeError) as err:
        raise _GitError(f"{rel}: {err}") from err
    problems = _validate_gates(current)
    if problems:
        raise _GitError(f"{rel}: " + "; ".join(problems))
    if last != current:
        raise _GitContentError(f"{rel}: the last version walked in the history does not hold the gates of the "
                               "committed file, so the clocks cannot be worked out")
    result: dict[str, tuple[str, str]] = {}
    for gate in current:
        sha, day, ref, _ = clocks[gate["id"]]
        if ref is not None:
            sha, day = _verify_fixed_from(repo, f"gate {gate['id']}", ref)
        result[gate["id"]] = (sha, day)
    return result


# ---------------------------------------------------------------------------------------------- check
class _Checker:
    def __init__(self, record: dict, root: Path, stage: str, record_path: Path | None = None,
                 git: bool = False) -> None:
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}")
        self.record, self.root, self.stage, self.git = record, root, stage, git
        self.live_file: Path | None = None  # the live requirements record, once it has been read and is valid
        self.record_path = record_path if record_path is not None else root / "release.json"
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.warnings: list[str] = []

    def fail(self, message: str) -> None:
        self.problems.append(message)

    def keys(self, where: str, value: dict, allowed: set[str], optional: bool = False) -> None:
        """Unknown fields fail. Only an `optional` item (RG6, RG7) takes not_applicable, which then stands alone."""
        if optional and "not_applicable" in value:
            extra = set(value) - {"not_applicable"}
            if extra:
                self.fail(f"{where}: unknown field(s) beside not_applicable: {', '.join(sorted(extra))}")
            return
        for key in sorted(set(value) - allowed):
            self.fail(f"{where}.{key}: unknown field (a typo hides a required one)")

    def local(self, field: str, value: object, missing_ok: bool = False) -> Path | None:
        """The file `value` names under the root, or None (missing, URL, refused or absent; problems noted).

        Every local path must be relative, stay under the root once resolved and name a file, so the file travels
        with the release. A file:// URL fails, since it is absolute; any other URL is noted as not checked."""
        if not _text(value):
            return None
        assert isinstance(value, str)
        if FILE_URL.match(value):
            self.fail(f"{field}: {value} is a file:// URL, which is absolute; write a path relative to the root")
            return None
        if URL.match(value):
            self.notes.append(f"{field}: {value} is a URL, not checked")
            return None
        if _absolute(value):
            self.fail(f"{field}: absolute path {value!r} refused; paths are relative to the root")
            return None
        full = self.root / value
        try:
            inside = full.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            inside = False
        if not inside:
            self.fail(f"{field}: {value} resolves outside the root {self.root}; a pointed-to file must travel "
                      "with the release")
            return None
        if not full.exists():
            if missing_ok:
                self.warnings.append(f"{field}: {value} not found under the root; the live record was not compared")
            else:
                self.fail(f"{field}: {value} does not exist under {self.root}")
            return None
        if not full.is_file():
            self.fail(f"{field}: {value} is not a file")
            return None
        return full

    def calibration(self, calibration: dict, weights: object) -> None:
        """RG7 without not_applicable: the classifier (temperature) form or the detector (method platt) form."""
        if "method" in calibration:
            method = calibration.get("method")
            if method not in CALIBRATION_METHODS:
                self.fail(f"calibration.method: {method!r} is not a known method (known: "
                          f"{', '.join(CALIBRATION_METHODS)}); a classifier writes temperature and no method")
            for key in sorted(CLASSIFIER_ONLY & set(calibration)):
                self.fail(f"calibration.{key}: belongs to the classifier form and cannot stand beside method")
            a, b = calibration.get("a"), calibration.get("b")
            if not _number(a) or a <= 0:
                self.fail("calibration.a: missing or not a finite number > 0 (a Platt fit must be monotone)")
            if not _number(b):
                self.fail("calibration.b: missing or not a finite number")
        else:
            for key in sorted((PLATT_ONLY - {"method"}) & set(calibration)):
                self.fail(f"calibration.{key}: belongs to the Platt form, which needs method \"platt\"; "
                          "a classifier writes temperature only")
            for key in sorted(set(DETECTOR_EVIDENCE) & set(calibration)):
                self.fail(f"calibration.{key}: belongs to the detector form, which needs method \"platt\"; "
                          "a classifier has no detections to match")
            temp = calibration.get("temperature")
            if not _number(temp) or temp <= 0:
                self.fail("calibration.temperature: missing or not a finite number > 0")
        thr = calibration.get("threshold")
        if not _number(thr) or not 0 <= thr <= 1:
            self.fail("calibration.threshold: missing or not between 0 and 1")
        self.calibration_evidence(calibration, detector="method" in calibration)
        self.calibration_stale(calibration.get("stale"), present="stale" in calibration)
        digest = calibration.get("checkpoint_sha256")
        if not _match(SHA256, digest):
            self.fail("calibration.checkpoint_sha256: missing or not 64 lowercase hex characters")
            return
        shipped = {w.get("sha256") for w in weights if isinstance(w, dict)} if isinstance(weights, list) else set()
        if digest not in shipped:
            self.warnings.append(
                f"calibration.checkpoint_sha256: {digest} is none of the shipped weights' sha256; the calibration "
                "was fitted on a file that does not ship, so it may not hold for the shipped weights (a person decides)"
            )

    def calibration_evidence(self, calibration: dict, *, detector: bool) -> None:
        """RG7 evidence fields: each is optional and warned when missing; a present one must be well formed."""
        wanted = EVIDENCE + (DETECTOR_EVIDENCE if detector else ())
        missing = [key for key in wanted if key not in calibration]
        if missing:
            self.warnings.append(
                f"calibration: no {', '.join(missing)}; nothing records what data the fit used or that it helped "
                "(a person decides)"
            )
        for key in [k for k in wanted if k in calibration and k in EVIDENCE_KEYS]:
            value = calibration[key]
            if not isinstance(value, dict):
                self.fail(f"calibration.{key}: must be an object with {', '.join(sorted(EVIDENCE_KEYS[key]))}")
                continue
            for extra in sorted(set(value) - EVIDENCE_KEYS[key]):
                self.fail(f"calibration.{key}.{extra}: unknown field (a typo hides a required one)")

        data = calibration.get("calibration_data")
        if isinstance(data, dict):
            if not _match(SHA256, data.get("content_sha256")):
                self.fail("calibration.calibration_data.content_sha256: missing or not 64 lowercase hex characters")
            self.split("calibration.calibration_data.split", data.get("split"),
                       "a calibration fitted on the test split is a look at the test data")

        matching = calibration.get("matching") if detector else None
        if isinstance(matching, dict):
            iou = matching.get("iou_threshold")
            if not _number(iou) or not 0 < iou <= 1:
                self.fail("calibration.matching.iou_threshold: missing or not a finite number above 0, at most 1")
            if not _text(matching.get("rule")):
                self.fail("calibration.matching.rule: missing (how detections were matched to labels)")

        metrics = {}
        for key in ("error_before", "error_after"):
            error = calibration.get(key)
            if not isinstance(error, dict):
                continue
            where = f"calibration.{key}"
            if not _text(error.get("metric")):
                self.fail(f"{where}.metric: missing (e.g. ece-debiased, d-ece@0.48 at threshold 0.48)")
            else:
                metrics[key] = error["metric"].strip().lower()
            if not _number(error.get("value")):
                self.fail(f"{where}.value: missing or not a finite number")
            interval = error.get("interval")
            if (not isinstance(interval, list) or len(interval) != 2 or not all(_number(v) for v in interval)
                    or interval[0] > interval[1]):
                self.fail(f"{where}.interval: must be [lo, hi], two finite numbers with lo <= hi")
            units = error.get("units")
            if type(units) is not int or units < 1:
                self.fail(f"{where}.units: missing or not a whole number >= 1 (independent units resampled)")
            if "split" not in error:
                self.warnings.append(
                    f"{where}.split: missing; nothing records what data the error was measured on, so it may be "
                    "the fitting data (a person decides)")
            else:
                self.split(f"{where}.split", error.get("split"),
                           "an error measured on the test split is a look at the test data")
                fit_split = data.get("split") if isinstance(data, dict) else None
                if (_text(error.get("split")) and _text(fit_split)
                        and error["split"].strip().lower() == fit_split.strip().lower()):
                    self.warnings.append(
                        f"{where}.split: {error['split'].strip()!r} is the split the calibration was fitted on; an "
                        "error measured on the fitting data is optimistic (a person decides)")
            value = error.get("value")
            if (_number(value) and isinstance(interval, list) and len(interval) == 2
                    and all(_number(v) for v in interval) and interval[0] <= interval[1]
                    and not interval[0] <= value <= interval[1]):
                self.warnings.append(f"{where}.value: {value} lies outside its own interval {interval} "
                                     "(a person decides)")
        if len(metrics) == 2 and metrics["error_before"] != metrics["error_after"]:
            self.fail(f"calibration.error_after.metric: {metrics['error_after']!r} differs from error_before's "
                      f"{metrics['error_before']!r}; before and after must use the same metric")
        before, after = calibration.get("error_before"), calibration.get("error_after")
        if isinstance(before, dict) and isinstance(after, dict):
            if _number(before.get("value")) and _number(after.get("value")) and after["value"] >= before["value"]:
                self.warnings.append(
                    f"calibration.error_after.value: {after['value']} is not below error_before's "
                    f"{before['value']}; the fit did not lower the error (a person decides)")
            sb, sa = before.get("split"), after.get("split")
            if _text(sb) and _text(sa) and sb.strip().lower() != sa.strip().lower():
                self.warnings.append(
                    f"calibration.error_after.split: {sa.strip()!r} differs from error_before's {sb.strip()!r}; "
                    "before and after should be measured on the same data (a person decides)")
            ub, ua = before.get("units"), after.get("units")
            if type(ub) is int and type(ua) is int and ub != ua:
                self.warnings.append(
                    f"calibration.error_after.units: {ua} differs from error_before's {ub}; before and after "
                    "should be measured on the same units (a person decides)")

        if "reliability_diagram" in calibration:
            if not _text(calibration.get("reliability_diagram")):
                self.fail("calibration.reliability_diagram: must be a path under the root")
            self.local("calibration.reliability_diagram", calibration.get("reliability_diagram"))

        basis = calibration.get("threshold_basis")
        if isinstance(basis, dict):
            if not _text(basis.get("criterion")):
                self.fail("calibration.threshold_basis.criterion: missing (how the threshold was chosen)")
            self.split("calibration.threshold_basis.split", basis.get("split"),
                       "a threshold chosen on the test split is selection on the reported data")

    def calibration_stale(self, stale: object, *, present: bool) -> None:
        """RG7 stale: optional; each well-formed entry warns (never fails), a malformed one fails."""
        if not present:
            return
        if not isinstance(stale, list):
            self.fail("calibration.stale: must be a list of {scope, value, date, by, reason}")
            return
        for i, entry in enumerate(stale):
            where = f"calibration.stale[{i}]"
            if not isinstance(entry, dict):
                self.fail(f"{where}: must be an object with scope, value, date and by")
                continue
            for extra in sorted(set(entry) - STALE_KEYS):
                self.fail(f"{where}.{extra}: unknown field (a typo hides a required one)")
            ok = not (set(entry) - STALE_KEYS)
            if entry.get("scope") not in STALE_SCOPES:
                self.fail(f"{where}.scope: must be one of {', '.join(STALE_SCOPES)}")
                ok = False
            for key, what in (("value", "which phone model, site or season"), ("by", "who decided")):
                if not _text(entry.get(key)):
                    self.fail(f"{where}.{key}: missing ({what})")
                    ok = False
            if not _date(entry.get("date")):
                self.fail(f"{where}.date: must be a real date as YYYY-MM-DD")
                ok = False
            if "reason" in entry and not _text(entry.get("reason")):
                self.fail(f"{where}.reason: empty; leave it out or say why")
                ok = False
            if ok:
                self.warnings.append(
                    f"calibration.stale: marked stale for {entry['scope']} {entry['value'].strip()} on {entry['date']} "
                    f"by {entry['by'].strip()}; results there should be shown as uncalibrated (a person decides)"
                )

    def parity_context(self, parity: dict, weights: object) -> None:
        """RG6 runtime, precision, device and weights_sha256: warned when missing, failed when malformed."""
        for key in PARITY_CONTEXT:
            if key not in parity:
                self.warnings.append(
                    f"export_parity.{key}: missing; nothing records what the parity was run on, so it may not hold "
                    "for the shipped runtime, precision, device or weights (a person decides)")
        for key in ("runtime", "device"):
            if key in parity and not _text(parity.get(key)):
                self.fail(f"export_parity.{key}: must be a non-empty string (e.g. onnxruntime 1.20 on cpu)")
        if "precision" in parity and parity.get("precision") not in PRECISIONS:
            self.fail(f"export_parity.precision: {parity.get('precision')!r} is not one of {', '.join(PRECISIONS)}")
        if "weights_sha256" in parity:
            digest = parity.get("weights_sha256")
            if not _match(SHA256, digest):
                self.fail("export_parity.weights_sha256: not 64 lowercase hex characters")
                return
            shipped = {w.get("sha256") for w in weights if isinstance(w, dict)} if isinstance(weights, list) else set()
            if digest not in shipped:
                self.fail(f"export_parity.weights_sha256: {digest} is none of the shipped weights' sha256; parity "
                          "must be run on a file that ships")
                return
            exported = {w.get("sha256") for w in weights
                        if isinstance(w, dict) and isinstance(w.get("path"), str)
                        and format_of(w["path"]) not in CHECKPOINT_FORMATS}
            if exported and digest not in exported:
                self.fail(f"export_parity.weights_sha256: {digest} is a checkpoint, not an exported weight; when an "
                          "exported file ships (onnx or other), parity must be run on the exported file")

    def quality_floor(self) -> None:
        """RG14: optional, noted when missing. When present, a well-formed floor whose value is at or above its
        minimum, read on a test split (warned otherwise) and entered in the test-look ledger (warned otherwise)."""
        if "quality_floor" not in self.record:
            self.notes.append("quality_floor: none recorded, so no minimum quality was checked")
            return
        floor = self.record.get("quality_floor")
        if not isinstance(floor, dict):
            self.fail("quality_floor: must be an object with metric, minimum, value and split")
            return
        for extra in sorted(set(floor) - KEYS["quality_floor"]):
            self.fail(f"quality_floor.{extra}: unknown field (a typo hides a required one)")
        for key in ("metric", "split"):
            if not _text(floor.get(key)):
                self.fail(f"quality_floor.{key}: missing or not a non-empty string")
        minimum, value = floor.get("minimum"), floor.get("value")
        for key, number in (("minimum", minimum), ("value", value)):
            if not _number(number):
                self.fail(f"quality_floor.{key}: missing or not a finite number")
        if _number(minimum) and _number(value) and value < minimum:
            self.fail(f"quality_floor.value: {value} is below the minimum {minimum}")
        split = floor.get("split")
        if _text(split) and not _names_test(split):  # type: ignore[arg-type]
            self.warnings.append(f"quality_floor.split: {split.strip()!r} does not name a test split (no word in "  # type: ignore[union-attr]
                                 "it starts with \"test\"); the floor is read on the locked test set")
        if "look" not in floor:
            self.warnings.append("quality_floor.look: missing; reading the floor is a test look, so give its "
                                 "entry number in the project's test-look ledger")
        else:
            look = floor.get("look")
            if isinstance(look, bool) or not isinstance(look, int) or look < 1:
                self.fail(f"quality_floor.look: {look!r} is not a positive integer (the test-look ledger entry)")

    def valid_for(self) -> None:
        """RG18: warned when missing at review, failed at publish. The conditions the results were measured under, the
        intended ones nothing measured, what makes the results stop applying, and the test on independent data."""
        if "valid_for" not in self.record:
            self.missing("valid_for: missing, so the release does not say where its results hold or what was not tested")
            return
        scope = self.record.get("valid_for")
        if not isinstance(scope, dict):
            self.fail("valid_for: must be an object with tested_on, not_tested, ends_when and field_trial")
            return
        self.keys("valid_for", scope, KEYS["valid_for"])
        for key in ("tested_on", "not_tested", "ends_when"):
            entries = scope.get(key)
            if not isinstance(entries, list) or not all(_text(entry) for entry in entries):
                self.fail(f"valid_for.{key}: missing or not a list of non-empty strings")
            elif not entries and key != "not_tested":
                self.fail(f"valid_for.{key}: is empty")
        self.field_trial(scope)

    def field_trial(self, scope: dict) -> None:
        """RG18 field_trial: a pointer to the result on independent data, or the reason there is none."""
        where = "valid_for.field_trial"
        if "field_trial" not in scope:
            self.missing(f"{where}: missing; point to the field-trial record, or write none with the reason")
            return
        trial = scope["field_trial"]
        if isinstance(trial, dict) and "none" in trial:
            if set(trial) != {"none"}:
                self.fail(f"{where}: none stands alone, with no other field beside it")
            elif not _text(trial["none"]):
                self.fail(f"{where}.none: missing the reason")
            else:
                if scope.get("not_tested") == []:
                    self.fail("valid_for.not_tested: is empty, but field_trial says there is no result on independent data")
                self.warnings.append(f"{where}: no result on independent data ({trial['none'].strip()})")
            return
        if not isinstance(trial, dict):
            self.fail(f"{where}: must be an object with path, commit and date, or none with the reason")
            return
        self.pointer_value(where, trial)
        self.trial_is_its_own_file(f"{where}.path", trial.get("path"))

    def trial_is_its_own_file(self, field: str, value: object) -> None:
        """The pointer must name a trial record, not a file the release already holds for another purpose."""
        full = self._local_file(value)
        if full is None:
            return
        weights, dataset = self.record.get("weights"), self.record.get("dataset")
        signature, requirements = self.record.get("signature"), self.record.get("requirements")
        calibration = self.record.get("calibration")
        others = [("the model card", self.record.get("model_card")),
                  ("the signature bundle", signature.get("bundle") if isinstance(signature, dict) else None),
                  ("the requirements record", requirements.get("path") if isinstance(requirements, dict) else None),
                  ("the reliability diagram", calibration.get("reliability_diagram")
                   if isinstance(calibration, dict) else None),
                  ("the dataset card", dataset.get("card") if isinstance(dataset, dict) else None)]
        others += [("a shipped weight", w.get("path")) for w in (weights if isinstance(weights, list) else [])
                   if isinstance(w, dict)]
        taken = {self._local_file(path): name for name, path in others}
        taken[self.record_path.resolve()] = "the release record"
        if full in taken:
            self.fail(f"{field}: {value} is {taken[full]}, not a field-trial record")

    def _local_file(self, value: object) -> Path | None:
        """Where a local path points, for comparing two of them; None for anything else. Reports nothing: `local`
        already reports a bad path."""
        if not _text(value) or URL.match(str(value)):
            return None
        try:
            return (self.root / str(value)).resolve()
        except (OSError, RuntimeError, ValueError):
            return None

    def missing(self, message: str) -> None:
        """An item a release may lack while under review, but not when published."""
        if self.stage == "publish":
            self.fail(message)
        else:
            self.warnings.append(message)

    def requirements(self) -> dict[str, dict]:
        """RG16: a snapshot of the requirements record's gates, warned when missing at review and failed at publish.

        Returns the snapshot's well-formed gates by id (for the per-gate results), empty when absent or malformed."""
        if "requirements" not in self.record:
            message = ("requirements: missing; link the project's requirements record and paste the gates "
                       "`requirements.py fixed` prints, so each gate's fixed date travels with the release")
            self.missing(message)
            return {}
        req = self.record.get("requirements")
        if not isinstance(req, dict):
            self.fail("requirements: must be an object with path and gates")
            return {}
        for extra in sorted(set(req) - KEYS["requirements"]):
            self.fail(f"requirements.{extra}: unknown field (a typo hides a required one)")
        if not _text(req.get("path")):
            self.fail("requirements.path: missing or not a non-empty string")
            full = None
        else:
            full = self.local("requirements.path", req.get("path"), missing_ok=True)
        entries = req.get("gates")
        if not isinstance(entries, list) or not entries or not all(isinstance(e, dict) for e in entries):
            self.fail("requirements.gates: must be a non-empty list of gates (the `requirements.py fixed` output)")
            return {}

        snapshot: dict[str, dict] = {}
        for index, entry in enumerate(entries, start=1):
            label = f"requirements.gates[{entry['id']}]" if _text(entry.get("id")) else f"requirements.gates[#{index}]"
            gate = {k: v for k, v in entry.items() if k not in SNAPSHOT_ONLY}
            problems = []
            origin = gate.get("fixed_from")
            if isinstance(origin, dict) and isinstance(origin.get("date"), str):
                # `fixed` prints fixed_from.date as an ISO string (JSON has no date type); the record holds a TOML date.
                if _date(origin["date"]):
                    gate["fixed_from"] = {**origin, "date": date.fromisoformat(origin["date"])}
                else:
                    gate["fixed_from"] = {**origin, "date": date.min}  # placeholder; reported just below
                    problems.append(f"gate {gate.get('id')}.fixed_from.date: must be a real date as YYYY-MM-DD")
            problems += _validate_gates([gate])  # one gate at a time; a repeated id is caught below
            for problem in problems:
                self.fail(f"{label}: {problem}")
            if problems:
                continue
            if _gate_fingerprint(gate) != entry.get("fingerprint"):
                self.fail(f"{label}.fingerprint: does not match its fields (edited by hand?)")
            commit = entry.get("fixed_commit")
            if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
                self.fail(f"{label}.fixed_commit: must be 40 lowercase hex characters")
            if not _date(entry.get("fixed_date")):
                self.fail(f"{label}.fixed_date: must be a real date as YYYY-MM-DD")
            if not _text(entry.get("reason")):
                self.fail(f"{label}.reason: missing or not a non-empty string")
            if gate["id"] in snapshot:
                self.fail(f"{label}.id: duplicate id")
            else:
                snapshot[gate["id"]] = entry
        if full is None:
            return snapshot

        try:
            live_gates = _parse_gates(_gates_block(full.read_text(encoding="utf-8")))
        except (_GatesError, OSError, UnicodeDecodeError) as err:
            self.fail(f"requirements.path: {req['path']}: {err}")
            return snapshot
        live_problems = _validate_gates(live_gates)
        if live_problems:
            self.fail(f"requirements.path: {req['path']} holds invalid gates: " + "; ".join(live_problems))
            return snapshot
        self.live_file = full
        live = {g["id"]: g for g in live_gates}
        for gate_id, entry in snapshot.items():
            if gate_id not in live:
                self.warnings.append(f"requirements: gate {gate_id} is in the snapshot but no longer in "
                                     f"{req['path']}")
                continue
            old = {k: v for k, v in entry.items() if k not in SNAPSHOT_ONLY}
            kind = _gate_change(old, live[gate_id])
            if kind == "reset":
                self.fail(f"requirements: gate {gate_id} was loosened or changed in {req['path']} after this "
                          "release was assembled; re-run requirements.py fixed")
            elif kind == "tighter":
                self.warnings.append(f"requirements: gate {gate_id} is tighter in {req['path']} than in the "
                                     "snapshot; re-run requirements.py fixed to record it")
        for gate_id in live:
            if gate_id not in snapshot:
                self.warnings.append(f"requirements: gate {gate_id} is in {req['path']} but not in the snapshot")
        return snapshot

    def git_clocks(self, snapshot: dict[str, dict]) -> None:
        """`check --git`: recompute each snapshot gate's clock from history. A difference, or a history that stops the
        clocks being worked out (an unreadable version, a bad fixed_from), fails; no git, not a repository, a
        shallow clone or an uncommitted record only warn."""
        if self.live_file is None or not snapshot:
            self.warnings.append("--git: nothing to compare")
            return
        try:
            top = Path(_git(self.root, "rev-parse", "--show-toplevel").strip())
            clocks = _gate_clocks(top, self.live_file)
        except _GitContentError as err:
            self.fail(f"--git: {err}")
            return
        except _GitError as err:
            self.warnings.append(f"--git: not compared: {err}")
            return
        for gate_id, entry in snapshot.items():
            if gate_id not in clocks:
                continue  # no longer in the live record; already warned
            commit, day = clocks[gate_id]
            label = f"requirements.gates[{gate_id}]"
            if entry.get("fixed_commit") != commit:
                self.fail(f"{label}: fixed_commit {entry.get('fixed_commit')} differs from the history ({commit})")
            if entry.get("fixed_date") != day:
                self.fail(f"{label}: fixed_date {entry.get('fixed_date')} differs from the history ({day})")

    def quality_floor_gate(self, snapshot: dict[str, dict]) -> None:
        """RG14 against RG16: when a snapshot exists, the floor must be one of its `>=` gates (same metric text,
        split and threshold = minimum), so the minimum has a fixed date. A malformed floor is already failed."""
        floor = self.record.get("quality_floor")
        if not snapshot or not isinstance(floor, dict):
            return
        metric, split, minimum = floor.get("metric"), floor.get("split"), floor.get("minimum")
        if not (_text(metric) and _text(split) and _number(minimum)):
            return
        for gate in snapshot.values():
            if (gate.get("op") == ">=" and gate.get("metric") == metric and gate.get("split") == split
                    and _number(gate.get("threshold")) and float(gate["threshold"]) == float(minimum)):
                return
        self.fail("quality_floor: no gate in the requirements snapshot has op >=, this metric, this split and a "
                  "threshold equal to minimum")

    def gate_results(self, gates: dict[str, dict]) -> None:
        """RG17: one result per gate, checked against the snapshot's gates (empty when RG16 is absent or malformed).

        Each gate is judged on its own clock: a result read before its gate's fixed_date fails. A metric result must
        meet the gate in the gate's direction on the figure its basis names; a manual result must be met. A blocking
        gate that misses fails, a non-blocking one warns."""
        present = "gate_results" in self.record
        if not gates:
            if present:
                self.fail("gate_results: needs requirements (RG16)")
            return
        entries = self.record.get("gate_results", [])
        if not isinstance(entries, list):
            self.fail("gate_results: must be a list of results, one object per gate")
            return
        if not all(isinstance(e, dict) for e in entries):
            self.fail("gate_results: every entry must be an object")
            return
        seen: set[str] = set()
        for entry in entries:
            gate_id = entry.get("gate")
            if not _text(gate_id):
                self.fail("gate_results: an entry has no gate (the id of the gate it answers)")
                continue
            label = f"gate_results[{gate_id}]"
            if gate_id not in gates:
                self.fail(f"{label}: not a gate in the requirements snapshot")
                continue
            if gate_id in seen:
                self.fail(f"{label}: more than one result for this gate")
                continue
            seen.add(gate_id)
            gate = gates[gate_id]
            if gate.get("kind") == "manual":
                self._manual_result(label, entry, gate)
            else:
                self._metric_result(label, entry, gate)
            if "source" in entry:
                self._result_source(label, entry, metric=gate.get("kind") != "manual")
        for gate_id, gate in gates.items():
            if gate_id in seen:
                continue
            if gate.get("blocking") is True:
                self.fail(f"gate_results: no result for blocking gate {gate_id}")
            else:
                self.warnings.append(f"gate_results: no result for non-blocking gate {gate_id}")

    def _miss(self, gate: dict, message: str) -> None:
        """A gate that is missed fails when it blocks and warns when it does not."""
        if gate.get("blocking") is True:
            self.fail(message)
        else:
            self.warnings.append(message)

    def _result_source(self, label: str, entry: dict, *, metric: bool) -> None:
        """RG17 `source`: the file a result was read from, relative to the root, optionally `#` and a JSON Pointer
        (RFC 6901) to the figure inside it. The file must be under the root; a pointer must resolve, and on a metric
        result to a number equal to `value` (the figure is copied, not recomputed). A manual result takes no pointer."""
        field = f"{label}.source"
        source = entry["source"]
        if not _text(source):
            self.fail(f"{field}: must be a non-empty string, a path under the root with an optional #/json/pointer")
            return
        path, has_pointer, pointer = source.partition("#")
        if has_pointer and not metric:
            self.fail(f"{field}: a pointer needs a metric result")
        if not path.strip():
            self.fail(f"{field}: no path before the pointer; name the file the result was read from")
            return
        if URL.match(path):
            self.fail(f"{field}: {path} is a URL; a source must be a file under the root")
            return
        if ".." in re.split(r"[/\\]", path):
            self.fail(f"{field}: {path!r} uses ..; a source path must stay under the root")
            return
        full = self.local(field, path)
        if full is None or not has_pointer or not metric:
            return
        try:
            document = json.loads(full.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            self.fail(f"{field}: {path} is not valid UTF-8 JSON, so the pointer cannot be read")
            return
        found, figure = _resolve_pointer(document, pointer)
        if not found:
            self.fail(f"{field}: pointer {pointer!r} does not resolve in {path}")
        elif not _number(figure):
            self.fail(f"{field}: {source} holds {figure!r}, not a finite number")
        elif _number(entry.get("value")) and figure != entry["value"]:
            self.fail(f"{field}: {source} holds {figure!r}, not the value {entry['value']!r} (the figure is copied, "
                      "not recomputed)")

    def _manual_result(self, label: str, entry: dict, gate: dict) -> None:
        for extra in sorted(set(entry) - KEYS["gate_results_manual"]):
            self.fail(f"{label}.{extra}: unknown field (a typo hides a required one)")
        if not isinstance(entry.get("met"), bool):
            self.fail(f"{label}.met: missing or not true or false")
        if not _text(entry.get("by")):
            self.fail(f"{label}.by: missing or not a non-empty string")
        if not _date(entry.get("date")):
            self.fail(f"{label}.date: missing or not a real date as YYYY-MM-DD")
        if entry.get("met") is False:
            self._miss(gate, f"{label}: manual gate is not met")

    def _metric_result(self, label: str, entry: dict, gate: dict) -> None:
        for extra in sorted(set(entry) - KEYS["gate_results_metric"]):
            self.fail(f"{label}.{extra}: unknown field (a typo hides a required one)")
        ok = True
        value = entry.get("value")
        if not _number(value):
            self.fail(f"{label}.value: missing or not a finite number")
            ok = False
        split = entry.get("split")
        if not _text(split):
            self.fail(f"{label}.split: missing or not a non-empty string")
        elif split != gate.get("split"):
            self.fail(f"{label}.split: {split!r} differs from the gate's split {gate.get('split')!r}")
        look = entry.get("look")
        if "look" in entry:
            if isinstance(look, bool) or not isinstance(look, int) or look < 1:
                self.fail(f"{label}.look: must be a positive integer (the test-look ledger entry)")
        elif _text(split) and _names_test(split):
            self.fail(f"{label}.look: required on a test split, a positive integer (the test-look ledger entry)")
        basis = gate.get("basis")
        interval = entry.get("interval")
        bounds: list[float] | None = None
        if interval is None:
            if basis in ("ci_lower", "ci_upper"):
                self.fail(f"{label}.interval: required when the gate's basis is {basis}")
                ok = False
        elif (not isinstance(interval, list) or len(interval) != 2 or not all(_number(x) for x in interval)
              or interval[0] > interval[1]):
            self.fail(f"{label}.interval: must be [low, high], two finite numbers with low <= high")
            ok = False
        else:
            bounds = interval
            if _number(value) and not interval[0] <= value <= interval[1]:
                self.fail(f"{label}.value: {value} lies outside interval [{interval[0]}, {interval[1]}]")
                ok = False
        read_on = entry.get("read_on")
        if not _date(read_on):
            self.fail(f"{label}.read_on: missing or not a real date as YYYY-MM-DD")
        elif _date(gate.get("fixed_date")):
            read, fixed = date.fromisoformat(read_on), date.fromisoformat(gate["fixed_date"])
            if read < fixed:
                self.fail(f"{label}.read_on: {read_on} is before the gate's fixed_date {gate['fixed_date']} "
                          "(the rule was set after the result was read)")
            elif read == fixed:
                self.warnings.append(f"{label}.read_on: {read_on} is the gate's fixed_date; dates alone cannot "
                                     "say which came first")
        if not ok or not _number(gate.get("threshold")):
            return
        if basis == "ci_lower" and bounds:
            name, figure = "interval[0]", bounds[0]
        elif basis == "ci_upper" and bounds:
            name, figure = "interval[1]", bounds[1]
        else:
            name, figure = "value", value
        if basis in ("ci_lower", "ci_upper") and bounds and bounds[0] == bounds[1]:
            self.warnings.append(f"{label}.interval: has no width, as a bootstrap gives when no unit differs; use an "
                                 "exact or Wilson interval")
        threshold, op = gate["threshold"], gate["op"]
        if (op == ">=" and figure < threshold) or (op == "<=" and figure > threshold):
            self._miss(gate, f"{label}: {name} {figure} misses the gate ({op} {threshold})")

    def signature(self) -> None:
        """RG15: optional, warned when missing. When present, a bundle file under the root, a tool and an identity.

        The bundle is not verified here: that needs the signing tool, a step in the publish plan."""
        if "signature" not in self.record:
            self.warnings.append("signature: missing; the release is unsigned, so nobody can check that the files "
                                 "they download are the ones approved")
            return
        signature = self.record.get("signature")
        if not isinstance(signature, dict):
            self.fail("signature: must be an object with bundle, tool and identity")
            return
        for extra in sorted(set(signature) - KEYS["signature"]):
            self.fail(f"signature.{extra}: unknown field (a typo hides a required one)")
        bundle = signature.get("bundle")
        if not _text(bundle):
            self.fail("signature.bundle: missing (the path of the signature bundle file, relative to the root)")
        elif URL.match(bundle):  # type: ignore[arg-type]
            self.fail(f"signature.bundle: {bundle} is a URL; give the local path of the bundle, which is "
                      "published beside release.json")
        else:
            self.bundle(self.local("signature.bundle", bundle))
        tool = signature.get("tool")
        if not _text(tool) or not re.search(r"\d", tool):  # type: ignore[arg-type]
            self.fail("signature.tool: missing or names no version (e.g. \"model_signing 1.1.1\")")
        if not _text(signature.get("identity")):
            self.fail("signature.identity: missing (the OIDC identity that signed, or the key fingerprint)")
        if "identity_provider" in signature:
            provider = signature.get("identity_provider")
            if not _text(provider) or not re.fullmatch(r"https?://\S+", provider.strip()):  # type: ignore[union-attr]
                self.fail(f"signature.identity_provider: {provider!r} is not a URL (the OIDC provider used to "
                          "sign, e.g. \"https://accounts.google.com\"); leave it out for a key")

    def bundle(self, path: Path | None) -> None:
        """RG15: the bundle is its own file, not a weight, the model card or the record, and holds a JSON object
        with a mediaType key. That is a shape check only: the signature is not verified here."""
        if path is None:
            return
        others = [w.get("path") for w in self.record.get("weights") or [] if isinstance(w, dict)]
        others += [self.record.get("model_card")]
        for other in others:
            if _text(other) and not URL.match(other):  # type: ignore[arg-type]
                if (self.root / other).resolve() == path.resolve():  # type: ignore[operator]
                    self.fail(f"signature.bundle: {other} is a file the bundle signs, not a bundle")
                    return
        if path.resolve() == self.record_path.resolve():
            self.fail("signature.bundle: names the record itself, not a bundle")
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            data = None
        if not isinstance(data, dict) or "mediaType" not in data:
            self.fail("signature.bundle: not a Sigstore bundle (a JSON object with a mediaType key)")

    def split(self, field: str, value: object, why: str) -> None:
        if not _text(value):
            self.fail(f"{field}: missing (the name of the split)")
        elif _names_test(value):  # type: ignore[arg-type]
            self.fail(f"{field}: {value.strip()!r} names a test split (a word in it starts with \"test\"); "  # type: ignore[union-attr]
                      f"{why}")

    def pointer(self, key: str) -> None:
        self.pointer_value(key, self.record.get(key))

    def pointer_value(self, key: str, value: object) -> None:
        if not isinstance(value, dict):
            self.fail(f"{key}: missing (needs path, commit and date)")
            return
        self.keys(key, value, KEYS[key])
        if not _text(value.get("path")):
            self.fail(f"{key}.path: missing")
        self.local(f"{key}.path", value.get("path"))
        if not _match(SHORT_COMMIT, value.get("commit")):
            self.fail(f"{key}.commit: must be 7 to 40 lowercase hex characters")
        if not _date(value.get("date")):
            self.fail(f"{key}.date: must be a real date as YYYY-MM-DD")

    def run(self) -> None:
        record, publish = self.record, self.stage == "publish"

        for key in sorted(set(record) - set(TOP_LEVEL)):
            self.fail(f"{key}: unknown field (a typo hides a required one)")

        # RG1: bool is an int in Python (True == 1), so test the type exactly.
        version = record.get("schema_version")
        if type(version) is not int or version not in ACCEPTED_SCHEMA:
            self.fail(f"schema_version: must be the integer {SCHEMA_VERSION}")
        elif version != SCHEMA_VERSION:
            message = f"schema_version: {version} has no requirements link; use {SCHEMA_VERSION}"
            if publish:
                self.fail(message)
            else:
                self.warnings.append(message)

        # RG2
        model = record.get("model")
        if not isinstance(model, dict):
            self.fail("model: missing (needs id and version)")
        else:
            self.keys("model", model, KEYS["model"])
            for key in ("id", "version"):
                if not _text(model.get(key)):
                    self.fail(f"model.{key}: missing")

        # RG3
        if not _match(COMMIT, record.get("code_commit")):
            self.fail("code_commit: must be the full 40-character lowercase commit SHA")

        # RG4, RG4.1
        dataset = record.get("dataset")
        if not isinstance(dataset, dict):
            self.fail("dataset: missing (needs content_sha256)")
            dataset = {}
        else:
            self.keys("dataset", dataset, KEYS["dataset"])
        content = dataset.get("content_sha256")
        if not _match(SHA256, content):
            self.fail("dataset.content_sha256: must be the 64-hex content hash from the dataset card (DC1)")
        card = self.local("dataset.card", dataset.get("card"))
        if card is not None and _match(SHA256, content):
            if content not in card.read_text(encoding="utf-8", errors="replace"):
                self.fail(f"dataset.card: {dataset.get('card')} does not contain dataset.content_sha256 {content}")
        terms = dataset.get("terms_checked")
        if terms is not None and not isinstance(terms, bool):
            self.fail("dataset.terms_checked: must be true, false or null")

        # RG5
        weights = record.get("weights")
        formats: list[str] = []
        if not isinstance(weights, list) or not weights:
            self.fail("weights: missing (at least one weight file)")
        else:
            for i, entry in enumerate(weights):
                where = f"weights[{i}]"
                if not isinstance(entry, dict) or not _text(entry.get("path")):
                    self.fail(f"{where}.path: missing")
                    continue
                self.keys(where, entry, KEYS["weights"])
                path = entry["path"]
                expected_format = format_of(path)
                formats.append(expected_format)
                if entry.get("format") != expected_format:
                    self.fail(f"{where}.format: is {entry.get('format')!r}, the file name says {expected_format!r}")
                digest, size = entry.get("sha256"), entry.get("bytes")
                if not _match(SHA256, digest):
                    self.fail(f"{where}.sha256: missing or not 64 lowercase hex characters (run `hash`)")
                if type(size) is not int or size < 0:
                    self.fail(f"{where}.bytes: missing or not a whole number >= 0 (run `hash`)")
                on_disk = self.local(f"{where}.path", path)
                if on_disk is None:
                    continue
                if type(size) is int and on_disk.stat().st_size != size:
                    self.fail(f"{where}.bytes: recorded {size}, file on disk has {on_disk.stat().st_size}")
                if _match(SHA256, digest):
                    actual = file_sha256(on_disk)
                    if actual != digest:
                        self.fail(f"{where}.sha256: recorded {digest}, file on disk is {actual}")
            if formats and not any(f in SAFE_FORMATS for f in formats):
                self.fail(
                    "weights: no safetensors or onnx file; pickle-only weights are never released "
                    f"(formats found: {', '.join(sorted(set(formats)))})"
                )

        # RG6
        parity = record.get("export_parity")
        if not isinstance(parity, dict):
            self.fail("export_parity: missing (a parity result, or not_applicable with a reason)")
        else:
            self.keys("export_parity", parity, KEYS["export_parity"], optional=True)
            if "not_applicable" in parity:
                if not _text(parity.get("not_applicable")):
                    self.fail("export_parity.not_applicable: needs a reason")
                exported = sorted({f for f in formats if f not in CHECKPOINT_FORMATS})
                if exported:
                    self.fail("export_parity: not_applicable is refused when an exported weight ships "
                              f"({', '.join(exported)})")
            else:
                if not _text(parity.get("reference")):
                    self.fail("export_parity.reference: missing (what the export was compared with)")
                diff, tol = parity.get("max_abs_diff"), parity.get("tolerance")
                if not _number(diff) or diff < 0:
                    self.fail("export_parity.max_abs_diff: missing or not a finite number >= 0")
                if not _number(tol) or tol <= 0:
                    self.fail("export_parity.tolerance: missing or not a finite number > 0")
                if _number(diff) and _number(tol) and diff > tol:
                    self.fail(f"export_parity: max_abs_diff {diff} exceeds tolerance {tol}")
                self.parity_context(parity, weights)

        # RG7
        calibration = record.get("calibration")
        if not isinstance(calibration, dict):
            self.fail("calibration: missing (temperature, threshold and checkpoint; method platt with a, b, threshold "
                      "and checkpoint; or not_applicable with a reason)")
        else:
            self.keys("calibration", calibration, KEYS["calibration"], optional=True)
            if "not_applicable" in calibration:
                if not _text(calibration.get("not_applicable")):
                    self.fail("calibration.not_applicable: needs a reason")
            else:
                self.calibration(calibration, weights)

        # RG14: optional; checked before RG13, which may return early at review.
        self.quality_floor()

        # RG16: warned when missing at review, required at publish; checked before RG13 for the same reason.
        snapshot = self.requirements()
        if self.git:
            self.git_clocks(snapshot)
        # RG14 against RG16, and RG17: both need the snapshot, so they follow it.
        self.quality_floor_gate(snapshot)
        self.gate_results(snapshot)

        # RG18: warned when missing at review, required at publish; checked before RG13 for the same reason.
        self.valid_for()

        # RG15: optional with a warning; checked before RG13, which may return early at review.
        self.signature()

        # RG8, RG9
        self.pointer("evidence_pass")
        self.pointer("verifier_pass")

        # RG10, RG11
        if not _text(record.get("model_card")):
            self.fail("model_card: missing (path to the model card)")
        self.local("model_card", record.get("model_card"))
        if not _text(record.get("licence")):
            self.fail("licence: missing")

        # RG12, RG12.1
        registry = record.get("registry")
        if not isinstance(registry, dict):
            self.fail("registry: missing (an object; target may be null until publish)")
        else:
            self.keys("registry", registry, KEYS["registry"])
            target, public = registry.get("target"), registry.get("public")
            if target is not None and target not in TARGETS:
                self.fail(f"registry.target: {target!r} is not one of {', '.join(TARGETS)}")
            if public is not None and not isinstance(public, bool):
                self.fail("registry.public: must be true, false or null")
            if publish:
                if target is None:
                    self.fail("registry.target: no registry chosen")
                if not _text(registry.get("handle")):
                    self.fail("registry.handle: missing (where in the registry the release goes)")
                if not isinstance(public, bool):
                    self.fail("registry.public: must be true or false at publish")
                if public is True and terms is not True:
                    self.fail("dataset.terms_checked: a public registry needs the dataset card's DC2 terms read "
                              "and recorded as allowing it (true)")

        # RG13: required at publish only; its shape is checked whenever it is present.
        approval = record.get("approval")
        if approval is None and not publish:
            return
        if not isinstance(approval, dict):
            self.fail("approval: missing (approved_by and date)")
            return
        self.keys("approval", approval, KEYS["approval"])
        if publish or any(v is not None for v in approval.values()):
            if not _text(approval.get("approved_by")):
                self.fail("approval.approved_by: missing")
            if not _date(approval.get("date")):
                self.fail("approval.date: must be a real date as YYYY-MM-DD")


def check_report(record: dict, root: Path, stage: str = "review", record_path: Path | None = None,
                 git: bool = False) -> tuple[list[str], list[str], list[str]]:
    """(problems, notes, warnings) for `record` at `stage`. Only problems make it fail.

    `record_path` is the record's own file (default: release.json under `root`), which a bundle may not name.
    `git` also recomputes the RG16 gate clocks from git history; without it git is never run."""
    checker = _Checker(record, root, stage, record_path, git)
    checker.run()
    return checker.problems, checker.notes, checker.warnings


def check_record(record: dict, root: Path, stage: str = "review") -> tuple[list[str], list[str]]:
    """(problems, notes) for `record` at `stage`, with local paths resolved under `root`."""
    return check_report(record, root, stage)[:2]


def warnings_in(record: dict, root: Path, stage: str = "review") -> list[str]:
    """What a person should look at before approving; never a reason to fail."""
    return check_report(record, root, stage)[2]


def problems_in(record: dict, root: Path, stage: str = "review") -> list[str]:
    """Every reason `record` is not fit to ship at `stage`. Empty means it passes."""
    return check_record(record, root, stage)[0]


# ---------------------------------------------------------------------------------------------- plan
def _q(value: str) -> str:
    return shlex.quote(value)


def _copy_into(files: list[str], dest: str) -> list[str]:
    """Copy each file to the same relative path under dest."""
    out = []
    for f in files:
        parent = str(PurePosixPath(f).parent)
        target = dest if parent == "." else f"{dest}/{parent}"
        out += [f"mkdir -p {_q(target)}", f"cp {_q(f)} {_q(dest + '/' + f)}"]
    return out


def plan_lines(record: dict, record_path: Path, target: str) -> list[str]:
    """The commands a person would run to publish `record` to `target`. Pure: builds text, runs nothing.

    Two phases: the weights and model card first; then registry.revision or registry.url is written, the
    publish check runs again, and release.json is uploaded last.
    """
    if target not in TARGETS:
        raise ValueError(f"unknown target {target!r}; choose one of {', '.join(TARGETS)}")
    model = record.get("model") if isinstance(record.get("model"), dict) else {}
    registry = record.get("registry") if isinstance(record.get("registry"), dict) else {}
    model_id = str(model.get("id") or "<model.id>")
    version = str(model.get("version") or "<model.version>")
    handle = str(registry.get("handle") or "<registry.handle>")
    commit = str(record.get("code_commit") or "<code_commit>")
    files = [str(w.get("path")) for w in record.get("weights") or [] if isinstance(w, dict) and w.get("path")]
    if _text(record.get("model_card")):
        files.append(str(record["model_card"]))
    files = [f.replace("\\", "/") for f in files]
    rec = record_path.name
    field, meaning = RECORDS[target]
    check = f"python {_q(str(Path(__file__).resolve()))} check --stage publish {_q(rec)}"
    message = f"{model_id} {version} at {commit}"
    signature = record.get("signature") if isinstance(record.get("signature"), dict) else {}
    bundle = str(signature.get("bundle") or "model.sig").replace("\\", "/")
    identity = str(signature.get("identity") or "<signature.identity>")
    provider = str(signature.get("identity_provider") or "<identity provider>")
    signed = f"sign-{version}"

    out = [
        f"# Publish plan for {model_id} {version} to {target}. Nothing here has been run.",
        f"# Run these from the folder that holds {rec}; paths are relative to it.",
    ]
    if registry.get("target") not in (None, target):
        out.append(f"# WARNING: release.json chooses {registry.get('target')!r}, this plan is for {target!r}.")
    if registry.get("target") is None:
        out.append("# WARNING: release.json has no registry chosen; check --stage publish will fail until it does.")
    if not registry.get("handle"):
        out.append("# WARNING: registry.handle is empty; replace <registry.handle> before running.")
    out += [
        check,
        "# Sign (RG15): OpenSSF model signing, the model_signing CLI (pip install model-signing). Commands as in",
        f"# its README, {SIGNING_README}, at v{SIGNING_CLI_VERSION}; run `model_signing --help` for the rest.",
        "# Sign a folder that holds exactly the files phase 1 uploads; the bundle stays outside it, beside the record.",
        *_copy_into(files, signed),
    ]
    sign = f"model_signing sign {_q(signed)} --signature {_q(bundle)}"
    if signature:
        out.append(f"# {rec} already records a signature: verify it; signing again would overwrite the bundle.")
        sign = "# " + sign
    out += [
        sign,
        f"model_signing verify {_q(signed)} --signature {_q(bundle)} --identity {_q(identity)} "
        f"--identity_provider {_q(provider)}",
    ]
    if not signature.get("identity_provider"):
        out.append("# That is Sigstore keyless signing: replace <identity provider> with the OIDC provider used to "
                   "sign.")
    out += [
        "# For a key or a certificate, the sign and verify subcommands differ; follow the README.",
        f"# Verify must pass. Then write signature (bundle, tool with its version, identity, identity_provider) "
        f"in {rec}.",
        "# Phase 1: upload the weights and the model card. release.json stays local.",
    ]

    if target == "kaggle":
        stage = f"kaggle-{version}"
        out += [
            "# Kaggle Models: handle is owner/model-slug/framework/variation.",
            *_copy_into(files, stage),
            f"kaggle models instances versions create {_q(handle)} -p {_q(stage)} -n {_q(message)}",
            "# Do not run any `metadata --update` command: it has made a private dataset public before.",
        ]
    elif target == "hf":
        stage = f"hf-{version}"
        out += [
            "# Hugging Face Hub: handle is owner/repo. One upload of a staged folder makes one commit on main.",
            *_copy_into(files, stage),
            f"hf upload {_q(handle)} {_q(stage)} . --repo-type model --revision main --commit-message {_q(message)}",
        ]
    elif target == "github":
        tag = f"{model_id}-v{version}"
        out += [
            "# GitHub release: handle is owner/repo. The tag points at the code commit; the release starts as a draft.",
            f"gh release create {_q(tag)} {' '.join(_q(f) for f in files)} --repo {_q(handle)} --target {_q(commit)} "
            f"--title {_q(f'{model_id} {version}')} --notes {_q(message)} --draft",
        ]
    elif target == "drive":
        dest = f"{handle}/{model_id}/{version}"
        out += [
            "# Drive folder: handle is the synced Drive folder path. Copy, then compare hashes path for path.",
            *_copy_into(files, dest),
            f"sha256sum {' '.join(_q(f) for f in files)}",
            f"(cd {_q(dest)} && sha256sum {' '.join(_q(f) for f in files)})",
            "# The two lists must match line for line.",
        ]

    out += [
        f"# Then write {field} in {rec}: {meaning}.",
        f"# Phase 2: re-run the publish check on the filled record, then upload {rec} last, with the bundle beside it.",
        check,
    ]
    if target == "kaggle":
        out += [
            f"cp {_q(rec)} {_q(stage + '/' + rec)}",
            *_copy_into([bundle], stage),
            f"kaggle models instances versions create {_q(handle)} -p {_q(stage)} -n {_q(message + ' + release record')}",
            "# Kaggle versions are whole folders: this makes one more version with the same weights plus the record.",
            f"# {field} names the phase 1 version. Check the model's visibility before telling anyone it is published.",
        ]
    elif target == "hf":
        out += [
            f"hf upload {_q(handle)} {_q(rec)} {_q(rec)} --repo-type model --revision main "
            f"--commit-message {_q(message + ' release record')}",
            f"hf upload {_q(handle)} {_q(bundle)} {_q(bundle)} --repo-type model --revision main "
            f"--commit-message {_q(message + ' signature bundle')}",
            "# Users download the weights with --revision set to the phase 1 commit SHA, never a branch name.",
        ]
    elif target == "github":
        out += [
            f"gh release upload {_q(tag)} {_q(rec)} {_q(bundle)} --repo {_q(handle)}",
            "# Publish the draft by hand after checking the asset hashes on the release page.",
        ]
    elif target == "drive":
        out += [f"cp {_q(rec)} {_q(dest + '/' + rec)}", *_copy_into([bundle], dest)]
    out.append("# The record is now frozen; a fix is a new version.")
    return out


# ---------------------------------------------------------------------------------------------- commands
def cmd_init(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if out.exists() and not args.force:
        print(f"error: {out} exists; pass --force to replace it", file=sys.stderr)
        return 1
    record = {
        "schema_version": SCHEMA_VERSION,
        "model": {"id": args.model_id, "version": args.version},
        "code_commit": args.code_commit,
        "dataset": {"content_sha256": args.dataset_sha256, "card": args.dataset_card, "terms_checked": None},
        "weights": [{"path": w, "sha256": None, "format": format_of(w), "bytes": None} for w in args.weights],
        "export_parity": {"reference": None, "max_abs_diff": None, "tolerance": None},
        "calibration": {"temperature": None, "threshold": None, "checkpoint_sha256": None},
        "evidence_pass": {"path": None, "commit": None, "date": None},
        "verifier_pass": {"path": None, "commit": None, "date": None},
        "model_card": args.model_card,
        "licence": args.licence,
        "registry": {"target": args.target, "handle": args.handle, "public": None, "revision": None, "url": None},
        "approval": {"approved_by": None, "date": None},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    dump(record, out)
    print(f"wrote {out}")
    return 0


def cmd_hash(args: argparse.Namespace) -> int:
    path = Path(args.release)
    record = load(path)
    base = Path(args.root) if args.root else path.parent
    weights = record.setdefault("weights", [])
    if not isinstance(weights, list):
        print("error: weights must be a list", file=sys.stderr)
        return 1
    wanted = args.files or [w.get("path") for w in weights if isinstance(w, dict)]
    failed = False
    for name in wanted:
        target = base / name
        if _absolute(name) or not target.is_file():
            print(f"error: {name}: no such file under {base} (paths are relative to the root)", file=sys.stderr)
            failed = True
            continue
        entry = next((w for w in weights if isinstance(w, dict) and w.get("path") == name), None)
        if entry is None:
            entry = {"path": name}
            weights.append(entry)
        entry["sha256"] = file_sha256(target)
        entry["format"] = format_of(name)
        entry["bytes"] = target.stat().st_size
        print(f"{entry['sha256']}  {name}")
    dump(record, path)
    return 1 if failed else 0


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.release)
    try:
        record = load(path)
    except (OSError, ValueError) as exc:
        print(f"FAIL {path}: cannot read: {exc}")
        return 1
    root = Path(args.root) if args.root else path.parent
    problems, notes, warnings = check_report(record, root, args.stage, path, args.git)
    for note in notes:
        print(f"note: {note}")
    for warning in warnings:
        print(f"warning: {warning}")
    if problems:
        print(f"FAIL {path} ({args.stage}): {len(problems)} problem(s)")
        for p in problems:
            print(f"- {p}")
        return 1
    print(f"PASS {path} ({args.stage})")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    path = Path(args.release)
    try:
        record = load(path)
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    text = "\n".join(plan_lines(record, path, args.target)) + "\n"
    out = Path(args.out) if args.out else path.parent / f"publish-plan-{args.target}.sh"
    out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    print(f"# plan written to {out}")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="release.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    i = sub.add_parser("init", help="write a skeleton release.json")
    i.add_argument("--out", default="release.json")
    i.add_argument("--model-id", required=True)
    i.add_argument("--version", required=True)
    i.add_argument("--code-commit")
    i.add_argument("--dataset-sha256")
    i.add_argument("--dataset-card")
    i.add_argument("--weights", nargs="*", default=[])
    i.add_argument("--model-card")
    i.add_argument("--licence")
    i.add_argument("--target", choices=TARGETS, default=None)
    i.add_argument("--handle")
    i.add_argument("--force", action="store_true")
    i.set_defaults(func=cmd_init)

    h = sub.add_parser("hash", help="fill SHA-256, format and size for weight files")
    h.add_argument("release")
    h.add_argument("files", nargs="*")
    h.add_argument("--root", help="folder the weight paths are relative to (default: the record's folder)")
    h.set_defaults(func=cmd_hash)

    c = sub.add_parser("check", help="validate release.json")
    c.add_argument("release")
    c.add_argument("--stage", choices=STAGES, default="review")
    c.add_argument("--root", help="folder local paths are relative to (default: the record's folder)")
    c.add_argument("--git", action="store_true",
                   help="also recompute each RG16 gate's fixed_commit and fixed_date from git history (warns only "
                        "without git, on a shallow clone or with an uncommitted record)")
    c.set_defaults(func=cmd_check)

    pl = sub.add_parser("plan", help="write the publish commands for one registry; runs nothing")
    pl.add_argument("release")
    pl.add_argument("--target", choices=TARGETS, required=True)
    pl.add_argument("--out")
    pl.set_defaults(func=cmd_plan)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
