"""A tiny synthetic detection dataset in the Zenodo archive's layout, for the CPU smoke test.

The images are noise patterns with one coloured box each, not insects. They exist only to drive the
pipeline (manifest.prepare, train.fit, tools/export_onnx, parity) on a CI runner, and say nothing about
how a model does on real light-trap photos. The dataset root carries a SYNTHETIC marker file, and the
smoke test refuses any root without it, so real data cannot be swapped in by accident.

The output is the same, byte for byte, for the same seed. Each image has its own coarse noise pattern, so
its dHash is far from every other image's (dedup keeps every family at DEDUP_MAX_DISTANCE = 1), and the
filename stems (`synth_c0_n00`) carry no capture order, so sessions.py leaves each family on its own.
"""

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from rice_pest_detector import CLASS_NAMES

MARKER = "SYNTHETIC"

# One colour per class, so the boxes differ by class as well as by position.
_COLOURS: tuple[tuple[int, int, int], ...] = ((220, 40, 40), (40, 200, 40), (40, 40, 220), (220, 200, 40))


def make_dataset(root: Path, seed: int, per_class: int = 4, size: int = 64,
                 box: tuple[float, float] = (0.2, 0.4)) -> Path:
    """Write `per_class` images per class, with YOLO labels, under root/02_detection_dataset/train/.

    `box` bounds each box side as a fraction of the image side. Larger boxes are easier to find at IoU 0.5,
    which lets the smoke test's tiny model show it learned in a short CPU run.

    Filenames follow the Roboflow export pattern that families.py reads: `<stem>_png.rf.<hex>.png`, where
    the hex part is taken from the image's pixels, as Roboflow's is.
    """
    rng = np.random.default_rng(seed)
    root = Path(root)
    images = root / "02_detection_dataset" / "train" / "images"
    labels = images.parent / "labels"
    images.mkdir(parents=True, exist_ok=True)
    labels.mkdir(parents=True, exist_ok=True)
    (root / MARKER).write_text("Synthetic data from tests/synthetic_detection.py. Not real images.\n",
                               encoding="utf-8", newline="\n")
    for class_id in range(len(CLASS_NAMES)):
        for n in range(per_class):
            coarse = rng.integers(0, 256, (8, 8), dtype=np.uint8)
            grey = np.asarray(Image.fromarray(coarse, "L").resize((size, size), Image.Resampling.NEAREST))
            pixels = np.repeat(grey[..., None], 3, axis=2)
            w, h = (float(v) for v in rng.uniform(box[0], box[1], 2))
            cx, cy = float(rng.uniform(w / 2, 1 - w / 2)), float(rng.uniform(h / 2, 1 - h / 2))
            x0, x1 = round((cx - w / 2) * size), round((cx + w / 2) * size)
            y0, y1 = round((cy - h / 2) * size), round((cy + h / 2) * size)
            pixels[y0:y1, x0:x1] = _COLOURS[class_id]
            image = Image.fromarray(pixels, "RGB")
            name = f"synth_c{class_id}_n{n:02d}_png.rf.{hashlib.sha256(image.tobytes()).hexdigest()[:12]}"
            image.save(images / f"{name}.png")
            (labels / f"{name}.txt").write_text(f"{class_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}\n",
                                                encoding="utf-8", newline="\n")
    return root
