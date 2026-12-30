"""The seven MLOps skill copies and Module 9 of the advanced track.

Each skill sits in .claude/skills/ and, byte for byte the same, in .agents/skills/. Each SKILL.md names itself in
its frontmatter and says where it was copied from. Every relative link in the copies and in the module page must
reach a file in this repository, and the hashes the module asks learners to recompute must still match the records.
"""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "ml-lifecycle",
    "dataset-card",
    "label-audit",
    "ml-ci-smoke",
    "release-gate",
    "evidence-pass",
    "verifier-pass",
)
CLAUDE = ROOT / ".claude" / "skills"
SHARED = ROOT / ".agents" / "skills"
MODULE = ROOT / "docs" / "workshop-advanced" / "module-9-mlops.md"
SOURCE_COMMIT = "bd7e2f9"

FENCE = re.compile(r"^(```|~~~).*?^\1", re.DOTALL | re.MULTILINE)
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text.startswith("---\n"), f"{path} has no frontmatter"
    block = text.split("\n---\n", 1)[0][4:]
    return dict(line.split(":", 1) for line in block.splitlines() if ":" in line)


def _relative_links(path: Path) -> list[str]:
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    links = []
    for target in LINK.findall(text):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith("#"):
            continue  # a URL or an anchor on the same page
        links.append(target.split("#", 1)[0])
    return links


def _markdown_files() -> list[Path]:
    pages = [MODULE]
    for name in SKILLS:
        pages += sorted((CLAUDE / name).rglob("*.md"))
    return pages


@pytest.mark.parametrize("name", SKILLS)
def test_skill_is_in_both_folders_and_the_copies_are_byte_identical(name):
    claude, shared = CLAUDE / name, SHARED / name
    assert (claude / "SKILL.md").is_file() and (shared / "SKILL.md").is_file()
    assert _files(claude) == _files(shared)


@pytest.mark.parametrize("name", SKILLS)
def test_skill_names_itself_and_says_where_it_was_copied_from(name):
    skill = CLAUDE / name / "SKILL.md"
    meta = _frontmatter(skill)
    assert meta["name"].strip() == name
    assert len(meta["description"].strip()) > 40
    line = f"Copied from the {name} skill at agent-workspace {SOURCE_COMMIT}, cleaned for this public repository."
    body = skill.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n---\n", 1)[1]
    assert body.lstrip("\n").splitlines()[2] == line  # the title, a blank line, then the provenance line


def test_every_copied_from_line_names_the_same_commit():
    # Files other than SKILL.md can carry their own line; a refresh must not leave one behind.
    pins = {
        f"{page.relative_to(CLAUDE).as_posix()}: {pin}"
        for name in SKILLS
        for page in sorted((CLAUDE / name).rglob("*.md"))
        for pin in re.findall(r"agent-workspace ([0-9a-f]{7,40})", page.read_text(encoding="utf-8"))
    }
    assert len(pins) >= len(SKILLS)
    assert {p for p in pins if not p.endswith(f": {SOURCE_COMMIT}")} == set()


def test_links_into_the_claims_page_reach_a_heading():
    folder = CLAUDE / "verifier-pass"
    headings = re.findall(r"^#+ (.+)$", (folder / "CLAIMS.md").read_text(encoding="utf-8"), re.MULTILINE)
    anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}
    cited = re.findall(r"\(CLAIMS\.md#([^)]+)\)", (folder / "SKILL.md").read_text(encoding="utf-8"))
    assert cited and set(cited) <= anchors


@pytest.mark.parametrize("page", _markdown_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_every_relative_link_reaches_a_file_in_the_repository(page):
    links = _relative_links(page)
    if page == MODULE:
        assert links, "the module page should link to the records it teaches from"
    for target in links:
        resolved = (page.parent / target).resolve()
        assert resolved.is_relative_to(ROOT), f"{page.name}: {target} leaves the repository"
        assert resolved.exists(), f"{page.name}: {target} does not exist"


def test_the_link_check_notices_a_broken_link(tmp_path):
    page = tmp_path / "page.md"
    page.write_text(
        "[ok](https://example.org) [same page](#x) [gone](missing.md#part)\n```\n[code](no.md)\n```\n",
        encoding="utf-8",
    )
    assert _relative_links(page) == ["missing.md"]


def _records():
    spec = importlib.util.spec_from_file_location(
        "m9_records", ROOT / "workshop" / "advanced" / "m9" / "records.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_dataset_card_names_the_hash_of_the_committed_manifest():
    digest = _records().manifest_sha256(ROOT / "data" / "split_manifest.json")
    assert f"`manifest_sha256` = `{digest}`" in (ROOT / "docs" / "dataset-card.md").read_text(
        encoding="utf-8"
    )


def test_every_release_and_run_cites_the_split_v1_hash():
    digest = _records().manifest_sha256(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")
    for record in sorted((ROOT / "releases").glob("*/release.json")):
        assert json.loads(record.read_text(encoding="utf-8"))["dataset"]["content_sha256"] == digest, record
    for config in sorted((ROOT / "runs").glob("run-*/config.json")):
        if "manifest_sha256" in config.read_text(encoding="utf-8"):
            assert digest in config.read_text(encoding="utf-8"), config
    ledger = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))
    assert ledger["split_manifest_sha256"] == digest


def test_the_module_helper_reads_the_first_suspect_and_every_look():
    records = _records()
    row = records.suspect(1)
    assert (row["split"], row["kind"], row["models_agreeing"]) == ("val", "missed_label", "3")
    lines = records.looks()
    assert lines[0].endswith(
        f"{len(json.loads((ROOT / 'data' / 'test_looks.json').read_text(encoding='utf-8'))['looks'])} looks"
    )


def test_label_audit_cites_northcutt_for_what_the_paper_measured():
    # Northcutt et al. (2021) report ImageNet and CIFAR-10 rankings unchanged on corrected labels.
    text = (CLAUDE / "label-audit" / "SKILL.md").read_text(encoding="utf-8")
    assert "can change which model ranks first" not in text
    for needle in ("at least 3.3%", "unchanged", "5 to 6 percentage points", "arXiv:2103.14749"):
        assert needle in text, f"label-audit must say {needle!r} about Northcutt et al."


def test_reviewers_taking_suggestions_is_cited_to_schroeder_not_beyer() -> None:
    # Beyer et al. (2020) had people judge model-proposed labels; they did not test whether a suggestion sways them.
    text = (CLAUDE / "label-audit" / "SKILL.md").read_text(encoding="utf-8")
    rule = next(s for s in text.splitlines() if "Flags for test units come from other models" in s)
    assert "2006.07159" not in rule
    assert "not checked against the paper" not in rule
    # Schroeder et al. (2025), sections 5.3, 5.4 and 8: crowd workers, subjective text labels, no experts or images.
    for needle in (
        "81 to 87%",
        "about 40%",
        "0.79",
        "0.47",
        "2507.15821, preprint",
        "did not test images or domain experts",
    ):
        assert needle in rule, f"the test-flags rule must say {needle!r} about Schroeder et al."


def test_module_9_shows_the_neighbouring_photos_that_split_v1_put_in_different_splits():
    records = _records()
    v1 = records.straddle(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")
    v2 = records.straddle(ROOT / "data" / "split_manifest.json")
    page = MODULE.read_text(encoding="utf-8")
    assert "```text\n" + "\n".join(v1) + "\n```" in page, "Module 9 must show the command's exact output"
    assert v1[-1] == "total: 701 of 1497"
    assert [line.split(" of ")[0] for line in v2] == [
        "camera number: 0",
        "19-digit ID: 0",
        "timestamp: 0",
        "total: 0",
    ]
    assert f"`{v2[-1]}`" in page
    parts = ("568 by camera number", "93 by", "40 by timestamp at most 60 s apart")
    for record in ("dataset-card.md", "evaluation-record.md"):
        text = (ROOT / "docs" / record).read_text(encoding="utf-8")
        assert "701 pairs of photos taken one after another" in text and all(p in text for p in parts), record


def test_straddle_counts_planted_pairs_in_every_series(tmp_path, capsys):
    planted = {
        "img_0009": "train", "img_0010": "test", "img_0012": "val",  # one crossing pair; 12 is not next to 10
        "1000000000000000001": "train", "1000000000000000002": "train",  # neighbours, not crossing
        "20260110_235930": "train", "img_20260111_000030": "val", "20260111_000131": "test",  # 60 s, then 61 s
        "20260230_120000": "test", "unordered": "val",  # not a date, and no order: never paired
    }  # fmt: skip
    path = tmp_path / "manifest.json"
    images = [{"family": family, "split": split} for family, split in planted.items()]
    path.write_text(json.dumps({"images": images}), encoding="utf-8")
    assert _records().main(["straddle", str(path)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "camera number: 1 of 1 neighbouring pairs are in different splits",
        "   first: img_0009 (train), img_0010 (test)",
        "19-digit ID: 0 of 1 neighbouring pairs are in different splits",
        "timestamp: 1 of 1 neighbouring pairs are in different splits",
        "   first: 20260110_235930 (train), img_20260111_000030 (val)",
        "total: 2 of 3",
    ]


@pytest.mark.parametrize("content", [None, "not json", "{}", '{"images": [{"split": "val"}]}'])
def test_straddle_says_so_when_the_file_is_not_a_split_manifest(tmp_path, content):
    path = tmp_path / "other.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit, match="is not a split manifest"):
        _records().straddle(path)


def test_module_9_steps_are_numbered_in_order():
    steps = re.findall(r"^## Step (\d+)\.", MODULE.read_text(encoding="utf-8"), re.MULTILINE)
    assert steps == [str(n) for n in range(1, 13)]


def _page() -> str:
    return MODULE.read_text(encoding="utf-8")


def _step(number: int) -> str:
    return re.split(r"^## ", _page().split(f"\n## Step {number}. ", 1)[1], maxsplit=1, flags=re.MULTILINE)[0]


def _release_check(model: str, *extra: str) -> tuple[int, list[str]]:
    """Warnings and problems of the check the module runs, with the weights counted as missing, as in a clone."""
    script = CLAUDE / "release-gate" / "scripts" / "release.py"
    done = subprocess.run(
        [sys.executable, str(script), "check", f"releases/{model}/release.json", "--root", ".", *extra],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    lines = (done.stdout + done.stderr).splitlines()
    problems = [line[2:].split(":")[0] for line in lines if line.startswith("- ")]
    assert problems or done.returncode == 0, lines
    return sum(line.startswith("warning:") for line in lines), sorted({*problems, "weights[0].path"})


def test_module_9_states_what_the_release_checks_print():
    parity = ["export_parity", "gate_results[parity-score-delta]", "weights[0].path"]
    r50, dfine, rfdetr = (_release_check(m) for m in ("r50-v5", "d-fine-l", "rf-detr-m"))
    assert r50[1] == rfdetr[1] == ["weights[0].path"] and dfine[1] == parity
    assert f"For r50-v5, {r50[0]} warnings and one problem" in _step(9)
    assert f"D-FINE-L has {dfine[0]} warnings and three problems" in _step(9)
    assert f"the same one problem and {rfdetr[0]} warnings" in _step(12)
    publish = _release_check("rf-detr-m", "--stage", "publish")[1]
    assert len(publish) == 5 and "the second five:" in _step(12)
    assert all(f"`{name}`" in _step(12) for name in publish if name != "weights[0].path")
    table = (ROOT / "releases" / "README.md").read_text(encoding="utf-8")
    assert table.count(f"passes ({r50[0]} warnings)") == 2 and r50[0] == rfdetr[0]


def test_module_9_quotes_the_seed_comparison_and_reads_it_correctly():
    records = _records()
    printed = records.seeds()
    assert "```text\n" + "\n".join(printed) + "\n```" in _step(5), (
        "Module 9 must show the command's exact output"
    )
    low, high = map(float, re.search(r"interval (\S+) to (\S+)", printed[4]).groups())
    assert low < 0 < high
    assert f"RF-DETR-M {-low * 100:.1f} points ahead to r50-v5 {high * 100:.1f} points ahead" in _step(5)


def test_the_paired_interval_matches_a_worked_example():
    # Differences 1, 2, 3: mean 2, standard deviation 1, so half the interval is 4.303 / sqrt(3) = 2.484.
    records = _records()
    assert records.half_width([1.0, 2.0, 3.0]) == pytest.approx(2.484, abs=1e-3)
    assert records.half_width([1.0, 2.0, 3.0], pairs=10) == pytest.approx(2.262 / 10**0.5)
    for differences, pairs in (([1.0], None), ([1.0, 2.0], 0), ([1.0, 2.0], 1), ([1.0, 2.0], 11)):
        with pytest.raises(ValueError, match="an interval needs 2 to 10 pairs"):
            records.half_width(differences, pairs)


def test_seeds_says_so_when_a_record_is_missing(tmp_path):
    with pytest.raises(SystemExit, match="expected one r50v5-v"):
        _records().seeds(tmp_path)


def test_module_9_counts_the_action_pin_tests_and_names_the_workflow_lines():
    listed = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         "tests/test_action_pins.py"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert listed.returncode == 0, listed.stdout + listed.stderr
    count = sum(
        line.startswith("tests/test_action_pins.py") and "::" in line for line in listed.stdout.splitlines()
    )
    if not count:  # quieter settings print "file: number" instead of one line per test
        count = int(re.search(r"test_action_pins\.py: (\d+)", listed.stdout)[1])
    assert f"prints {count} dots" in _step(7)
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8").splitlines()
    lines = [n for n, line in enumerate(workflow, 1) if "test_pipeline_smoke" in line]
    assert re.findall(r"[Ll]ine (\d+) runs", _step(6)) == [str(n) for n in lines]


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="needs a git checkout")
def test_module_9_counts_the_files_that_cite_split_v1():
    digest = _records().manifest_sha256(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")
    found = subprocess.run(
        ["git", "grep", "-l", digest, "--", "runs", "releases", "data"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    files = found.stdout.splitlines()
    assert f"then {len(files)} files:" in _step(3)
    named = re.search(r"files: (.*?)\. That list", _step(3))[1]
    expected = {"data/test_looks.json": 1, "runs/README.md": 1}
    for word, pattern in re.findall(r"(three|four) `([^`]+)`", named):
        expected[pattern] = {"three": 3, "four": 4}[word]
    assert {p: sum(Path(f).match(p) for f in files) for p in expected} == expected
    assert sum(expected.values()) == len(files) and all(f"`{p}`" in named for p in expected)


def test_the_workshop_guide_agrees_with_the_test_look_ledger():
    looks = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))["looks"]
    words = dict(enumerate(["six", "seven", "eight", "nine", "ten", "eleven", "twelve"], 6))
    guide = (ROOT / "docs" / "workshop-setup.md").read_text(encoding="utf-8")
    assert f"The test photos have been looked at {words[len(looks)]} times" in guide
    assert f", {len(looks)} looks`" in _step(8)
    deck = (ROOT / "docs" / "presentations" / "coding-with-ai-agents-2h.html").read_text(encoding="utf-8")
    assert f"all {words[len(looks)]} looks at the test photos are logged" in deck
    assert f"have now been looked at {words[len(looks)]} times" in deck
