"""Independent checker for a Kaggle edition's run, ledger append and publication receipt (spec 010, FR-024, FR-026).

Verify a downloaded run (outputs plus the executed notebook) against the edition's build declaration:

    python tools/verify_kaggle_run.py runs/kaggle/r50v5 \
        --declaration notebooks/kaggle/rice-pest-detector-train-rt-detr-r50/declaration.json \
        [--notebook <executed .ipynb>] [--images <local validation images>] [--ledger docs/kaggle-runs/LEDGER.md]

Record the anonymous check after the owner has made an edition public:

    python tools/verify_kaggle_run.py receipt kurtvalcorza/<slug> --authorized <YYYY-MM-DD> --public-version <n> \
        --out docs/kaggle-runs/<variant>/receipt.json --ledger docs/kaggle-runs/LEDGER.md

The headline numbers are recomputed with the repository's own `metrics.py` from `val_detections.json`; they must
equal the printed ones exactly, then they are compared with the evaluation record within the tolerances fixed in
the spec's verification contract before the first run. A number outside its tolerance is a finding (DIFFERS) for
the owner, not an error.

A split v2 run (bn.SPLIT2_VARIANTS), made on Colab with the same package lock and driver, is checked against split v2 and its figures are withheld: the record says only
whether the run is sound. tools/compare_split_v2.py reads the figures once, after all six runs are verified. The three
YOLOX-L runs (bn.YOLOX_VARIANTS), made on Runpod, are checked the same way and read by tools/compare_yolox.py.
"""

import argparse
import datetime
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_notebook as bn
from tools import kaggle_driver as kd

LEDGER_HEADER = "| Date (UTC) | Edition | Kaggle version | Code commit | Source hash | GPU | Time | Verdict | Evidence |"
EXACT = 1e-9
BASELINE = 0.474
# Recorded validation figures (docs/evaluation-record.md, wave 2 and D-FINE-L) and the fixed tolerances.
RECORDED = {
    "r50v5-kaggle": {"best_val_map50_species": 0.937, "map50_four_class": 0.861, "count_accuracy": 0.834,
                     "wsb30_mae": 8.67, "onnx_bytes": 171_744_970, "best_epoch": 1},
    "rfdetr-m-kaggle": {"best_val_map50_species": 0.933, "map50_four_class": 0.837, "count_accuracy": 0.846,
                        "wsb30_mae": 9.56, "onnx_bytes": 121_956_743, "best_epoch": 3},
    "dfine-l-kaggle": {"best_val_map50_species": 0.940, "map50_four_class": 0.848, "count_accuracy": 0.822,
                       "wsb30_mae": 8.56, "onnx_bytes": 125_213_572, "best_epoch": 3},
}
TOLERANCE = {"best_val_map50_species": 0.02, "map50_four_class": 0.03, "count_accuracy": 0.04, "wsb30_mae": 2.0,
             "onnx_bytes": 0.01}  # onnx_bytes: relative
EXPECTED_OUTPUTS = ("run_summary.json", "val_metrics.json", "val_detections.json", "best.pt", "best.json",
                    "history.jsonl", "model.onnx", "export_record.json", "reload_check.json",
                    "reload_onnx_detections.json", "predictions_val_sample.csv")
# Outputs whose hash run_summary.json must record (R18); the summary's own list cannot leave one out.
REQUIRED_ARTIFACTS = ("best.pt", "model.onnx")
# Outputs of the ONNX export and its checks. A split v2 run is not failed for them: its figures come from the trained
# model's own detections, and an export problem is not a reason to repeat it (docs/evaluation-record.md).
ONNX_OUTPUTS = ("model.onnx", "export_record.json", "reload_check.json", "reload_onnx_detections.json",
                "predictions_val_sample.csv")
SPLIT2_RECORDS = ROOT / "docs" / "split-v2-runs"
USER_AGENT = "Mozilla/5.0 (compatible; anonymous-visibility-check)"


def split2_record(variant: str) -> Path:
    """Where the verification record of a split v2 run is committed."""
    return SPLIT2_RECORDS / f"{variant}-verification.json"


# tools/export_onnx.py's parity tolerances (it imports torch, so they are restated; a test keeps them equal).
RELOAD_TOLERANCES = {"iou_min": 0.99, "score_diff_max": 1e-3}


def recompute(detections: dict, manifest: dict, coco: dict | None = None) -> dict:
    """Headline validation numbers from the saved raw detections, with the repository's metric code."""
    from rice_pest_detector.metrics import count_accuracy, count_errors, map50, species_counts

    records = [r for r in manifest["images"] if r["split"] == "val"]
    if coco is None:  # the editions and the 2026-11-14 seed runs ran on split v1
        coco = json.loads((bn.DATA_DIR / "annotations_val.json").read_text(encoding="utf-8"))
    threshold = detections["threshold"]
    by_file = {img["file"]: img for img in detections["images"]}
    dets, preds, refs = [], [], []
    for image_id, rec in enumerate(records, start=1):
        found = by_file[rec["file"]]["detections"]
        dets += [{"image_id": image_id, **d} for d in found]
        preds.append(species_counts([d["category_id"] - 1 for d in found if d["score"] >= threshold]))
        refs.append(species_counts([b[0] for b in rec["boxes"]]))
    by_class = {k: v for k, v in map50(coco, dets, group_species=False).items() if k != "all"}
    errors = count_errors(preds, refs)
    return {"map50_species": map50(coco, dets, group_species=True)["all"],
            "map50_four_class": sum(by_class.values()) / len(by_class), "map50_by_class": by_class,
            "count_accuracy": count_accuracy(preds, refs),
            "count_accuracy_no_detection_baseline": count_accuracy([species_counts([]) for _ in refs], refs),
            "mae": {"rbb": errors["RBB"]["mae"], "wsb": errors["WSB"]["mae"]},
            "wsb30_mae": errors["WSB"]["mae_by_density"]["30+"]["mae"],
            "wsb30_images": errors["WSB"]["mae_by_density"]["30+"]["images"]}


def _equal(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= EXACT
    return a == b


def compare(variant: str, summary: dict) -> list[dict]:
    observed = {"best_val_map50_species": summary["training"]["best_val_map50_species"],
                "map50_four_class": summary["validation"]["map50_four_class"],
                "count_accuracy": summary["validation"]["count_accuracy"],
                "wsb30_mae": summary["validation"]["wsb30_mae"],
                "onnx_bytes": (summary["artifacts"].get("model.onnx") or {}).get("bytes")}
    if variant in bn.SEED_VARIANTS:  # another seed is expected to land elsewhere: record, do not compare
        return [{"metric": m, "kaggle": v, "recorded": None, "tolerance": "seed run, not compared",
                 "verdict": "RECORDED"} for m, v in observed.items()]
    rec, out = RECORDED[variant], []
    for metric, value in observed.items():
        tol = TOLERANCE[metric]
        limit = tol * rec[metric] if metric == "onnx_bytes" else tol
        within = value is not None and abs(value - rec[metric]) <= limit + EXACT
        out.append({"metric": metric, "kaggle": value, "recorded": rec[metric],
                    "tolerance": f"±{tol:.0%}" if metric == "onnx_bytes" else tol,
                    "verdict": "WITHIN" if within else "OUTSIDE"})
    baseline = summary["validation"]["count_accuracy_no_detection_baseline"]
    out.append({"metric": "count_accuracy_no_detection_baseline", "kaggle": baseline, "recorded": BASELINE,
                "tolerance": "exact to 3 places", "verdict": "WITHIN" if round(baseline, 3) == BASELINE else "OUTSIDE"})
    out.append({"metric": "best_epoch", "kaggle": summary["training"]["best_epoch"], "recorded": rec["best_epoch"],
                "tolerance": "recorded, not compared", "verdict": "RECORDED"})
    return out


def required_gpu(variant: str) -> str:
    """The kind of GPU every session of this run must have used."""
    return bn.VARIANTS[variant].get("gpu", "T4")


def session_problems(run_dir: Path, summary: dict, edition: dict) -> list[str]:
    """A run may continue after a session that ended early; every session must be recorded and use the same setup."""
    try:
        sessions = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
        starts = [s["first_epoch"] for s in sessions]
        same = all((s["variant"], s["seed"]) == (edition["variant"], edition["seed"]) for s in sessions)
        gpu = required_gpu(edition["variant"])
        gpus = all(gpu in s["gpu"] for s in sessions)
        times = [s["started_utc"] for s in sessions]
        in_order = (all(type(first) is int for first in starts) and starts[0] == 0 and starts == sorted(starts)
                    and starts[-1] <= edition["epochs"])
        timed = all(isinstance(t, str) and re.fullmatch(r"\d{8}T\d{6}Z", t) for t in times) and times == sorted(times)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        return [f"sessions.json unreadable ({exc!r})"]
    problems = []
    if not same:
        problems.append("sessions.json names another run")
    if not gpus:
        problems.append(f"a session did not use the required {gpu}")
    if not timed:
        problems.append(f"session start times {times}")
    if not in_order or any(first == 0 for first in starts[1:]):
        problems.append(f"sessions start at epochs {starts}")
    if summary["training"].get("resumed") is not (len(sessions) > 1):
        problems.append(f"{len(sessions)} session(s) recorded, but resumed is {summary['training'].get('resumed')!r}")
    return problems


def split2_problems(run_dir: Path, summary: dict, detections: dict, manifest: dict, coco_sha256: str,
                    declaration: dict) -> list[str]:
    """What the shared checks do not cover for a split v2 run: its seed, data, recipe, threshold and completeness."""
    edition = bn.kaggle_edition(declaration["variant"], declaration["model"]["revision"])
    problems = []
    try:
        config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        history = [json.loads(ln) for ln in (run_dir / "history.jsonl").read_text(encoding="utf-8").splitlines() if ln]
        experiment = config["experiment"]
        epochs = [row["epoch"] for row in history]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"config.json or history.jsonl unreadable ({exc!r})"]
    for key in ("base_model", "revision", "epochs", "batch_size", "input_size", "seed",
                *(["fp16"] if "fp16" in edition else [])):
        if config.get(key) != edition[key]:
            problems.append(f"config.json {key} {config.get(key)!r}, declared {edition[key]!r}")
    manifest_sha256 = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()
    if experiment.get("manifest_sha256") != manifest_sha256:
        problems.append("trained on another split manifest")
    if experiment.get("annotations_val_sha256") != coco_sha256:
        problems.append("judged on other validation annotations")
    if epochs != list(range(edition["epochs"])):
        problems.append(f"history.jsonl does not hold epochs 0 to {edition['epochs'] - 1} once each")
    problems += session_problems(run_dir, summary, edition)
    if detections.get("threshold") != edition["threshold"]:
        problems.append(f"val_detections.json threshold {detections.get('threshold')!r}, "
                        f"declared {edition['threshold']!r}")
    if detections.get("score_floor") != 0.0:
        problems.append("val_detections.json does not keep every detection")
    if [i["file"] for i in detections["images"]] != [r["file"] for r in manifest["images"] if r["split"] == "val"]:
        problems.append("val_detections.json does not list each validation photo once, in manifest order")
    if summary.get("test_look") != "skipped":
        problems.append(f"test look {summary.get('test_look')!r}")
    return problems


def _executed_notebook(run_dir: Path, notebook: Path | None) -> Path | None:
    if notebook:
        return notebook
    found = sorted(run_dir.glob("*.ipynb"))
    return found[0] if found else None


def verify(run_dir: Path, declaration: dict, notebook: Path | None = None, images: Path | None = None,
           kernel_version: int | None = None, code_commit: str | None = None) -> dict:
    run_dir = Path(run_dir)
    variant = declaration["variant"]
    findings, failed = [], []
    split2 = bn.is_split2(variant)
    onnx = [] if split2 else failed  # where a problem with the ONNX file goes
    result = {"variant": variant, **({"platform": bn.VARIANTS[variant]["platform"]} if split2 else
                                    {"kernel": declaration["kaggle"]["id"], "kernel_version": kernel_version}),
              "code_commit": code_commit}
    nb_path = _executed_notebook(run_dir, notebook)
    if nb_path is None or not nb_path.is_file():
        failed.append("executed notebook missing")
        observed, errors = None, None
    else:
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        observed = bn.cell_sources_sha256(nb)
        errors = sum(o.get("output_type") == "error" for c in nb["cells"] for o in c.get("outputs", []))
    result["source"] = {"declared": declaration["cell_sources_sha256"], "observed": observed,
                        "match": observed == declaration["cell_sources_sha256"]}
    if not result["source"]["match"]:
        failed.append("notebook source differs from the declaration")
    result["errors_in_executed_notebook"] = errors
    if errors:
        failed.append(f"{errors} error output(s) in the executed notebook")
    missing = [n for n in EXPECTED_OUTPUTS if not (run_dir / n).is_file()]
    if split2:
        onnx += [f"missing output: {n}" for n in missing if n in ONNX_OUTPUTS]
        missing = [n for n in missing if n not in ONNX_OUTPUTS]
    if missing:
        failed.append("missing outputs: " + ", ".join(missing))
        result.update(verdict="FAILED", findings=failed)
        return result
    summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
    lock = summary.get("environment", {}).get("lock_sha256")
    result["lock"] = {"declared": declaration["lock"]["sha256"], "observed": lock,
                      "match": lock == declaration["lock"]["sha256"]}
    if not result["lock"]["match"]:
        failed.append("lock differs from the declaration")
    gpu = summary.get("runtime", {}).get("gpu") or ""
    result["gpu"] = gpu
    if required_gpu(variant) not in gpu:
        failed.append(f"GPU {gpu!r} is not the required {required_gpu(variant)}")
    if summary.get("status") != "PASS":  # the driver writes FAIL only for a reload check that did not pass
        (onnx if summary.get("status") == "FAIL" else failed).append(f"run status {summary.get('status')!r}")
    result["artifacts"] = {}
    for name in REQUIRED_ARTIFACTS:  # F1, F5: an entry left out or null fails, and is reported, not raised
        if not isinstance(summary["artifacts"].get(name), dict):
            (onnx if name in ONNX_OUTPUTS else failed).append(f"{name} is not recorded in run_summary.json")
    for name, rec in summary["artifacts"].items():
        if split2 and name in ONNX_OUTPUTS and not (run_dir / name).is_file():  # already listed as missing
            result["artifacts"][name] = "missing"
            continue
        ok = rec is not None and kd.sha256_file(run_dir / name) == rec["sha256"]
        result["artifacts"][name] = "match" if ok else "MISMATCH"
        if not ok:
            failed.append(f"{name} hash differs from run_summary.json")
    manifest = json.loads(bn.data_file(variant, "split_manifest.json").read_text(encoding="utf-8"))
    coco_bytes = bn.data_file(variant, "annotations_val.json").read_bytes()
    detections = json.loads((run_dir / "val_detections.json").read_text(encoding="utf-8"))
    if split2:
        problems = split2_problems(run_dir, summary, detections, manifest, hashlib.sha256(coco_bytes).hexdigest(),
                                   declaration)
        result["split_v2_check"] = problems
        try:
            result["sessions"] = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):  # the session check has failed the run, or another check did first
            result["sessions"] = None
        failed += ["split v2 check: " + p for p in problems]
        if any("each validation photo" in p for p in problems):  # nothing sound to recompute
            result.update(verdict="FAILED", findings=failed)
            return result
    recomputed = recompute(detections, manifest, json.loads(coco_bytes))
    printed = {k: summary["validation"].get(k) for k in recomputed}
    result["recomputed_equal"] = _equal(recomputed, printed)
    if not result["recomputed_equal"]:
        diff = [k for k in recomputed if not _equal(recomputed[k], printed[k])]
        failed.append("recomputed numbers differ from the printed ones: " + ", ".join(diff))
    result["reload_check"] = reload_problems(run_dir, summary, manifest, declaration)
    onnx += ["reload check: " + p for p in result["reload_check"]]
    if split2:
        result["seed"] = bn.VARIANTS[variant]["seed"]
        result["val_detections_sha256"] = kd.sha256_file(run_dir / "val_detections.json")
        result["figures"] = ("withheld until all three YOLOX-L runs are verified (tools/compare_yolox.py)"
                             if bn.is_yolox(variant) else
                             "withheld until all six split v2 runs are verified (tools/compare_split_v2.py)")
    result["comparisons"] = [] if split2 else compare(variant, summary)
    findings += [f"{c['metric']}: {c['kaggle']} vs recorded {c['recorded']} (tolerance {c['tolerance']})"
                 for c in result["comparisons"] if c["verdict"] == "OUTSIDE"]
    result["local_onnx_check"] = ("SKIPPED (ONNX problem)" if split2 and onnx
                                  else local_onnx_check(run_dir, manifest, declaration, images))
    if result["local_onnx_check"] == "FAIL":
        onnx.append("local ONNX check failed")
    if split2:
        result["onnx_problems"] = onnx  # recorded; not a reason to repeat the run
    result["training_seconds"] = summary.get("durations_s", {}).get("total")
    remote_only = result["local_onnx_check"].startswith("SKIPPED")
    result["verdict"] = ("FAILED" if failed else "DIFFERS" if findings
                         else "VERIFIED-REMOTE" if remote_only else "VERIFIED")
    result["findings"] = failed + findings
    return result


# VERIFIED-REMOTE: every check passed but the local ONNX check was skipped (no --images), so parity rests on the
# run's own reload report alone. It counts as verified; the ledger records which kind of verification it was.
VERIFIED_VERDICTS = ("VERIFIED", "VERIFIED-REMOTE")


def reload_problems(run_dir: Path, summary: dict, manifest: dict, declaration: dict) -> list[str]:
    """What is wrong with the run's own fresh-process reload report; an empty list means it holds up."""
    try:
        report = json.loads((run_dir / "reload_check.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"reload_check.json unreadable ({exc})"]
    keys = ("photos", "files", "detections_compared", "failures", "verdict", "threshold", "min_iou",
            "max_score_diff", "iou_min", "score_diff_max", "score_tolerance_enforced")
    if not isinstance(report, dict) or any(k not in report for k in keys):
        return ["reload_check.json lacks " + ", ".join(k for k in keys if not isinstance(report, dict)
                                                       or k not in report)]
    edition = bn.kaggle_edition(declaration["variant"], declaration["model"]["revision"])
    files = [r["file"] for r in manifest["images"] if r["split"] == "val"][:kd.RELOAD_PHOTOS]
    problems = []
    if report["verdict"] != "PASS" or report["failures"]:
        problems.append(f"verdict {report['verdict']!r} with {len(report['failures'] or [])} failure(s)")
    if not isinstance(report["detections_compared"], int) or report["detections_compared"] < 1:
        problems.append(f"{report['detections_compared']!r} detections compared")
    if report["photos"] != kd.RELOAD_PHOTOS or report["files"] != files:
        problems.append(f"photos are not the first {kd.RELOAD_PHOTOS} validation records")
    if report["threshold"] != edition["threshold"]:
        problems.append(f"threshold {report['threshold']!r}, declared {edition['threshold']!r}")
    if report["score_tolerance_enforced"] != edition["score_tolerance_enforced"]:
        problems.append("score tolerance enforcement differs from the edition")
    if any(report[k] != v for k, v in RELOAD_TOLERANCES.items()):
        problems.append("tolerances differ from tools/export_onnx.py")
    elif not isinstance(report["min_iou"], (int, float)) or report["min_iou"] < report["iou_min"]:
        problems.append(f"min IoU {report['min_iou']!r} below {report['iou_min']}")
    elif report["score_tolerance_enforced"] and not report["max_score_diff"] <= report["score_diff_max"]:
        problems.append(f"max score difference {report['max_score_diff']!r} above {report['score_diff_max']}")
    printed = summary.get("reload_check") or {}
    if any(printed.get(k) != report[k] for k in ("photos", "detections_compared", "verdict")):
        problems.append("run_summary.json reload_check differs from reload_check.json")
    return problems


def local_onnx_check(run_dir: Path, manifest: dict, declaration: dict, images: Path | None) -> str:
    """Run the downloaded ONNX file on CPU on the reload-check photos and compare with the notebook's detections."""
    if images is None:
        return "SKIPPED (no images)"
    edition = bn.kaggle_edition(declaration["variant"], declaration["model"]["revision"])
    records = [r for r in manifest["images"] if r["split"] == "val"][:kd.RELOAD_PHOTOS]
    ours = kd.onnx_detect(run_dir / "model.onnx", records, Path(images), edition["input_size"], edition["threshold"])
    theirs = json.loads((run_dir / "reload_onnx_detections.json").read_text(encoding="utf-8"))
    report = kd.compare_detections(ours, theirs, edition["score_tolerance_enforced"])
    return report["verdict"]


# ---------------------------------------------------------------- ledger and edition status


def ledger_rows(text: str) -> list[dict]:
    keys = ["date", "edition", "version", "commit", "source", "gpu", "time", "verdict", "evidence"]
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == len(keys) and cells[0][:2] == "20":
            rows.append(dict(zip(keys, cells, strict=True)))
    return rows


def append_ledger(ledger: Path, row: dict) -> None:
    """Append one row; existing rows are never edited (corrections are new rows)."""
    ledger = Path(ledger)
    text = ledger.read_text(encoding="utf-8") if ledger.exists() else ""
    if LEDGER_HEADER not in text:
        raise ValueError(f"{ledger} has no ledger table header")
    line = "| " + " | ".join(str(row[k]) for k in ("date", "edition", "version", "commit", "source", "gpu", "time",
                                                    "verdict", "evidence")) + " |\n"
    with ledger.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(("" if text.endswith("\n") else "\n") + line)


def edition_status(ledger_text: str, declaration: dict) -> dict:
    """Current state of an edition: rows for an older source (the lock is carried in the sources) are history."""
    source = declaration["cell_sources_sha256"][:12]
    rows = [r for r in ledger_rows(ledger_text) if r["edition"] == declaration["variant"]]
    current = [r for r in rows if r["source"].rstrip("…").startswith(source) or source.startswith(r["source"].rstrip("…"))]
    verdicts = [r["verdict"] for r in current]
    state = ("public" if "PUBLIC" in verdicts else "verified" if any(v in VERIFIED_VERDICTS for v in verdicts)
             else "candidate")
    return {"state": state, "current": current, "history": [r for r in rows if r not in current]}


def _row(result: dict, evidence: str) -> dict:
    seconds = result.get("training_seconds")
    return {"date": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d"), "edition": result["variant"],
            "version": (result.get("platform") or "").capitalize() or result.get("kernel_version") or "?",
            "commit": (result.get("code_commit") or "?")[:7],
            "source": (result["source"]["observed"] or "none")[:12] + "…", "gpu": result.get("gpu") or "?",
            "time": f"{seconds / 3600:.1f} h" if seconds else "?", "verdict": result["verdict"],
            "evidence": evidence}


# ---------------------------------------------------------------- receipt


def http_get(url: str) -> tuple[int, bytes]:
    """Anonymous GET: no credentials, no cookies, a generic User-Agent."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""


def receipt(ref: str, ledger: Path, authorized: str, public_version: int) -> dict:
    owner, slug = ref.split("/", 1)
    variant = next((v for v, k in bn.KAGGLE_VARIANTS.items() if k["slug"] == slug), None)
    if variant is None:
        raise ValueError(f"{ref} is not a Kaggle edition of this project")
    rows = ledger_rows(Path(ledger).read_text(encoding="utf-8"))
    verified = [r for r in rows if r["edition"] == variant and r["verdict"] in VERIFIED_VERDICTS]
    if not verified:
        raise RuntimeError(f"{variant} has no VERIFIED run in the ledger; no receipt is written before verification")
    page_status, _ = http_get(f"https://www.kaggle.com/code/{owner}/{slug}")
    api_status, body = http_get(f"https://www.kaggle.com/api/v1/kernels/pull?userName={owner}&kernelSlug={slug}")
    try:
        is_private = json.loads(body)["metadata"]["isPrivate"] if api_status == 200 else None
    except (ValueError, KeyError, TypeError):
        is_private = None
    return {"ref": ref, "authorized_by": f"owner, {authorized} (route: Share → Public in the Kaggle interface)",
            "public_version": public_version,
            "verified_run": f"docs/kaggle-runs/{verified[-1]['evidence']} ({verified[-1]['verdict']})",
            "anonymous_page_http": page_status, "anonymous_api_http": api_status,
            "anonymous_api_is_private": is_private, "new_version_created": False,
            "metadata_updated": ("generator variant public=True; kernel-metadata.json is_private false"
                                 if bn.KAGGLE_VARIANTS[variant]["public"] else
                                 "not yet: generator variant public=False; kernel-metadata.json is_private true")}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "receipt":
        ap = argparse.ArgumentParser(prog="verify_kaggle_run.py receipt")
        ap.add_argument("ref")
        ap.add_argument("--authorized", required=True, help="date the owner made the edition public")
        ap.add_argument("--public-version", type=int, required=True)
        ap.add_argument("--out", type=Path, required=True)
        ap.add_argument("--ledger", type=Path, required=True)
        args = ap.parse_args(argv[1:])
        rec = receipt(args.ref, args.ledger, args.authorized, args.public_version)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        ok = rec["anonymous_page_http"] == 200 and rec["anonymous_api_http"] == 200 and rec["anonymous_api_is_private"] is False
        variant = next(v for v, k in bn.KAGGLE_VARIANTS.items() if k["slug"] == args.ref.split("/", 1)[1])
        verified = [r for r in ledger_rows(args.ledger.read_text(encoding="utf-8"))
                    if r["edition"] == variant and r["verdict"] in VERIFIED_VERDICTS][-1]  # the run the receipt rests on
        append_ledger(args.ledger, {"date": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d"),
                                    "edition": variant, "version": args.public_version, "commit": verified["commit"],
                                    "source": verified["source"], "gpu": "-", "time": "-",
                                    "verdict": "PUBLIC" if ok else "NOT-PUBLIC",
                                    "evidence": f"{variant.removesuffix('-kaggle')}/receipt.json"})
        print(json.dumps(rec, indent=1))  # ASCII escapes: a Windows console cannot print every character
        return 0 if ok else 1
    ap = argparse.ArgumentParser(description="Verify a downloaded Kaggle edition run")
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--declaration", type=Path, required=True)
    ap.add_argument("--notebook", type=Path)
    ap.add_argument("--images", type=Path)
    ap.add_argument("--kernel-version", type=int)
    ap.add_argument("--code-commit")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--ledger", type=Path)
    args = ap.parse_args(argv)
    declaration = json.loads(args.declaration.read_text(encoding="utf-8"))
    result = verify(args.run_dir, declaration, args.notebook, args.images, args.kernel_version, args.code_commit)
    short = declaration["variant"].removesuffix("-kaggle")
    split2 = bn.is_split2(declaration["variant"])
    out = args.out or (split2_record(short) if split2 else ROOT / "docs" / "kaggle-runs" / short / "verification.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    if args.ledger:
        append_ledger(args.ledger, _row(result, f"{'../split-v2-runs' if split2 else short}/{out.name}"))
    print(json.dumps(result, indent=1))
    return 0 if result["verdict"] in VERIFIED_VERDICTS else 1


if __name__ == "__main__":
    sys.exit(main())

