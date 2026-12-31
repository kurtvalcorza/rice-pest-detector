"""Read the YOLOX-L baseline once: three YOLOX-L runs against the three r50-v5 runs on split v2, same seeds
(docs/evaluation-record.md, "YOLOX-L baseline").

    python -m tools.compare_yolox --runs <folder with one sub-folder per variant> --out docs/split-v2-runs/yolox-comparison.json

It prints and writes nothing unless all six runs have a passing record from tools/verify_kaggle_run.py for the very
detections in the folder. Every figure is on the validation split; the test split is never read. The figures are made
as in tools/compare_split_v2.py: count accuracy out of fold, and for each photo the share of seeds that count it right,
YOLOX-L minus r50-v5, with a two-sided 95% t interval clustered by capture session.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from tools import build_notebook as bn
from tools.compare_split_v2 import clustered_interval, read_runs, readable_runs

VARIANTS = {**{k: v for k, v in bn.SPLIT2_VARIANTS.items() if v["source"] == "r50v5"}, **bn.YOLOX_VARIANTS}


def reading(interval: dict) -> str:
    if interval["low"] > 0:
        return "YOLOX-L counts better on these photos: recorded as a candidate, the demo model stays"
    if interval["high"] < 0:
        return "r50-v5 counts better on these photos"
    return "not shown to differ (this does not show that they are equal)"


def compare(runs: dict[str, dict], records: list[dict]) -> dict:
    sessions = [r["session"] for r in records]
    rows, right, baseline = read_runs(runs, records)
    interval = clustered_interval(np.mean(right["yolox-l"], axis=0) - np.mean(right["r50v5"], axis=0), sessions)
    return {"split": "validation, split v2", "photos": len(records), "sessions": len(set(sessions)), "runs": rows,
            "count_accuracy_no_detection_baseline": baseline,
            "mean_count_accuracy": {k: float(np.mean(v)) for k, v in right.items()},
            "comparison": {"difference": "YOLOX-L minus r50-v5", **interval, "reading": reading(interval)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, required=True, help="folder with one sub-folder per variant")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    runs = readable_runs(args.runs, variants=VARIANTS)
    manifest = json.loads((bn.ROOT / "data" / "split_manifest.json").read_text(encoding="utf-8"))
    result = compare(runs, [r for r in manifest["images"] if r["split"] == "val"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
