"""Checks on the job files of Module 10 that need no account: they parse, have a time limit and fetch a file that exists."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
M10 = ROOT / "workshop" / "advanced" / "m10"
PAGE = ROOT / "docs" / "workshop-advanced" / "module-10-compute.md"
RAW = "https://raw.githubusercontent.com/kurtvalcorza/rice-pest-detector/main/"


def _text(path):
    return path.read_text(encoding="utf-8")


def test_every_address_of_this_repository_names_a_file_that_exists():
    named = [path for source in (PAGE, *M10.iterdir()) if source.is_file()
             for path in re.findall(re.escape(RAW) + r"([\w./-]+)", _text(source))]
    assert named
    assert [path for path in named if not (ROOT / path).is_file()] == []


def test_every_job_file_has_a_time_limit():
    assert json.loads(_text(M10 / "sagemaker-job.json"))["StoppingCondition"]["MaxRuntimeInSeconds"] <= 1800
    for name, pattern in {"azure-job.yml": r"^  timeout: (\d+)", "vertex-job.yaml": r"^  timeout: (\d+)s",
                          "modal_job.py": r"timeout=(\d+)"}.items():
        found = re.search(pattern, _text(M10 / name), flags=re.MULTILINE)
        assert found and int(found[1]) <= 1800, name


def test_the_kaggle_run_is_private_and_runs_the_job_file():
    settings = json.loads(_text(M10 / "kernel-metadata.json"))
    assert settings["is_private"] is True
    assert (M10 / settings["code_file"]).is_file()


def test_the_job_file_pins_its_packages():
    found = re.search(r'^# dependencies = (\[.*\])$', _text(M10 / "gpu_job.py"), flags=re.MULTILINE)
    assert found and all("==" in package for package in json.loads(found[1]))
