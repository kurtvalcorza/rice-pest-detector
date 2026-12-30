"""Read this repository's MLOps records for Module 9. Standard library only; reads committed files, writes nothing.

    python workshop/advanced/m9/records.py hash data/split_manifest.json
    python workshop/advanced/m9/records.py straddle data/split_manifest.json
    python workshop/advanced/m9/records.py suspect 1
    python workshop/advanced/m9/records.py seeds
    python workshop/advanced/m9/records.py looks

`hash` prints a split manifest's content hash by the rule `_sha256_json` in src/rice_pest_detector/train.py uses
(SHA-256 of `json.dumps(manifest, sort_keys=True)`), without importing PyTorch. `straddle` counts the pairs
of photos taken one after another, read from their filenames, that a manifest puts in different splits.
`suspect N` prints row N of the published label-audit list, one field per line. `seeds` compares two models' validation
count accuracy over the training seeds they share. `looks` lists the test-look ledger, data/test_looks.json.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime
from itertools import pairwise
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[3]
SUSPECTS = ROOT / "docs" / "label-audit" / "suspects-v1-2026-12-18.csv"
LEDGER = ROOT / "data" / "test_looks.json"
KAGGLE_RUNS = ROOT / "docs" / "kaggle-runs"
# The published editions' training seed (docs/evaluation-record.md, "Repeated-seed runs").
EDITION_SEED = 20261013
# Two-sided 95% critical values of Student's t, by degrees of freedom (pairs - 1).
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}
# Neighbouring photos: the next number, or at most 60 seconds later (the rule in rice_pest_detector/sessions.py).
MAX_GAP = {"camera number": 1, "19-digit ID": 1, "timestamp": 60}


def manifest_sha256(path: Path) -> str:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()


def _shot(family: str) -> tuple[str, int] | None:
    """The series a filename belongs to and its place in it, or None when the name carries no order."""
    if m := re.fullmatch(r"img_(\d{1,5})", family):
        return "camera number", int(m[1])
    if m := re.fullmatch(r"\d{19}", family):
        return "19-digit ID", int(m[0])
    if m := re.fullmatch(r"(?:img_)?(\d{8}_\d{6})(?:_burst\d+(?:_cover)?)?", family):
        try:
            taken = datetime.strptime(m[1], "%Y%m%d_%H%M%S")
        except ValueError:  # shaped like a timestamp but not a date
            return None
        return "timestamp", int((taken - datetime(1970, 1, 1)).total_seconds())
    return None


def straddle(path: Path) -> list[str]:
    try:
        images = json.loads(path.read_text(encoding="utf-8"))["images"]
        split = {im["family"]: im["split"] for im in images}
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise SystemExit(f"{path} is not a split manifest this can read ({type(err).__name__})") from None
    lines, crossed, counted = [], 0, 0
    for series, gap in MAX_GAP.items():
        shots = sorted((shot[1], fam) for fam in split if (shot := _shot(fam)) and shot[0] == series)
        pairs = [(a, b) for (at, a), (then, b) in pairwise(shots) if then - at <= gap]
        crossing = [(a, b) for a, b in pairs if split[a] != split[b]]
        crossed, counted = crossed + len(crossing), counted + len(pairs)
        lines.append(f"{series}: {len(crossing)} of {len(pairs)} neighbouring pairs are in different splits")
        if crossing:
            a, b = crossing[0]
            lines.append(f"   first: {a} ({split[a]}), {b} ({split[b]})")
    return [*lines, f"total: {crossed} of {counted}"]


def suspect(rank: int, path: Path = SUSPECTS) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["rank"] == str(rank):
                return row
    raise SystemExit(f"no row with rank {rank} in {path.name}")


def count_accuracy(model: str, runs: Path = KAGGLE_RUNS) -> dict[int, float]:
    """Validation count accuracy by training seed, from the committed records of the Kaggle runs."""
    editions = sorted((runs / model).glob(f"{model}-v*-verification.json"))
    if len(editions) != 1:
        raise SystemExit(
            f"expected one {model}-v*-verification.json in {runs / model}, found {len(editions)}"
        )
    rows = json.loads(editions[0].read_text(encoding="utf-8"))["comparisons"]
    found = {EDITION_SEED: next(row["kaggle"] for row in rows if row["metric"] == "count_accuracy")}
    for path in sorted((runs / "seed-runs").glob(f"{model}-seed*-verification.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        found[record["seed"]] = record["validation"]["count_accuracy"]
    return found


def half_width(differences: list[float], pairs: int | None = None) -> float:
    """Half the 95% paired t interval on the mean; `pairs` asks for another number of pairs with the same spread."""
    pairs = len(differences) if pairs is None else pairs
    if len(differences) < 2 or pairs - 1 not in T95:
        raise ValueError(
            f"an interval needs 2 to {max(T95) + 1} pairs, got {len(differences)} differences for {pairs}"
        )
    return T95[pairs - 1] * stdev(differences) / sqrt(pairs)


def seeds(runs: Path = KAGGLE_RUNS) -> list[str]:
    a, b = count_accuracy("r50v5", runs), count_accuracy("rfdetr-m", runs)
    shared = sorted(a.keys() & b.keys())
    if len(shared) < 2:
        raise SystemExit(f"the two models share {len(shared)} training seeds; at least 2 are needed")
    differences = [a[seed] - b[seed] for seed in shared]
    middle, half = mean(differences), half_width(differences)
    interval = f"{middle - half:+.3f} to {middle + half:+.3f}"
    return [
        "validation count accuracy, one pair per training seed",
        *(
            f"seed {seed}: r50-v5 {a[seed]:.3f}, RF-DETR-M {b[seed]:.3f}, difference {a[seed] - b[seed]:+.3f}"
            for seed in shared
        ),
        f"mean difference {middle:+.3f}, 95% interval {interval} ({len(shared)} pairs)",
        *(f"with {n} pairs and the same spread: mean +/- {half_width(differences, n):.3f}" for n in (6, 10)),
    ]


def looks(path: Path = LEDGER) -> list[str]:
    ledger = json.loads(path.read_text(encoding="utf-8"))
    lines = [f"split manifest {ledger['split_manifest_sha256'][:8]}..., {len(ledger['looks'])} looks"]
    for i, look in enumerate(ledger["looks"], 1):
        bound = "bound to its files" if look["evaluation_id"] else "no recorded identity"
        lines.append(f"{i}. {look['date']}  {look['model']}  ({bound})")
        lines.append(f"   {look['purpose']}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("hash", help="content hash of a split manifest").add_argument("manifest", type=Path)
    sub.add_parser("straddle", help="consecutive photos in different splits").add_argument(
        "manifest", type=Path
    )
    sub.add_parser("suspect", help="one row of the label-audit list").add_argument("rank", type=int)
    sub.add_parser("seeds", help="two models compared over their shared training seeds")
    sub.add_parser("looks", help="the test-look ledger")
    args = ap.parse_args(argv)
    if args.command == "hash":
        print(manifest_sha256(args.manifest))
    elif args.command == "straddle":
        print("\n".join(straddle(args.manifest)))
    elif args.command == "suspect":
        for key, value in suspect(args.rank).items():
            print(f"{key}: {value}")
    elif args.command == "seeds":
        print("\n".join(seeds()))
    else:
        print("\n".join(looks()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
