"""Read the six split v2 runs once: r50-v5 and RF-DETR-M, three seeds each (docs/evaluation-record.md, "Split v2 runs").

    python -m tools.compare_split_v2 --runs <folder with one sub-folder per variant> \\
        --out docs/split-v2-runs/comparison.json

It prints and writes nothing unless all six runs have a passing record from tools/verify_kaggle_run.py for the very
detections in the folder. Every figure is on the validation split; the test split is never read.

- Count accuracy is out of fold: the photos are divided into five folds with every capture session kept in one fold,
  and each fold is counted at the threshold chosen on the other four (tools/choose_demo_threshold.py's rule).
- J1: the mean of r50-v5's three figures against the prediction written before the runs.
- J5: for each photo, the share of seeds that count it right, r50-v5 minus RF-DETR-M; the mean with a two-sided 95% t
  interval clustered by capture session.
- Two further readings decide nothing: the published threshold, and the same out-of-fold choice with the threshold
  searched up to 0.80, which shows whether the 0.50 limit of the main search matters.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from rice_pest_detector.metrics import count_accuracy, species_counts
from tools import build_notebook as bn
from tools import verify_kaggle_run as vk
from tools.calibrate_scores import K, _counts_at, family_folds
from tools.choose_demo_threshold import FLOOR, GRID, choose_threshold
from tools.kaggle_driver import sha256_file

J1_REFERENCE = 0.834  # r50-v5 on split v1, out of fold
J1_EXPECTED_DROP = 0.03
J1_REFUTED_AT = 0.81
WIDE_GRID = np.round(np.arange(0.02, 0.8001, 0.02), 2)  # GRID continued to 0.80
EPS = 1e-9


def find_detections(runs: Path, variant: str) -> Path:
    found = sorted((Path(runs) / variant).rglob("val_detections.json"))
    if len(found) != 1:
        raise SystemExit(f"{variant}: {len(found)} val_detections.json under {Path(runs) / variant}, expected 1")
    return found[0]


def readable_runs(runs: Path, record=vk.split2_record, variants: dict | None = None) -> dict[str, dict]:
    """Every run's detections (default: the six), or an exit that names what is missing and shows no figure."""
    variants = bn.SPLIT2_VARIANTS if variants is None else variants
    problems, out = [], {}
    for variant, v in variants.items():
        path = record(variant)
        if not path.is_file():
            problems.append(f"{variant}: no verification record")
            continue
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("variant") != variant or rec.get("seed") != v["seed"]:
            problems.append(f"{variant}: the record is for {rec.get('variant')!r}, seed {rec.get('seed')!r}")
        elif rec.get("verdict") not in vk.VERIFIED_VERDICTS:
            problems.append(f"{variant}: verdict {rec.get('verdict')!r}")
        else:
            detections = find_detections(runs, variant)
            if sha256_file(detections) != rec.get("val_detections_sha256"):
                problems.append(f"{variant}: val_detections.json is not the verified file")
            else:
                out[variant] = json.loads(detections.read_text(encoding="utf-8"))
    if problems:
        raise SystemExit(f"Not all {len(variants)} runs can be read, so no figure is shown:\n  " + "\n  ".join(problems))
    return out


def photos(detections: dict, records: list[dict]) -> list[dict]:
    """The validation photos in manifest order, in the shape choose_threshold reads."""
    by_file = {i["file"]: i["detections"] for i in detections["images"]}
    return [{"refs": species_counts([b[0] for b in r["boxes"]]),
             "dets": [{"class_id": d["category_id"] - 1, "score": d["score"]} for d in by_file[r["file"]]
                      if d["score"] >= FLOOR]} for r in records]


def counted_right(preds: list[dict], refs: list[dict]) -> np.ndarray:
    return np.array([count_accuracy([p], [r]) for p, r in zip(preds, refs, strict=True)])


def out_of_fold(images: list[dict], sessions: list[str], grid=GRID) -> tuple[np.ndarray, list[float]]:
    """(1 or 0 for each photo, the threshold each fold is counted at)."""
    folds = np.array(family_folds(sessions, K))
    right, thresholds = np.zeros(len(images)), []
    for fold in range(K):
        threshold, _ = choose_threshold([im for im, f in zip(images, folds, strict=True) if f != fold], grid)
        held = np.flatnonzero(folds == fold)
        part = [images[i] for i in held]
        right[held] = counted_right(_counts_at(part, threshold), [im["refs"] for im in part])
        thresholds.append(float(threshold))
    return right, thresholds


def clustered_interval(diff: np.ndarray, clusters: list[str]) -> dict:
    """Mean of `diff` with a two-sided 95% t interval whose standard error is clustered."""
    from scipy.stats import t

    names, index = np.unique(clusters, return_inverse=True)
    g, mean = len(names), float(diff.mean())
    totals = np.bincount(index, weights=diff - mean)
    se = float(np.sqrt(g / (g - 1) * (totals ** 2).sum()) / len(diff))
    half = float(t.ppf(0.975, g - 1)) * se
    return {"mean": mean, "standard_error": se, "low": mean - half, "high": mean + half, "clusters": g, "df": g - 1}


def j1_reading(mean: float) -> str:
    if mean >= J1_REFUTED_AT - EPS:
        return "refuted"
    return "as predicted" if mean <= J1_REFERENCE - J1_EXPECTED_DROP + EPS else "undecided"


def j5_reading(interval: dict) -> str:
    if interval["low"] > 0:
        return "r50-v5 counts better on these photos"
    if interval["high"] < 0:
        return "RF-DETR-M counts better on these photos"
    return "not shown to differ (this does not show that they are equal)"


def read_runs(runs: dict[str, dict], records: list[dict]) -> tuple[list[dict], dict[str, list], float]:
    """(one row of figures per run, each model's out-of-fold results per seed and photo, the count-nothing baseline)."""
    sessions = [r["session"] for r in records]
    rows, right = [], {}
    for variant, detections in runs.items():
        v = bn.VARIANTS[variant]
        images = photos(detections, records)
        refs = [im["refs"] for im in images]
        oof, thresholds = out_of_fold(images, sessions)
        wide, wide_thresholds = out_of_fold(images, sessions, WIDE_GRID)
        published = detections["threshold"]
        right.setdefault(v["source"], []).append(oof)
        rows.append({"variant": variant, "model": v["label"], "seed": v["seed"],
                     "count_accuracy_out_of_fold": float(oof.mean()), "fold_thresholds": thresholds,
                     "published_threshold": published,
                     "count_accuracy_at_published_threshold": count_accuracy(_counts_at(images, published), refs),
                     "count_accuracy_out_of_fold_grid_to_0.80": float(wide.mean()),
                     "fold_thresholds_grid_to_0.80": wide_thresholds})
    return rows, right, count_accuracy([species_counts([]) for _ in refs], refs)


def compare(runs: dict[str, dict], records: list[dict]) -> dict:
    sessions = [r["session"] for r in records]
    rows, right, baseline = read_runs(runs, records)
    j1_mean = float(np.mean(right["r50v5"]))
    interval = clustered_interval(np.mean(right["r50v5"], axis=0) - np.mean(right["rfdetr-m"], axis=0), sessions)
    return {"split": "validation, split v2", "photos": len(records), "sessions": len(set(sessions)), "runs": rows,
            "count_accuracy_no_detection_baseline": baseline,
            "j1": {"mean_count_accuracy": j1_mean, "split_v1_reference": J1_REFERENCE, "reading": j1_reading(j1_mean)},
            "j5": {"difference": "r50-v5 minus RF-DETR-M", **interval, "reading": j5_reading(interval)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, required=True, help="folder with one sub-folder per split v2 variant")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    runs = readable_runs(args.runs)
    manifest = json.loads((bn.ROOT / "data" / "split_manifest.json").read_text(encoding="utf-8"))
    result = compare(runs, [r for r in manifest["images"] if r["split"] == "val"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
