# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numpy==2.3.5", "torch==2.14.1"]
#
# [[tool.uv.index]]
# name = "pytorch-cu126"
# url = "https://download.pytorch.org/whl/cu126"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cu126", marker = "sys_platform == 'linux'" }
# ///
"""A small training job for trying out a GPU service (Module 10). It uses made-up pictures and needs no data or account.

    uv run gpu_job.py --cpu          try it on your own computer first
    uv run gpu_job.py                on a GPU service

It trains a small network to tell horizontal stripes from vertical ones, tests it on new pictures, saves it and prints
one line that starts with RESULT. Without a GPU it stops with an error, so that you do not pay for a GPU and train on
the CPU without noticing. It is not a speed test: it is far too small to compare services with.
"""

import argparse
import json
import platform
import sys
import time
from pathlib import Path

START = time.perf_counter()

import torch  # noqa: E402
from torch import nn  # noqa: E402

SIZE = 64


def pictures(count: int, device: str) -> tuple[torch.Tensor, torch.Tensor]:
    """Noisy pictures of stripes, and a label for each: 0 for horizontal, 1 for vertical."""
    labels = torch.randint(0, 2, (count,), device=device)
    width = torch.randint(4, 12, (count, 1, 1), device=device)
    ramp = torch.arange(SIZE, device=device)
    rows, columns = ramp.view(1, SIZE, 1), ramp.view(1, 1, SIZE)
    position = torch.where(labels.view(-1, 1, 1) == 0, rows, columns)
    stripes = (position // width % 2).float()
    return (stripes + 1.5 * torch.randn(count, SIZE, SIZE, device=device)).unsqueeze(1), labels


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true", help="allow a run without a GPU")
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--out", type=Path, default=Path("outputs"), help="folder for the trained model")
    args = parser.parse_args()

    if not args.cpu and not torch.cuda.is_available():
        print("No GPU found. Check the machine type you asked for. Add --cpu to run without a GPU.")
        return 1
    device = "cpu" if args.cpu else "cuda"
    card = "none (CPU run)" if args.cpu else torch.cuda.get_device_name(0)
    print(f"GPU: {card} | PyTorch {torch.__version__} | Python {platform.python_version()}", flush=True)

    torch.manual_seed(0)
    model = nn.Sequential(
        nn.Conv2d(1, 16, 5, stride=2), nn.ReLU(), nn.Conv2d(16, 32, 5, stride=2), nn.ReLU(),
        nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(32, 2),
    ).to(device)
    optimiser = torch.optim.AdamW(model.parameters(), lr=3e-3)
    training = time.perf_counter()
    for step in range(1, args.steps + 1):
        x, y = pictures(64, device)
        loss = nn.functional.cross_entropy(model(x), y)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        if step == 1 or step % 50 == 0:
            print(f"step {step:4d} of {args.steps} | loss {loss.item():.3f}", flush=True)
    seconds = time.perf_counter() - training

    with torch.no_grad():
        x, y = pictures(1000, device)
        correct = (model(x).argmax(1) == y).float().mean().item()
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), args.out / "model.pt")
    print("RESULT " + json.dumps({
        "gpu": card, "steps": args.steps, "training_seconds": round(seconds, 1),
        "seconds_since_start": round(time.perf_counter() - START, 1), "correct_on_new_pictures": round(correct, 3),
        "saved": (args.out / "model.pt").as_posix()}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
