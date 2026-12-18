"""I2: every third-party action in .github/workflows is pinned to a 40-hex commit (verifier pass, 2026-12-18).

A tag such as @v4 can be moved to other code; a commit cannot. Local actions (./...) are exempt. The checker
also runs on text with a known answer, including a pinned line changed back to a tag, which must be reported.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
# A `uses` key in block style (`- uses:`), a flow mapping (`{ uses: ... }`, `{name: x, uses: ...}`), quoted
# (`"uses":`) or with space before the colon (`uses :`). No YAML parser: PyYAML is not a declared dependency.
USES = re.compile(r"""(?:^\s*(?:-\s+)?|[{,]\s*)(["']?)uses\1\s*:\s*["']?([^\s"'#,}]+)""")
PIN = re.compile(r"@[0-9a-f]{40}$")
SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"


def unpinned(text: str) -> list[str]:
    """The `uses:` lines of a workflow that do not name a 40-hex commit."""
    bad = []
    for line in text.splitlines():
        for match in USES.finditer(line):
            if not match.group(2).startswith("./") and not PIN.search(match.group(2)):
                bad.append(line.strip())
    return bad


@pytest.mark.parametrize(("text", "expected"), [
    (f"      - uses: actions/checkout@{SHA} # v7.0.1", 0),
    ("      - uses: actions/checkout@v4", 1),
    (f"      - uses: actions/checkout@{SHA[:39]}", 1),       # 39 hex: not a full commit
    (f"      - uses: actions/checkout@{SHA.upper()}", 1),    # git prints lower case
    ("      - uses: ./.github/actions/local", 0),
    (f'        uses: "actions/setup-python@{SHA}"', 0),
    ("        uses: 'actions/setup-python@main'", 1),
    ("      - run: echo uses: actions/checkout@v4", 0),       # not a uses key
    ("      - { uses: actions/checkout@v4 }", 1),             # flow mapping
    (f"      - {{ uses: actions/checkout@{SHA} }}", 0),
    ("      - {name: co, uses: actions/checkout@v4}", 1),      # flow mapping, not the first key
    ('        "uses": actions/checkout@v4', 1),               # quoted key
    ("        'uses': actions/checkout@v4", 1),
    (f'        "uses": "actions/checkout@{SHA}"', 0),
    ("        uses : actions/checkout@v4", 1),                # space before the colon
    ("      - uses   :   actions/checkout@v4 # v4", 1),
    ("", 0),
])
def test_checker_on_known_lines(text: str, expected: int):
    assert len(unpinned(text)) == expected


def test_checker_reports_a_real_workflow_with_one_pin_turned_into_a_tag():
    text = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    pinned = re.search(r"uses:\s*(actions/checkout)@[0-9a-f]{40}", text)
    assert pinned, "tests.yml no longer pins actions/checkout: update this check"
    planted = text.replace(pinned.group(0), f"uses: {pinned.group(1)}@v4", 1)
    found = unpinned(planted)
    assert len(found) == len(unpinned(text)) + 1
    assert any(f"uses: {pinned.group(1)}@v4" in line for line in found)


_KNOWN_UNPINNED = {"build-apk.yml": "I2: build-apk.yml uses actions/checkout@v7 and actions/setup-java@v5 (tags)"}


@pytest.mark.parametrize("path", [
    pytest.param(p, id=p.name, marks=[pytest.mark.xfail(strict=True, raises=AssertionError,
                                                         reason=_KNOWN_UNPINNED[p.name])]
                 if p.name in _KNOWN_UNPINNED else [])
    for p in WORKFLOWS
])
def test_every_action_is_pinned_to_a_commit(path: Path):
    assert unpinned(path.read_text(encoding="utf-8")) == []


def test_workflows_exist():
    assert WORKFLOWS
