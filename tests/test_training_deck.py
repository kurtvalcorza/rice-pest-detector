"""The model-training deck quotes the project's records. These tests read the records and look for the same figures."""

import html
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK = ROOT / "docs" / "presentations" / "3-training-the-model.html"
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


def _notes() -> dict[str, str]:
    """Each slide's speaker notes, by the slide's label."""
    text = DECK.read_text(encoding="utf-8")
    pattern = r'<section class="slide[^"]*" aria-label="([^"]+)">(.*?)</section>'
    notes = {}
    for label, body in re.findall(pattern, text, re.DOTALL):
        inside = re.search(r'<aside class="notes">(.*?)</aside>', body, re.DOTALL)[1]
        notes[label] = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", inside)).split())
    return notes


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
    differences = [a[seed] - b[seed] for seed in sorted(a.keys() & b.keys())]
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
    months = {"10": "Oct", "12": "Dec"}
    runs = {"RF-DETR-M": "run-rfdetr-m", "D-FINE-L": "run-dfine-l", "r50-v5": "run-r50v5", "r18-1": "run-r18"}
    page = _slides()["Six test looks"]
    for look in looks:
        model = look["model"] if look["model"] in runs else "all three"
        by_rule = "rule C" in look["purpose"] or "rule look" in look["purpose"]
        result = "none computed"
        if by_rule or "comparison" in look["purpose"]:
            metrics = json.loads(
                (ROOT / "runs" / runs[model] / "test_metrics.json").read_text(encoding="utf-8")
            )
            result = f"{metrics['count_accuracy']:.3f}"
        day = f"{int(look['date'][8:])} {months[look['date'][5:7]]}"
        assert re.search(rf"{day} {model} [^0-9]+? {'yes' if by_rule else 'no'} {result}", page), look
    assert len(re.findall(r"\b\d+ (?:Oct|Dec) (?:r18-1|r50-v5|RF-DETR-M|D-FINE-L|all three) ", page)) == len(
        looks
    )


def test_the_crowded_tray_table_matches_the_evaluation_record():
    record = (ROOT / "docs" / "evaluation-record.md").read_text(encoding="utf-8")
    page = _slides()["Five runs compared"].replace("\N{MINUS SIGN}", "-")
    for new, reference in (("r50-v5", "r50-1"), ("RF-DETR-M", "r50-v5"), ("D-FINE-L", "r50-v5")):
        row = re.search(rf"^\| {new} vs {reference} .*$", record, re.MULTILINE)[0].replace(
            "\N{MINUS SIGN}", "-"
        )
        numbers = [float(cell) for cell in re.findall(r"[-+]?\d+\.\d+", row)]
        assert len(numbers) == 7
        # The record gives the change in error; the slide gives the gain, so the sign and the bounds swap.
        shown = re.search(rf"{new} against {reference} (\S+) (\S+) to (\S+) (\S+) to (\S+)", page).groups()
        wanted = [-numbers[k] for k in (0, 2, 1, 4, 3)]
        assert all(abs(float(s) - w) <= 0.0501 for s, w in zip(shown, wanted, strict=True)), (
            new,
            shown,
            wanted,
        )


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
    shown = map(float, re.search(r"after export ≤ 0.001 (\S+) (\S+) (\S+)", page).groups())
    assert all(abs(s / row["parity-score-delta"] - 1) < 0.3 for s, row in zip(shown, results, strict=True))
    assert "Record check passes passes fails" in page
    assert "Owner’s approval not given not given not given" in page
    module = (ROOT / "docs" / "workshop-advanced" / "module-9-mlops.md").read_text(encoding="utf-8")
    r50, dfine = (
        re.search(rf"{start} (\d+) warnings", module)[1] for start in ("For r50-v5,", "D-FINE-L has")
    )
    assert (
        f"{r50} warnings each, {dfine} for D-FINE-L" in page
    )  # the module's own counts are tested against the check


def test_the_speaker_notes_quote_the_same_figures():
    notes = _notes()
    looks = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))["looks"]
    assert len(looks) == 6 and "found six" in notes["Six test looks"]
    total = _records().straddle(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")[-1]
    apart, pairs = re.findall(r"\d+", total)
    assert f"{apart} of {int(pairs):,} neighbouring pairs" in notes["Shared capture sessions"]
    register = (ROOT / "docs" / "evidence-register.md").read_text(encoding="utf-8")
    val, test = re.search(
        r"(\d+) of 253 v1 validation photos .*? (\d+) of 252 v1 test photos", register
    ).groups()
    assert (
        f"{test} of the 252 test photos and {val} of the 253 validation" in notes["Shared capture sessions"]
    )
    audit = (ROOT / "docs" / "label-audit-2026-12-18.md").read_text(encoding="utf-8")
    all_three, _, _, suspects = re.search(r"\| all \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|", audit).groups()
    assert (
        f"{int(suspects):,} suspects, of which all three models agree on {all_three}" in notes["Label audit"]
    )
