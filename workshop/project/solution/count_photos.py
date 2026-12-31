"""Count rice pests in a folder of light-trap photos. The rules are in SPEC.md."""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

SIZE = 576
THRESHOLD = 0.48
CHECK_BELOW = 0.63
CROWDED_ABOVE = 30
SPECIES = ("rbb", "rbb", "wsb", "wsb")  # the model's four classes are species by sex
ENDINGS = {".jpg", ".jpeg", ".png"}


def prepare(image: Image.Image) -> np.ndarray:
    upright = ImageOps.exif_transpose(image).convert("RGB")
    resized = upright.resize((SIZE, SIZE), Image.Resampling.BILINEAR)
    pixels = np.asarray(resized, dtype=np.float32) / 255.0
    return pixels.transpose(2, 0, 1)[np.newaxis]


def count(logits: np.ndarray) -> dict:
    """Turn the model's raw scores for one photo, shape (1, 300, 4), into one row of counts."""
    scores = 1.0 / (1.0 + np.exp(-logits[0].astype(np.float64)))
    best = scores.max(axis=1)
    kept = best >= THRESHOLD
    species = [SPECIES[c] for c in scores.argmax(axis=1)[kept]]
    unsure = bool((best[kept] < CHECK_BELOW).any())
    return {"rbb": species.count("rbb"), "wsb": species.count("wsb"),
            "check": "yes" if unsure or len(species) > CROWDED_ABOVE else "no"}


def load_model(path: Path):
    """Return a function from prepared pixels to raw scores."""
    import onnxruntime

    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return lambda pixels: session.run(["logits"], {"pixel_values": pixels})[0]


def find_photos(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ENDINGS)


def count_photos(paths: list[Path], model) -> tuple[list[dict], list[str]]:
    rows, unreadable = [], []
    for path in paths:
        try:
            with Image.open(path) as image:
                pixels = prepare(image)
        except Exception:  # a damaged photo can raise almost anything while it is decoded
            unreadable.append(path.name)
            continue
        rows.append({"file": path.name, **count(model(pixels))})
    return rows, unreadable


def main(argv: list[str] | None = None, load=load_model) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.folder.is_dir() or not args.model.is_file():
        print("The photo folder or the model file does not exist.", file=sys.stderr)
        return 2
    photos = find_photos(args.folder)
    if not photos:
        print(f"No photos in {args.folder}.", file=sys.stderr)
        return 2
    try:
        model = load(args.model)
    except Exception as error:  # onnxruntime has its own error types
        print(f"Could not load the model {args.model}: {error}", file=sys.stderr)
        return 2
    rows, unreadable = count_photos(photos, model)
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, ["file", "rbb", "wsb", "check"])
        writer.writeheader()
        writer.writerows(rows)
    for name in unreadable:
        print(f"Could not open {name}; it was not counted.", file=sys.stderr)
    print(f"Counted {len(rows)} photos; {sum(r['check'] == 'yes' for r in rows)} need a person to check.")
    print("These counts are not validated in the field.")
    return 1 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
