"""Re-measure a shipped ONNX file for its release record: export parity against the PyTorch checkpoint and the
CPU latency per photo, on validation photos only, written to one JSON file.

Parity is `tools/export_onnx.parity()` on photos prepared with `rice_pest_detector.infer.preprocess` at the
model's input size (specs/001-model-training/quickstart.md). Latency is the end-to-end time per photo on ONNX
Runtime's CPUExecutionProvider: open and decode the photo, preprocess, `session.run`, postprocess. The session
is created before timing, one warm-up photo is run and dropped, then each photo is timed once; the median is
over the photos. Photos are taken from the split manifest and refused unless their split is "val" and their
bytes match the manifest's sha256, so a test photo is never opened.

Run (one model at a time):
  python -m tools.measure_release --checkpoint runs/run-r50v5/best.pt --onnx releases/r50-v5/rice-pest-r50-v5.onnx \
      --base-model PekingU/rtdetr_r50vd --revision df939e6... --size 640 --threshold 0.48 \
      --photos-from runs/run-r50v5/parity_val10_t048.json --manifest notebooks/split-v1/data/split_manifest.json \
      --image-root <folder holding 02_detection_dataset/...> --out runs/run-r50v5/parity_latency_val10_t048_DATE.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from rice_pest_detector.infer import postprocess, preprocess

VALIDATION = "val"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validation_photos(manifest: dict, image_root: Path, names: list[str]) -> list[Path]:
    """Paths of the named photos, refused unless the manifest puts each in the validation split.

    The split is checked from the manifest before any file is opened, so a test photo is never read; then each
    file's bytes must match the manifest's sha256."""
    by_name = {r["file"]: r for r in manifest["images"]}
    paths = []
    for name in names:
        record = by_name.get(name)
        if record is None:
            raise ValueError(f"{name}: not in the split manifest")
        if record.get("split") != VALIDATION:
            raise ValueError(f"{name}: split is {record.get('split')!r}, not {VALIDATION!r}; refused")
        paths.append(Path(image_root) / record["relative_path"])
    for name, path in zip(names, paths, strict=True):
        if sha256_file(path) != by_name[name]["sha256"]:
            raise ValueError(f"{name}: bytes do not match the manifest's sha256")
    return paths


def load_inputs(paths: list[Path], size: int) -> list[np.ndarray]:
    out = []
    for path in paths:
        with Image.open(path) as img:
            out.append(preprocess(img, size))
    return out


def graph_precision(onnx_path: Path) -> str:
    """fp32, fp16 or bf16 from the floating-point initializers the graph holds; mixed when more than one."""
    import onnx

    names = {onnx.TensorProto.FLOAT: "fp32", onnx.TensorProto.FLOAT16: "fp16", onnx.TensorProto.BFLOAT16: "bf16",
             onnx.TensorProto.DOUBLE: "fp64"}
    model = onnx.load(str(onnx_path), load_external_data=False)
    found = sorted({names[t.data_type] for t in model.graph.initializer if t.data_type in names})
    if not found:
        return "unknown"
    return found[0] if len(found) == 1 else "mixed: " + ", ".join(found)


def cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(errors="replace").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def latency(onnx_path: Path, paths: list[Path], size: int, threshold: float, intra_op_threads: int = 0,
            warmup: int = 1) -> dict:
    """Seconds per photo, end to end: open + preprocess + session.run + postprocess. Warm-up photos are dropped."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = intra_op_threads
    session = ort.InferenceSession(str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"])

    def one(path: Path) -> float:
        start = time.perf_counter()
        with Image.open(path) as img:
            width, height = ImageOps.exif_transpose(img).size
            x = preprocess(img, size)
        logits, boxes = session.run(["logits", "pred_boxes"], {"pixel_values": x})
        postprocess(logits, boxes, width, height, threshold)
        return time.perf_counter() - start

    for path in paths[:warmup]:
        one(path)
    seconds = [one(path) for path in paths]
    return {"method": "end to end per photo: open + preprocess + session.run + postprocess; session created "
                      f"before timing; {warmup} warm-up photo(s) dropped; each photo timed once",
            "provider": "CPUExecutionProvider", "intra_op_num_threads": intra_op_threads,
            "warmup_photos": warmup, "seconds": seconds, "median_seconds": statistics.median(seconds)}


def environment(intra_op_threads: int) -> dict:
    return {"runtime": f"onnxruntime {ort.__version__}", "device": f"{cpu_name()} (CPU)",
            "logical_cpus": os.cpu_count(),
            "threads": ("onnxruntime default (intra_op_num_threads 0)" if intra_op_threads == 0
                        else f"intra_op_num_threads {intra_op_threads}"),
            "os": platform.platform(), "python": platform.python_version()}


def git_commit(cwd: Path) -> str | None:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=cwd,
                               capture_output=True, text=True, check=True).stdout.strip()
        return sha + ("+uncommitted" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def measure(model, onnx_path: Path, paths: list[Path], size: int, threshold: float,
            also_thresholds: tuple[float, ...] = (), intra_op_threads: int = 0) -> dict:
    """Parity at `threshold` (and any `also_thresholds`) and latency for one model; no file is written."""
    from tools.export_onnx import parity

    images = load_inputs(paths, size)
    report = parity(model, onnx_path, images, threshold=threshold, width=size, height=size)
    others = [parity(model, onnx_path, images, threshold=t, width=size, height=size) for t in also_thresholds]
    data = Path(onnx_path).read_bytes()
    record = {"images": [p.name for p in paths], "threshold": threshold, "input_size": size,
              "parity": report, "latency": latency(onnx_path, paths, size, threshold, intra_op_threads),
              "onnx_sha256": hashlib.sha256(data).hexdigest(), "onnx_bytes": len(data),
              "precision": graph_precision(onnx_path), **environment(intra_op_threads)}
    record["parity"]["unmatched_detections"] = unmatched(report)
    for other in others:
        other["unmatched_detections"] = unmatched(other)
    if others:
        record["parity_at_other_thresholds"] = others
    return record


def unmatched(report: dict) -> int | None:
    """0 when every photo paired all its kept detections; None (not counted) when a photo did not pair."""
    return None if any(f["reason"].startswith("kept") for f in report["failures"]) else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--onnx", type=Path, required=True)
    ap.add_argument("--base-model", required=True)
    ap.add_argument("--revision", required=True)
    ap.add_argument("--size", type=int, required=True, help="square input size the model was trained at")
    ap.add_argument("--threshold", type=float, required=True)
    ap.add_argument("--also-threshold", type=float, action="append", default=[])
    ap.add_argument("--photos-from", type=Path, required=True, help="earlier parity JSON whose 'files' to reuse")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--image-root", type=Path, required=True)
    ap.add_argument("--checkpoint-label", required=True, help="how the record names the checkpoint")
    ap.add_argument("--threads", type=int, default=0, help="intra_op_num_threads; 0 = onnxruntime default")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    from tools.export_onnx import load_trained

    names = json.loads(args.photos_from.read_text(encoding="utf-8"))["files"]
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    paths = validation_photos(manifest, args.image_root, names)
    model, meta = load_trained(args.checkpoint, args.base_model, args.revision)
    record = measure(model, args.onnx, paths, args.size, args.threshold, tuple(args.also_threshold), args.threads)
    record = {"measured_on": dt.date.today().isoformat(),
              "code_commit": git_commit(Path(__file__).resolve().parents[1]),
              "checkpoint": args.checkpoint_label, "checkpoint_sha256": sha256_file(args.checkpoint),
              "checkpoint_epoch": meta.get("epoch"), "base_model": args.base_model, "revision": args.revision,
              "photos_from": args.photos_from.as_posix(), "split": VALIDATION, **record}
    args.out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    p, lat = record["parity"], record["latency"]
    print(f"parity: {p['detections_compared']} compared, max score diff {p['max_score_diff']:.3e}, "
          f"min IoU {p['min_box_iou']:.6f}, {len(p['failures'])} failure(s)")
    print(f"latency: median {lat['median_seconds']:.3f} s over {len(lat['seconds'])} photos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
