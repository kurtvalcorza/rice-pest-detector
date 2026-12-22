"""Read this repository's MLOps records for Module 9. Standard library only; reads committed files, writes nothing.

    python workshop/advanced/m9/records.py hash data/split_manifest.json
    python workshop/advanced/m9/records.py straddle data/split_manifest.json
    python workshop/advanced/m9/records.py suspect 1
    python workshop/advanced/m9/records.py looks

`hash` prints a split manifest's content hash by the rule `_sha256_json` in src/rice_pest_detector/train.py uses
(SHA-256 of `json.dumps(manifest, sort_keys=True)`), without importing PyTorch. `straddle` counts the
pairs of photos taken one after another, read from their filenames, that a manifest puts in different splits. `suspect N` prints row N of the
published label-audit list, one field per line. `looks` lists the test-look ledger, data/test_looks.json.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SUSPECTS = ROOT / "docs" / "label-audit" / "suspects-v1-2026-12-18.csv"
LEDGER = ROOT / "data" / "test_looks.json"
CONSECUTIVE = {"camera number": r"img_(\d{1,5})", "19-digit ID": r"(\d{19})"}


def manifest_sha256(path: Path) -> str:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()


def straddle(path: Path) -> list[str]:
    split = {im["family"]: im["split"] for im in json.loads(path.read_text(encoding="utf-8"))["images"]}
    lines, total = [], 0
    for name, pattern in CONSECUTIVE.items():
        shot = {int(m[1]): fam for fam in split if (m := re.fullmatch(pattern, fam))}
        pairs = [(shot[n], shot[n + 1]) for n in sorted(shot) if n + 1 in shot]
        crossing = [(a, b) for a, b in pairs if split[a] != split[b]]
        total += len(crossing)
        lines.append(f"{name}: {len(crossing)} of {len(pairs)} consecutive pairs are in different splits")
        if crossing:
            a, b = crossing[0]
            lines.append(f"   first: {a} ({split[a]}), {b} ({split[b]})")
    return [*lines, f"total: {total}"]


def suspect(rank: int, path: Path = SUSPECTS) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["rank"] == str(rank):
                return row
    raise SystemExit(f"no row with rank {rank} in {path.name}")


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
    sub.add_parser("looks", help="the test-look ledger")
    args = ap.parse_args(argv)
    if args.command == "hash":
        print(manifest_sha256(args.manifest))
    elif args.command == "straddle":
        print("\n".join(straddle(args.manifest)))
    elif args.command == "suspect":
        for key, value in suspect(args.rank).items():
            print(f"{key}: {value}")
    else:
        print("\n".join(looks()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
