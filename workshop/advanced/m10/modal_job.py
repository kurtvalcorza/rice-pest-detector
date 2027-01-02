"""Run gpu_job.py on Modal (Module 10): modal run workshop/advanced/m10/modal_job.py"""

import subprocess
from pathlib import Path

import modal

app = modal.App("gpu-job")
image = modal.Image.debian_slim(python_version="3.12").pip_install("uv")
if modal.is_local():
    image = image.add_local_file(Path(__file__).parent / "gpu_job.py", "/root/gpu_job.py")


# timeout: Modal stops the job after 15 minutes. max_containers: never more than one machine.
@app.function(image=image, gpu="T4", timeout=900, max_containers=1)
def train() -> None:
    subprocess.run(["uv", "run", "/root/gpu_job.py"], check=True)


@app.local_entrypoint()
def main() -> None:
    train.remote()
