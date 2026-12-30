"""The model-training deck quotes the project's records. These tests read the records and look for the same figures."""

import html
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK = ROOT / "docs" / "presentations" / "model-training.html"
STAGES = 11


def _slides() -> dict[str, str]:
    """Each slide's visible text, without its speaker notes, by the slide's label."""
    text = DECK.read_text(encoding="utf-8")
    found = {}
    for label, body in re.findall(
        r'<section class="slide[^"]*" aria-label="([^"]+)">(.*?)</section>', text, re.DOTALL
    ):
        body = re.sub(r'<aside class="notes">.*?</aside>', "", body, flags=re.DOTALL)
        assert label not in found, f"two slides are labelled {label}"
        found[label] = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())
    return found


def _records():
    spec = importlib.util.spec_from_file_location(
        "m9_records", ROOT / "workshop" / "advanced" / "m9" / "records.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_slides_are_numbered_in_order_and_every_slide_has_notes():
    text = DECK.read_text(encoding="utf-8")
    numbers = re.findall(r'<div class="bottom-bar"><span>[^<]*</span><span>(\d+)</span>', text)
    assert numbers == [f"{n:02d}" for n in range(1, len(_slides()) + 1)]
    assert text.count('<aside class="notes">') == len(numbers)


def test_the_map_names_every_stage_of_the_lifecycle():
    page = _slides()["The lifecycle map"]
    assert all(re.search(rf"\b{n} [A-Z]", page) for n in range(STAGES))
    assert "Model choice" in page and "Field trial" in page


def test_the_split_slides_match_the_manifests():
    records = _records()
    slides = _slides()
    v1 = records.straddle(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")
    v2 = records.straddle(ROOT / "data" / "split_manifest.json")
    split_apart, pairs = re.fullmatch(r"total: (\d+) of (\d+)", v1[-1]).groups()
    assert v2[-1] == f"total: 0 of {pairs}"
    assert f"{split_apart} times out of {int(pairs):,}" in slides["Shared capture sessions"]
    for line in v1:
        if found := re.match(r"(camera number|19-digit ID|timestamp): (\d+) of (\d+)", line):
            name, apart, total = found.groups()
            assert re.search(rf"{name} \([^)]+\) {int(total):,} {apart} 0", slides["Split v2"], re.IGNORECASE)


def test_the_seed_slide_matches_the_run_records():
    records = _records()
    a, b = records.count_accuracy("r50v5"), records.count_accuracy("rfdetr-m")
    differences = [a[seed] - b[seed] for seed in sorted(a)]
    middle, half = sum(differences) / len(differences), records.half_width(differences)
    page = _slides()["Three seeds, no winner"].replace("\N{MINUS SIGN}", "-")
    assert (
        f"mean {middle * 100:+.1f}, 95% interval {(middle - half) * 100:+.1f} to {(middle + half) * 100:+.1f}"
        in page
    )
    assert all(f"{d * 100:+.1f}" in page for d in differences)
    assert f"moves by {(max(a.values()) - min(a.values())) * 100:.1f} points" in page


def test_the_test_look_slide_lists_every_look_in_the_log():
    looks = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))["looks"]
    page = _slides()["Six test looks"]
    dates = re.findall(r"\b(\d+) (Oct|Dec) (?:r18-1|r50-v5|RF-DETR-M|D-FINE-L|all three)", page)
    months = {"10": "Oct", "12": "Dec"}
    assert dates == [(str(int(look["date"][8:])), months[look["date"][5:7]]) for look in looks]


def test_the_release_slide_matches_the_release_records():
    page = _slides()["Release records"]
    results = []
    for model in ("r50-v5", "rf-detr-m", "d-fine-l"):
        record = json.loads((ROOT / "releases" / model / "release.json").read_text(encoding="utf-8"))
        assert record["approval"]["approved_by"] is None
        results.append({row["gate"]: row["value"] for row in record["gate_results"]})
    for label, gate, digits in (
        ("Species mAP50 ≥ 0.80, test", "species-map50-test", 3),
        ("Count accuracy ≥ 0.80, test", "count-accuracy-test", 3),
        ("File ≤ 200 MB", "onnx-size", 1),
        ("Seconds per photo ≤ 5, CPU only", "cpu-latency", 2),
    ):
        assert f"{label} {' '.join(f'{row[gate]:.{digits}f}' for row in results)}" in page
    lowest = [min(value for gate, value in row.items() if gate.startswith("sex-map50")) for row in results]
    assert f"Lowest sex class ≥ 0.70, test {' '.join(f'{value:.3f}' for value in lowest)}" in page
    assert [row["parity-score-delta"] <= 0.001 for row in results] == [True, True, False]
    assert "Record check passes passes fails" in page
