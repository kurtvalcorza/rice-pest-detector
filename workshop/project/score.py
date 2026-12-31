"""Compare your counts with the labels: the share of photos counted right, beside the score for doing nothing.

    uv run --no-project --python 3.12 python score.py counts.csv truth.csv --pass-mark 0.8

A photo is right when both species are within 10% of the label, or within 1 when the label is under 10.
Exit code 0: the pass mark is met. 1: it is not. 2: the files cannot be compared. Standard library only.
"""

import argparse
import csv
import sys
from pathlib import Path

SPECIES = ("rbb", "wsb")


def read(path: Path) -> dict[str, dict[str, int]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    counts = {row["file"]: {s: int(row[s]) for s in SPECIES} for row in rows}
    if len(counts) != len(rows):
        raise ValueError(f"{path.name} lists a photo twice")
    if any(n < 0 for count in counts.values() for n in count.values()):
        raise ValueError(f"{path.name} has a count below zero")
    return counts


def within(count: int, label: int) -> bool:
    return abs(count - label) <= (1 if label < 10 else 0.10 * label)


def right(count: dict[str, int], label: dict[str, int]) -> bool:
    return all(within(count[s], label[s]) for s in SPECIES)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("counts", type=Path)
    parser.add_argument("truth", type=Path)
    parser.add_argument("--pass-mark", type=float, required=True, help="from your spec, set before the first run")
    args = parser.parse_args()
    if not 0 < args.pass_mark <= 1:
        parser.error("--pass-mark is a share, for example 0.8")
    try:
        counts, truth = read(args.counts), read(args.truth)
        if not truth or counts.keys() != truth.keys():
            odd = sorted(counts.keys() ^ truth.keys())
            raise ValueError(f"the two files must list the same photos; check {', '.join(odd[:5]) or 'truth'}")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Cannot compare: {error}", file=sys.stderr)
        return 2
    wrong = [f for f in sorted(truth) if not right(counts[f], truth[f])]
    nothing = sum(right(dict.fromkeys(SPECIES, 0), label) for label in truth.values())
    total = len(truth)
    good = total - len(wrong)
    for name in wrong:
        print(f"{name}: counted {counts[name]['rbb']} RBB, {counts[name]['wsb']} WSB; "
              f"labelled {truth[name]['rbb']} RBB, {truth[name]['wsb']} WSB")
    met = good / total >= args.pass_mark
    print(f"\nCounted right:       {good} of {total} ({good / total:.1%})")
    print(f"Always answering 0:  {nothing} of {total} ({nothing / total:.1%})")
    print(f"Your pass mark:      {args.pass_mark:.1%}, {'met' if met else 'not met'}")
    print(f"One photo is worth {100 / total:.0f} points here, so do not read much into small differences.")
    return 0 if met else 1


if __name__ == "__main__":
    sys.exit(main())
