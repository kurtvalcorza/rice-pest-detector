#!/usr/bin/env python3
"""Write a tiny synthetic image dataset for an ML pipeline smoke test. Standard library only.

Every image is a small valid PNG (8-bit RGB, written with zlib + struct). Each class has its own base
colour, so a model can separate the classes after one short epoch. Each image adds its own coarse
pattern and fine noise, so no two images are near-duplicates (perceptual-hash dedup keeps every group).
The output is byte-identical for the same arguments and seed.

The dataset root gets a `SYNTHETIC` marker file. A project's smoke test should refuse a dataset root
without it: CI only ever sees synthetic data.

Example (a classifier's folder layout, plus negatives and a capture.csv):

    python make_synthetic.py --out /tmp/raw --classes classA,classB --groups 4 --images 2 \
        --size 96 --seed 7 --negative-sources 2 --negative-images 2 --capture-devices camA,camB

Copy this file into a project (for example `tools/ci/make_synthetic.py`); keep GENERATOR_VERSION so a
copy can be compared with the skill's version.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
import sys
import zlib
from pathlib import Path

GENERATOR_VERSION = "1"
MARKER = "SYNTHETIC"
DEFAULT_LAYOUT = "in_distribution/{cls}/specimen_{group:03d}/img_{image:02d}.png"
NEGATIVE_LAYOUT = "negative/source_{group:02d}/neg_{image:02d}.png"

# Base colours far apart in RGB; classes beyond the list get evenly spaced hues.
PALETTE = [
    (200, 40, 40), (40, 180, 40), (40, 60, 210), (210, 190, 40),
    (180, 40, 190), (40, 190, 190), (230, 130, 30), (120, 120, 120),
]
COARSE = 8        # coarse pattern grid (cells per side)
COARSE_AMP = 24   # +/- amplitude of the per-image coarse pattern
FINE_AMP = 6      # +/- amplitude of per-pixel noise


def class_colour(index: int) -> tuple[int, int, int]:
    if index < len(PALETTE):
        return PALETTE[index]
    import colorsys

    hue = ((index - len(PALETTE)) * 0.618033988749895) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.8, 0.8)
    return (round(r * 255), round(g * 255), round(b * 255))


def _clamp(v: int) -> int:
    return 0 if v < 0 else 255 if v > 255 else v


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rows: list[bytes]) -> bytes:
    """A PNG of 8-bit RGB rows (each `width * 3` bytes), filter type 0 on every row."""
    if len(rows) != height or any(len(r) != width * 3 for r in rows):
        raise ValueError("rows do not match width x height x 3")
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def render(width: int, height: int, base: tuple[int, int, int], rng: random.Random) -> bytes:
    coarse = [[tuple(rng.randint(-COARSE_AMP, COARSE_AMP) for _ in range(3)) for _ in range(COARSE)]
              for _ in range(COARSE)]
    rows = []
    for y in range(height):
        cy = y * COARSE // height
        row = bytearray()
        for x in range(width):
            cx = x * COARSE // width
            off = coarse[cy][cx]
            for ch in range(3):
                row.append(_clamp(base[ch] + off[ch] + rng.randint(-FINE_AMP, FINE_AMP)))
        rows.append(bytes(row))
    return encode_png(width, height, rows)


def parse_size(text: str) -> tuple[int, int]:
    parts = text.lower().split("x")
    if len(parts) == 1:
        parts = parts * 2
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"size must be N or WxH, got {text!r}")
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"size must be N or WxH, got {text!r}") from exc
    if not (8 <= w <= 1024 and 8 <= h <= 1024):
        raise argparse.ArgumentTypeError("each side must be between 8 and 1024 pixels")
    return w, h


def class_names(text: str) -> list[str]:
    if text.isdigit():
        n = int(text)
        names = [f"class_{i:02d}" for i in range(n)]
    else:
        names = [s.strip() for s in text.split(",")]
    if not names or any(not n or "/" in n or "\\" in n or n in (".", "..") for n in names):
        raise argparse.ArgumentTypeError(f"bad class list {text!r}")
    if len(set(names)) != len(names) or len(names) < 2:
        raise argparse.ArgumentTypeError("need at least 2 distinct class names")
    return names


def _relpath(layout: str, **fields) -> str:
    rel = layout.format(**fields).replace("\\", "/")
    parts = rel.split("/")
    if rel.startswith("/") or ":" in parts[0] or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"layout gives an unsafe path: {rel!r}")
    return rel


def _rng(seed: int, *key: object) -> random.Random:
    # A str seed is hashed with SHA-512 by `random`, so this is stable across runs and platforms
    return random.Random(":".join(str(k) for k in (seed, *key)))


def generate(out: Path, classes: list[str], groups: int, images: int, size: tuple[int, int], seed: int,
             layout: str = DEFAULT_LAYOUT, negative_sources: int = 0, negative_images: int = 0,
             capture_devices: list[str] | None = None) -> dict:
    """Write the dataset under `out` (which must be absent or empty); return a summary."""
    for field in ("{cls", "{group", "{image"):
        if field not in layout:
            raise ValueError(f"layout must use {field}}}")
    if not layout.lower().endswith(".png"):
        raise ValueError("layout must end in .png")
    if groups < 1 or images < 1:
        raise ValueError("groups and images must be >= 1")
    if (negative_sources > 0) != (negative_images > 0):
        raise ValueError("give both --negative-sources and --negative-images, or neither")
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; the generator only writes into an empty folder")
    w, h = size
    planned: list[tuple[str, tuple[int, int, int], random.Random, str | None]] = []
    for c, cls in enumerate(classes):
        for g in range(groups):
            device = capture_devices[g % len(capture_devices)] if capture_devices else None
            for i in range(images):
                rel = _relpath(layout, cls=cls, group=g, image=i)
                planned.append((rel, class_colour(c), _rng(seed, "id", c, g, i), device))
    for g in range(negative_sources):
        for i in range(negative_images):
            planned.append((_relpath(NEGATIVE_LAYOUT, group=g, image=i), (128, 128, 128),
                            _rng(seed, "neg", g, i), None))
    rels = [p[0] for p in planned]
    if len(set(rels)) != len(rels):
        raise ValueError("layout maps two images to one path; it must use every field")

    out.mkdir(parents=True, exist_ok=True)
    for rel, base, rng, _ in planned:
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render(w, h, base, rng))
    if capture_devices:
        lines = ["relative_path,device"] + [f"{rel},{dev}" for rel, _, _, dev in planned if dev is not None]
        (out / "capture.csv").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    (out / MARKER).write_bytes(
        f"synthetic dataset, make_synthetic.py v{GENERATOR_VERSION}, seed {seed}\n".encode())
    return {"root": str(out), "generator_version": GENERATOR_VERSION, "seed": seed, "classes": classes,
            "images": len(planned), "width": w, "height": h, "tree_sha256": tree_digest(out)}


def tree_digest(root: Path) -> str:
    """SHA-256 over every file's relative path and bytes, in sorted order."""
    root = Path(root)
    h = hashlib.sha256()
    for p in sorted(q for q in root.rglob("*") if q.is_file()):
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True, help="dataset root; must be absent or empty")
    ap.add_argument("--classes", type=class_names, default=class_names("2"),
                    help="a count (class_00, class_01, ...) or comma-separated names")
    ap.add_argument("--groups", type=int, default=3, help="groups (specimens) per class")
    ap.add_argument("--images", type=int, default=2, help="images per group")
    ap.add_argument("--size", type=parse_size, default=(32, 32), help="N or WxH pixels")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--layout", default=DEFAULT_LAYOUT,
                    help="relative path template with {cls}, {group} and {image}; default: %(default)s")
    ap.add_argument("--negative-sources", type=int, default=0, help="non-class source folders (grey images)")
    ap.add_argument("--negative-images", type=int, default=0, help="images per negative source")
    ap.add_argument("--capture-devices", default=None,
                    help="comma-separated devices; writes capture.csv, one device per group, round-robin")
    args = ap.parse_args(argv)
    devices = [d.strip() for d in args.capture_devices.split(",") if d.strip()] if args.capture_devices else None
    try:
        summary = generate(args.out, args.classes, args.groups, args.images, args.size, args.seed,
                           args.layout, args.negative_sources, args.negative_images, devices)
    except (ValueError, FileExistsError) as exc:
        print(f"make_synthetic: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
