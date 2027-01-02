"""Checks the files that participants build from: Exercise 3 and the final project."""

import ast
import csv
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from rice_pest_detector.infer import postprocess, preprocess
from rice_pest_detector.metrics import count_accuracy, count_within_tolerance, species_counts

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "workshop" / "live-build"
PROJECT = ROOT / "workshop" / "project"


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(f"workshop_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(folder: Path, *command) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", *map(str, command)], cwd=folder, capture_output=True, text=True)


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _catalog(model: str) -> dict:
    models = json.loads((ROOT / "app" / "assets" / "model_catalog.json").read_text(encoding="utf-8"))["models"]
    return next(m for m in models if m["manifest"]["id"] == model)


# Exercise 3


@pytest.fixture
def practice(tmp_path):
    return Path(shutil.copytree(LIVE / "starter", tmp_path / "build-one-rule"))


def test_the_starter_fails_every_test(practice):
    result = _run(practice, "-m", "unittest")
    assert "Ran 7 tests" in result.stderr and "errors=7" in result.stderr


def test_the_solution_passes_the_tests_and_the_boundary_check(practice):
    shutil.copy(LIVE / "solution" / "counting.py", practice)
    assert _run(practice, "-m", "unittest").returncode == 0
    result = _run(practice, LIVE / "check_boundaries.py")
    assert result.returncode == 0 and "7 of 7 pass" in result.stdout


def test_the_seven_tests_miss_the_mistake_the_debrief_shows(practice):
    """The debrief slide says `>= 30` passes all seven tests and fails the boundary check."""
    code = (LIVE / "solution" / "counting.py").read_text(encoding="utf-8")
    wrong, changes = re.subn(r"> (CROWDED\w*|30)\b", r">= \1", code)
    assert changes == 1
    (practice / "counting.py").write_text(wrong, encoding="utf-8")
    assert _run(practice, "-m", "unittest").returncode == 0
    assert _run(practice, LIVE / "check_boundaries.py").returncode == 1


def test_the_boundary_check_catches_a_review_limit_that_is_too_low(practice):
    code = (LIVE / "solution" / "counting.py").read_text(encoding="utf-8")
    wrong, changes = re.subn(r"\b0\.64\b", "0.60", code)
    assert changes == 1
    (practice / "counting.py").write_text(wrong, encoding="utf-8")
    assert _run(practice, "-m", "unittest").returncode == 0
    assert _run(practice, LIVE / "check_boundaries.py").returncode == 1


def test_exercise_3_uses_the_apps_own_numbers():
    spec = (LIVE / "starter" / "SPEC.md").read_text(encoding="utf-8")
    counting = (ROOT / "app" / "lib" / "counting" / "counting.dart").read_text(encoding="utf-8")
    crowded = re.search(r"crowdedAbove = (\d+);", counting)[1]
    review = re.search(r"defaultReviewBelow = ([\d.]+);", counting)[1]
    threshold = _catalog("r50-v5")["manifest"]["threshold"]
    assert f"score is {threshold} or higher" in spec
    assert f"scores below {review}" in spec
    assert f"more than {crowded} insects" in spec


# The final project


def test_no_model_was_trained_on_a_project_photo():
    rows = _rows(PROJECT / "photos.csv")
    assert len(rows) == 21 and len({r["sha256"] for r in rows}) == 21
    for manifest in (ROOT / "data" / "split_manifest.json", ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json"):
        images = json.loads(manifest.read_text(encoding="utf-8"))["images"]
        by_hash = {i["sha256"]: i for i in images}
        families = {by_hash[r["sha256"]]["family"] for r in rows}
        assert {i["split"] for i in images if i["family"] in families} == {"val"}
        for row in rows:
            image = by_hash[row["sha256"]]
            counts = species_counts([int(b[0]) for b in image["boxes"]])
            assert (counts["RBB"], counts["WSB"]) == (int(row["rbb"]), int(row["wsb"]))
            assert image["archive_member"] == row["archive_member"]


def test_the_project_model_is_the_published_one():
    model, helper = _catalog("rfdetr-m"), _load(PROJECT / "get_photos.py")
    assert (helper.MODEL, helper.MODEL_SHA256) == (model["url"], model["manifest"]["sha256"])
    tool = _load(PROJECT / "solution" / "count_photos.py")
    assert (tool.SIZE, tool.THRESHOLD, tool.CHECK_BELOW) == tuple(
        model["manifest"][k] for k in ("input_size", "threshold", "review_below"))


def test_the_solution_reads_the_model_as_the_contract_does():
    tool, rng = _load(PROJECT / "solution" / "count_photos.py"), np.random.default_rng(0)
    photo = Image.fromarray(rng.integers(0, 256, (90, 160, 3), dtype=np.uint8))
    photo.getexif()[0x0112] = 6
    np.testing.assert_array_equal(tool.prepare(photo), preprocess(photo, tool.SIZE))
    for _ in range(50):
        logits = rng.normal(-1.5, 1.5, (1, 300, 4)).astype(np.float32)
        kept = postprocess(logits, np.zeros((1, 300, 4)), 1, 1, tool.THRESHOLD)
        expected = species_counts([d.class_id for d in kept])
        row = tool.count(logits)
        assert (row["rbb"], row["wsb"]) == (expected["RBB"], expected["WSB"])
        check = any(d.score < tool.CHECK_BELOW for d in kept) or len(kept) > tool.CROWDED_ABOVE
        assert row["check"] == ("yes" if check else "no")


def test_the_solution_passes_its_own_tests():
    result = _run(PROJECT / "solution", "-m", "unittest", "test_count_photos")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("problem", [KeyError("no such photo"), EOFError("cut short"), OSError("no connection")])
def test_a_failed_download_is_reported_and_leaves_nothing_half_done(tmp_path, monkeypatch, capsys, problem):
    helper = _load(PROJECT / "get_photos.py")

    def broken():
        yield b"half"
        raise problem

    monkeypatch.setattr(helper, "get_photos", lambda folder, rows: helper.save(folder / "tray-01.jpg", broken(), "0"))
    monkeypatch.setattr(helper, "get_model", lambda path: None)
    monkeypatch.setattr(sys, "argv", ["get_photos.py", str(tmp_path)])
    assert helper.main() == 1
    assert "Could not get the photos" in capsys.readouterr().err
    assert list((tmp_path / "photos").iterdir()) == [] and not (tmp_path / "truth.csv").exists()


def test_score_uses_the_repositorys_rule():
    score = _load(PROJECT / "score.py")
    for label in range(80):
        for count in range(100):
            assert score.within(count, label) == count_within_tolerance(count, label)


def test_the_page_reports_what_the_solution_scored():
    score = _load(PROJECT / "score.py")
    truth, counts = _rows(PROJECT / "photos.csv"), _rows(PROJECT / "solution" / "expected-counts.csv")
    label = {r["file"]: {s: int(r[s]) for s in score.SPECIES} for r in truth}
    good = [r["file"] for r in counts if score.right({s: int(r[s]) for s in score.SPECIES}, label[r["file"]])]
    checked = [r["file"] for r in counts if r["check"] == "yes"]
    zero = sum(score.right({"rbb": 0, "wsb": 0}, v) for v in label.values())
    assert (len(good), zero, len(checked)) == (17, 5, 13)
    assert set(label) - set(good) <= set(checked)
    as_metrics = [[{"RBB": int(r["rbb"]), "WSB": int(r["wsb"])} for r in sorted(t, key=lambda r: r["file"])]
                  for t in (counts, truth)]
    assert count_accuracy(*as_metrics) == pytest.approx(17 / 21)
    page = (ROOT / "docs" / "workshop-project.md").read_text(encoding="utf-8")
    for words in ("17 of 21 photos right (81%)", "5 of 21 (24%)", "13 of 21 photos"):
        assert words in page


def test_score_refuses_files_it_cannot_compare(tmp_path):
    truth, counts = tmp_path / "truth.csv", tmp_path / "counts.csv"
    truth.write_text("file,rbb,wsb\na.jpg,1,0\nb.jpg,20,0\n", encoding="utf-8")
    cases = {"file,rbb,wsb\na.jpg,1,0\n": 2, "file,rbb\na.jpg,1\nb.jpg,20\n": 2, "file,rbb,wsb\na.jpg,1,0\nb.jpg,x,0\n": 2,
             "file,rbb,wsb\na.jpg,1,-1\nb.jpg,20,0\n": 2,
             "file,rbb,wsb\na.jpg,1,0\nb.jpg,17,0\n": 1, "file,rbb,wsb\na.jpg,1,0\nb.jpg,18,0\n": 0}
    for text, code in cases.items():
        counts.write_text(text, encoding="utf-8")
        assert _run(tmp_path, PROJECT / "score.py", counts, truth, "--pass-mark", "0.8").returncode == code, text


def test_participants_need_only_the_standard_library():
    ours = {"counting"}
    for path in [*LIVE.rglob("*.py"), PROJECT / "get_photos.py", PROJECT / "score.py"]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module] if isinstance(node, ast.ImportFrom) else [])
            assert {n.split(".")[0] for n in names} <= sys.stdlib_module_names | ours, path


# The slides and pages that send people there


def _deck_slides() -> list[tuple[dict, str]]:
    text = (ROOT / "docs" / "presentations" / "1-live-session.html").read_text(encoding="utf-8")
    return [(dict(re.findall(r'data-([\w-]+)="([^"]*)"', attributes)), body)
            for attributes, body in re.findall(r"<section ([^>]*)>(.*?)</section>", text, re.DOTALL)]


def test_the_plan_slide_shows_when_each_module_really_starts():
    slides, starts, clock = _deck_slides(), {}, 0.0
    for data, _ in slides:
        starts.setdefault(data["module"], clock)
        clock += float(data["minutes"])
    plan = next(body for data, body in slides if data["id"] == "h2-plan")
    shown = [int(h) * 60 + int(m) for h, m in re.findall(r'class="t-when">(\d):(\d\d)<', plan)]
    assert len(shown) == len(starts) == 6
    assert all(abs(a - b) <= 1 for a, b in zip(shown, starts.values(), strict=True))
    assert clock <= 110  # leaves time for questions in a two-hour session


def test_the_guide_gives_the_deck_slide_numbers():
    """Numbers count every slide, as in 1-live-session.html?all."""
    guide = (ROOT / "docs" / "workshop-setup.md").read_text(encoding="utf-8")
    modules = [data["module"] for data, _ in _deck_slides()]
    for n in range(6):
        first, last = modules.index(f"m{n}") + 1, len(modules) - modules[::-1].index(f"m{n}")
        assert re.search(rf"^## Module {n}\. .*\(slides {first}–{last},", guide, re.MULTILINE), (n, first, last)


def test_the_guide_and_start_page_agree_with_the_decks():
    decks = ROOT / "docs" / "presentations"
    guide = (ROOT / "docs" / "workshop-setup.md").read_text(encoding="utf-8")
    minutes = {data["id"]: data["minutes"] for data, _ in _deck_slides()}
    for number, slide in ((1, "h2-lab-conduct"), (2, "h2-lab-spec"), (3, "h2-lab-build")):
        assert re.search(rf"^### Exercise {number}: .*, {minutes[slide]} minutes\b", guide, re.MULTILINE), number
    start = (decks / "index.html").read_text(encoding="utf-8")
    for name in ("2-building-the-app", "3-training-the-model", "4-agent-harnesses", "5-getting-a-gpu"):
        slides = len(re.findall(r'<section class="slide', (decks / f"{name}.html").read_text(encoding="utf-8")))
        assert re.search(rf'href="{name}\.html">.*?· (\d+) slides', start)[1] == str(slides), name


def test_every_deck_has_the_same_phone_view():
    """Each deck must open on its own, so the phone code is copied into all five."""
    found = [re.findall(r"<!-- phone view: start.*?phone view: end -->", path.read_text(encoding="utf-8"), re.DOTALL)
             for path in sorted((ROOT / "docs" / "presentations").glob("[1-5]-*.html"))]
    assert [len(blocks) for blocks in found] == [1] * 5
    assert len({blocks[0] for blocks in found}) == 1


def test_files_copied_to_a_project_folder_have_no_relative_links():
    for path in _load(PROJECT / "get_photos.py").COPIES:
        if path.suffix == ".md":
            assert not re.findall(r"\]\((?!https?:)[^)]+\)", path.read_text(encoding="utf-8")), path.name


def test_every_local_link_in_the_decks_and_workshop_pages_works():
    pages = [*(ROOT / "docs" / "presentations").glob("*.html"), ROOT / "docs" / "workshop-setup.md",
             ROOT / "docs" / "workshop-project.md", *(ROOT / "docs" / "workshop-advanced").glob("*.md"),
             *LIVE.rglob("*.md"), *PROJECT.rglob("*.md")]
    here = "https://github.com/kurtvalcorza/rice-pest-detector/"
    broken = []
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for link in re.findall(r'(?:href|src)="([^"]+)"', text) + re.findall(r"\]\(([^)\s]+)\)", text):
            target, _, anchor = link.partition("#")
            if repo := re.match(rf"{here}(?:blob|tree)/main/(.+)", target):
                path = ROOT / repo[1]
            elif re.match(r"[a-z]+:", target):
                continue
            else:
                path = page.parent / target.partition("?")[0] if target else page
            if not path.exists():
                broken.append(f"{page.name}: {link}")
            elif anchor and path.suffix == ".md" and not re.fullmatch(r"L\d+(-L\d+)?", anchor):
                headings = re.findall(r"^#+ (.+?)\s*$", path.read_text(encoding="utf-8"), re.MULTILINE)
                slugs = {re.sub(r"[^\w\- ]", "", re.sub(r"\]\([^)]*\)", "", h).lower()).replace(" ", "-") for h in headings}
                if anchor not in slugs:
                    broken.append(f"{page.name}: {link}")
            elif anchor and path.suffix == ".html" and f'id="{anchor}"' not in path.read_text(encoding="utf-8"):
                broken.append(f"{page.name}: {link}")
    assert not broken, "\n".join(broken)
