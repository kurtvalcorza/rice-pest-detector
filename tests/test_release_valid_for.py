"""The `valid_for` statements in releases/*/release.json, recomputed from the committed records they restate."""

import json
import re
from pathlib import Path

import pytest

from rice_pest_detector.sessions import group_sessions

ROOT = Path(__file__).resolve().parents[1]
RUNS = {"r50-v5": "run-r50v5", "rf-detr-m": "run-rfdetr-m", "d-fine-l": "run-dfine-l"}


def _json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def images() -> list[dict]:
    return _json("notebooks/split-v1/data/split_manifest.json")["images"]


def _only(entries: list[str], needle: str) -> str:
    found = [e for e in entries if needle in e]
    assert len(found) == 1, f"expected one entry with {needle!r}, found {found}"
    return found[0]


def test_every_release_is_covered():
    assert {p.parent.name for p in (ROOT / "releases").glob("*/release.json")} == set(RUNS)


@pytest.mark.parametrize("name", RUNS)
def test_tested_on_matches_the_split_the_figures_were_read_on(name, images):
    record = _json(f"releases/{name}/release.json")
    tested = record["valid_for"]["tested_on"]
    test = [i for i in images if i["split"] == "test"]
    train = {i["family"] for i in images if i["split"] == "train"}

    assert len({i["family"] for i in test}) == len(test)
    assert f"{len(test)} photos of split v1, one per photo family" in _only(tested, "Test figures")

    session_of = {f: s for s in group_sessions(sorted({i["family"] for i in images})) for f in s}
    shared = sum(bool(session_of[i["family"]] & train) for i in test)
    assert f"{shared} of the {len(test)} test photos share a session" in _only(tested, "Capture sessions")
    unseen = _only(record["valid_for"]["not_tested"], "not seen in training")
    assert f"beyond the {len(test) - shared} such photos" in unseen

    boxes = [len(i["boxes"]) for i in test]
    assert f"{min(boxes)} to {max(boxes)} insects per photo" in _only(tested, "insects per photo")
    assert {(i["width"], i["height"]) for i in images} == {(640, 640)}
    assert all(i["boxes"] for i in images), "the records say every photo has a labelled insect"


@pytest.mark.parametrize("name", RUNS)
def test_threshold_runtime_and_input_size_match_the_run_records(name):
    record = _json(f"releases/{name}/release.json")
    scope = record["valid_for"]
    metrics = _json(f"runs/{RUNS[name]}/test_metrics.json")
    parity = _json(f"runs/{RUNS[name]}/parity_latency_val10_t048_2026-12-20.json")

    assert metrics["threshold"] == record["calibration"]["threshold"]
    said = _only(scope["tested_on"], "Test figures")
    assert re.search(r"at threshold ([0-9.]+)$", said)[1] == str(metrics["threshold"])
    assert f"threshold ({metrics['threshold']})" in _only(scope["ends_when"], "counting threshold")

    said = _only(scope["tested_on"], "Export parity")
    assert f"{len(parity['images'])} validation photos" in said and parity["runtime"] in said
    assert parity["onnx_sha256"] == record["weights"][0]["sha256"], "parity must be on the shipped file"

    size = parity["input_size"]
    assert (f"to {size}x{size} for this model" in _only(scope["tested_on"], "stretched")) == (size != 640)


@pytest.mark.parametrize("name", RUNS)
def test_a_calibration_fitted_on_another_file_is_listed_as_not_tested(name):
    record = _json(f"releases/{name}/release.json")
    fitted_elsewhere = record["calibration"]["checkpoint_sha256"] != record["weights"][0]["sha256"]
    said = [e for e in record["valid_for"]["not_tested"] if e.startswith("Calibration of the shipped")]
    assert bool(said) == fitted_elsewhere


@pytest.mark.parametrize("name", RUNS)
def test_field_phone_photos_are_intended_and_not_tested(name):
    # Owner decision 2026-12-22 (docs/decisions.md). No field-validation result may exist while they are listed.
    record = _json(f"releases/{name}/release.json")
    assert _only(record["valid_for"]["not_tested"], "taken in the field")
    assert not [e for e in record["valid_for"]["ends_when"] if "taken in the field" in e]
    assert "field-validation" not in {r["gate"] for r in record["gate_results"]}
    for page in ("README.md", f"docs/model-cards/{name}.md"):
        text = (ROOT / page).read_text(encoding="utf-8")
        assert "Phone photos of light-trap trays taken in the field are an intended input" in text, page
    requirements = (ROOT / "docs/requirements.md").read_text(encoding="utf-8")
    assert "including phone photos taken in the field" in requirements
