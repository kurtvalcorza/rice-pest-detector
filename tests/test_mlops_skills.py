"""The seven MLOps skill copies and Module 9 of the advanced track.

Each skill sits in .claude/skills/ and, byte for byte the same, in .agents/skills/. Each SKILL.md names itself in
its frontmatter and says where it was copied from. Every relative link in the copies and in the module page must
reach a file in this repository, and the hashes the module asks learners to recompute must still match the records.
"""

import importlib.util
import json
import re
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
SOURCE_COMMIT = "c106650"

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


def test_module_9_counts_the_consecutive_photos_that_split_v1_put_in_different_splits(tmp_path):
    records = _records()
    v1 = records.straddle(ROOT / "notebooks" / "split-v1" / "data" / "split_manifest.json")
    v2 = records.straddle(ROOT / "data" / "split_manifest.json")
    page = MODULE.read_text(encoding="utf-8")
    assert v1[0] == "camera number: 568 of 1191 consecutive pairs are in different splits"
    assert v1[1].strip() == "first: img_0731 (train), img_0732 (val)"
    assert v1[2] == "19-digit ID: 93 of 219 consecutive pairs are in different splits"
    assert (v1[-1], v2[-1]) == ("total: 661", "total: 0")
    for line in (v1[0], v1[2], v1[-1], v2[-1]):
        assert f"`{line}`" in page, f"Module 9 must show learners {line!r}"
    planted = {"images": [{"family": "img_0009", "split": "train"}, {"family": "img_0010", "split": "test"}]}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(planted), encoding="utf-8")
    assert records.straddle(path)[-1] == "total: 1"


def test_module_9_steps_are_numbered_in_order():
    steps = re.findall(r"^## Step (\d+)\.", MODULE.read_text(encoding="utf-8"), re.MULTILINE)
    assert steps == [str(n) for n in range(1, 12)]
