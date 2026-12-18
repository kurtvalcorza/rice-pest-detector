"""Check a test evaluation against the committed test-look ledger (data/test_looks.json) before running it.

Computes the evaluation identity (`evaluation_id`: best.pt, split manifest, test annotations, threshold and
evaluator version) and consults the ledger with `check_test_look`. A look already in the ledger prints its row
and exits 0. An unknown look is refused with exit 2: evaluating the test split would spend a new look. With
`--new-look --purpose ... --model ...` it is recorded instead (exit 0). The tool hashes the three files; it reads
no images and evaluates nothing.

Run: python -m tools.test_look --best runs/run-r50v5/best.pt --manifest notebooks/split-v1/data/split_manifest.json
         --annotations <annotations_test.json> --threshold 0.48
"""

import argparse
import json
import sys
from pathlib import Path

from rice_pest_detector.train import check_test_look, evaluation_id

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data" / "test_looks.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--best", type=Path, required=True, help="the checkpoint (best.pt) to be evaluated")
    ap.add_argument("--manifest", type=Path, required=True, help="the split manifest the test split comes from")
    ap.add_argument("--annotations", type=Path, required=True, help="the test split's COCO annotations")
    ap.add_argument("--threshold", type=float, required=True)
    ap.add_argument("--ledger", type=Path, default=LEDGER)
    ap.add_argument("--new-look", action="store_true", help="record an unknown look (the owner's decision)")
    ap.add_argument("--purpose", help="why the new look is spent (required with --new-look)")
    ap.add_argument("--model", help="the model the new look evaluates (required with --new-look)")
    ap.add_argument("--source", default="tools/test_look.py", help="where the new look is recorded from")
    args = ap.parse_args(argv)
    if args.new_look and not (args.purpose and args.model):
        ap.error("--new-look needs --purpose and --model")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    identity = evaluation_id(args.best, manifest, args.annotations, args.threshold)
    try:
        row = check_test_look(args.ledger, identity, new_look=args.new_look, purpose=args.purpose,
                              model=args.model, source=args.source)
    except (RuntimeError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        print(json.dumps(identity, indent=1), file=sys.stderr)
        return 2
    print(json.dumps(row, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
