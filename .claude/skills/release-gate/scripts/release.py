"""Build and check `release.json`, the one record that says a model version is fit to ship.

Stdlib only, Python 3.12. Four subcommands:

    init   write a skeleton release.json from arguments (unknown facts stay null, so `check` fails on them)
    hash   fill SHA-256, format and size for weight files
    check  validate a release.json against the files under --root; exit 1 with every problem listed
    plan   print and write the two-phase commands a person would run to publish to one registry. Runs nothing.

Fields (SPEC.md holds the full text; RG numbers match):

    RG1    schema_version          the integer 1
    RG2    model                   id, version: non-empty strings
    RG3    code_commit             40 hex characters
    RG4    dataset                 content_sha256 (64 hex, dataset-card DC1); card: optional path whose text holds the hash
    RG4.1  dataset.terms_checked   true once the card's DC2 terms were read and allow the registry; needed when public
    RG5    weights                 path (relative), sha256 (64 hex), format, bytes; one safetensors or onnx file at least
    RG6    export_parity           reference, max_abs_diff <= tolerance; or not_applicable (refused if any weight is onnx)
    RG7    calibration             temperature > 0, 0 <= threshold <= 1, checkpoint_sha256; or (detectors) method
                                   "platt", a > 0, b, threshold, checkpoint_sha256; or not_applicable. Warns when
                                   checkpoint_sha256 is none of the shipped weights' sha256
    RG8    evidence_pass           path, commit (7-40 hex), date (YYYY-MM-DD)
    RG9    verifier_pass           path, commit, date
    RG10   model_card              path
    RG11   licence                 non-empty string
    RG12   registry                target (null, kaggle, hf, github, drive), handle, revision, url
    RG12.1 registry.public         true or false, required at publish
    RG13   approval                approved_by, date; required at publish

Local paths are resolved under --root (default: the folder holding release.json) and must exist. A path that
is a URL is not checked and is reported as such. Weight paths must be relative.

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
import sys
from datetime import date
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 1
TARGETS = ("kaggle", "hf", "github", "drive")
STAGES = ("review", "publish")
SAFE_FORMATS = ("safetensors", "onnx")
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
    "evidence_pass", "verifier_pass", "model_card", "licence", "registry", "approval",
)
KEYS = {
    "model": {"id", "version"},
    "dataset": {"content_sha256", "card", "terms_checked"},
    "weights": {"path", "sha256", "format", "bytes"},
    "export_parity": {"reference", "max_abs_diff", "tolerance"},
    "calibration": {"temperature", "method", "a", "b", "threshold", "checkpoint_sha256"},
    "evidence_pass": {"path", "commit", "date"},
    "verifier_pass": {"path", "commit", "date"},
    "registry": {"target", "handle", "public", "revision", "url"},
    "approval": {"approved_by", "date"},
}
# RG7: the classifier form has no `method`; the detector form names one. Keys of one form beside the other fail.
CALIBRATION_METHODS = ("platt",)
CLASSIFIER_ONLY = {"temperature"}
PLATT_ONLY = {"method", "a", "b"}
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
SHORT_COMMIT = re.compile(r"[0-9a-f]{7,40}")
URL = re.compile(r"[a-z][a-z0-9+.-]*://", re.I)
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


def load(path: Path) -> dict:
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("release.json must hold a JSON object")
    return record


def dump(record: dict, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------------------------- check
class _Checker:
    def __init__(self, record: dict, root: Path, stage: str) -> None:
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}")
        self.record, self.root, self.stage = record, root, stage
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.warnings: list[str] = []

    def fail(self, message: str) -> None:
        self.problems.append(message)

    def keys(self, where: str, value: dict, allowed: set[str]) -> None:
        if "not_applicable" in value:
            extra = set(value) - {"not_applicable"}
            if extra:
                self.fail(f"{where}: unknown field(s) beside not_applicable: {', '.join(sorted(extra))}")
            return
        for key in sorted(set(value) - allowed):
            self.fail(f"{where}.{key}: unknown field (a typo hides a required one)")

    def local(self, field: str, value: object, *, relative_only: bool = False) -> Path | None:
        """The file `value` names under the root, or None (missing, URL, refused or absent; problems noted)."""
        if not _text(value):
            return None
        assert isinstance(value, str)
        if URL.match(value):
            self.notes.append(f"{field}: {value} is a URL, not checked")
            return None
        if relative_only and _absolute(value):
            self.fail(f"{field}: absolute path {value!r} refused; paths are relative to the root")
            return None
        full = self.root / value
        if not full.exists():
            self.fail(f"{field}: {value} does not exist under {self.root}")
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
            temp = calibration.get("temperature")
            if not _number(temp) or temp <= 0:
                self.fail("calibration.temperature: missing or not a finite number > 0")
        thr = calibration.get("threshold")
        if not _number(thr) or not 0 <= thr <= 1:
            self.fail("calibration.threshold: missing or not between 0 and 1")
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

    def pointer(self, key: str) -> None:
        value = self.record.get(key)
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
        if type(record.get("schema_version")) is not int or record.get("schema_version") != SCHEMA_VERSION:
            self.fail(f"schema_version: must be the integer {SCHEMA_VERSION}")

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
        if card is not None and card.is_file() and _match(SHA256, content):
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
                on_disk = self.local(f"{where}.path", path, relative_only=True)
                if on_disk is None or not on_disk.is_file():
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
            self.keys("export_parity", parity, KEYS["export_parity"])
            if "not_applicable" in parity:
                if not _text(parity.get("not_applicable")):
                    self.fail("export_parity.not_applicable: needs a reason")
                if "onnx" in formats:
                    self.fail("export_parity: not_applicable is refused when an onnx file ships")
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

        # RG7
        calibration = record.get("calibration")
        if not isinstance(calibration, dict):
            self.fail("calibration: missing (temperature, threshold and checkpoint; method platt with a, b, threshold "
                      "and checkpoint; or not_applicable with a reason)")
        else:
            self.keys("calibration", calibration, KEYS["calibration"])
            if "not_applicable" in calibration:
                if not _text(calibration.get("not_applicable")):
                    self.fail("calibration.not_applicable: needs a reason")
            else:
                self.calibration(calibration, weights)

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


def check_report(record: dict, root: Path, stage: str = "review") -> tuple[list[str], list[str], list[str]]:
    """(problems, notes, warnings) for `record` at `stage`. Only problems make it fail."""
    checker = _Checker(record, root, stage)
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
    out += [check, "# Phase 1: upload the weights and the model card. release.json stays local."]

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
        f"# Phase 2: re-run the publish check on the filled record, then upload {rec} last.",
        check,
    ]
    if target == "kaggle":
        out += [
            f"cp {_q(rec)} {_q(stage + '/' + rec)}",
            f"kaggle models instances versions create {_q(handle)} -p {_q(stage)} -n {_q(message + ' + release record')}",
            "# Kaggle versions are whole folders: this makes one more version with the same weights plus the record.",
            f"# {field} names the phase 1 version. Check the model's visibility before telling anyone it is published.",
        ]
    elif target == "hf":
        out += [
            f"hf upload {_q(handle)} {_q(rec)} {_q(rec)} --repo-type model --revision main "
            f"--commit-message {_q(message + ' release record')}",
            "# Users download the weights with --revision set to the phase 1 commit SHA, never a branch name.",
        ]
    elif target == "github":
        out += [
            f"gh release upload {_q(tag)} {_q(rec)} --repo {_q(handle)}",
            "# Publish the draft by hand after checking the asset hashes on the release page.",
        ]
    elif target == "drive":
        out += [f"cp {_q(rec)} {_q(dest + '/' + rec)}"]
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
    problems, notes, warnings = check_report(record, root, args.stage)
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
