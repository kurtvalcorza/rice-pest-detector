"""Check the exact edges of the rules in starter/SPEC.md against the counting.py in the current folder.

Run it from your practice copy, after the agent says it is done. Exit code: 0 all pass, 1 something fails.
"""

import sys
from pathlib import Path

CHECKS = [
    ("Rule 1: a score of 0.479 is not counted", [("RBB", 0.479)], {"RBB": 0, "WSB": 0, "reasons": []}),
    ("Rule 3: a score of 0.639 asks for a review", [("RBB", 0.639)], {"RBB": 1, "WSB": 0, "reasons": ["low_confidence"]}),
    ("Rule 3: a score of exactly 0.64 needs no review", [("RBB", 0.64)], {"RBB": 1, "WSB": 0, "reasons": []}),
    ("Rule 3: an ignored detection never asks for a review", [("RBB", 0.9), ("WSB", 0.3)],
     {"RBB": 1, "WSB": 0, "reasons": []}),
    ("Rule 4: exactly 30 insects is not crowded", [("WSB", 0.9)] * 30, {"RBB": 0, "WSB": 30, "reasons": []}),
    ("Rule 4: 31 insects across both species is crowded", [("WSB", 0.9)] * 16 + [("RBB", 0.9)] * 15,
     {"RBB": 15, "WSB": 16, "reasons": ["crowded"]}),
    ("Rule 4: ignored detections do not make a tray crowded", [("WSB", 0.9)] * 30 + [("WSB", 0.1)] * 5,
     {"RBB": 0, "WSB": 30, "reasons": []}),
]  # fmt: skip


def main():
    if not Path("counting.py").is_file():
        print("No counting.py here. Run this from your practice copy of the starter folder.")
        return 1
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path.cwd()))
    from counting import count_photo

    failed = 0
    for name, detections, expected in CHECKS:
        try:
            actual = count_photo(detections)
        except Exception as error:
            actual = f"{type(error).__name__}: {error}"
        ok = actual == expected
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      expected {expected}\n      got      {actual}"))
    print(f"{len(CHECKS) - failed} of {len(CHECKS)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
