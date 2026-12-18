"""R10/R11: the evaluation identity binds a cached test result, and the committed ledger counts test looks."""

import json
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from hypothesis import given, settings
from hypothesis import strategies as st

from rice_pest_detector.train import check_cached_test, check_test_look

pytestmark = pytest.mark.torch

ROOT = Path(__file__).resolve().parents[1]
V1 = "d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061"
SRC = "docs/evaluation-record.md:1"  # a new look names the record it is written up in
KEYS = ("best_pt_sha256", "manifest_sha256", "annotations_sha256", "threshold", "evaluator_version")
HEX = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)


@st.composite
def identities(draw):
    return {"best_pt_sha256": draw(HEX), "manifest_sha256": draw(HEX), "annotations_sha256": draw(HEX),
            "threshold": draw(st.floats(0.0, 1.0, allow_nan=False)), "evaluator_version": draw(st.integers(1, 9))}


@st.composite
def changed_identity(draw):
    """An identity, a key, and a copy with only that key changed."""
    ident = draw(identities())
    key = draw(st.sampled_from(KEYS))
    other = draw(identities())[key]
    if other == ident[key]:
        other = (ident[key] + 1) if not isinstance(ident[key], str) else ident[key][::-1] + "0"
    return ident, key, {**ident, key: other}


@settings(max_examples=200, deadline=None)
@given(identities())
def test_identical_identity_reuses_the_cached_result(ident):
    check_cached_test({"evaluation": dict(ident)}, dict(ident))


@settings(max_examples=300, deadline=None)
@given(changed_identity())
def test_changing_any_one_identity_key_refuses_the_cached_result(case):
    ident, key, changed = case
    with pytest.raises(RuntimeError, match=f"changed: {key}\\)"):
        check_cached_test({"evaluation": ident}, changed)


@pytest.mark.parametrize("key", KEYS)
def test_each_identity_key_is_compared(key):  # one fixed example per key, so a dropped key fails by name
    ident = {"best_pt_sha256": "a" * 64, "manifest_sha256": "b" * 64, "annotations_sha256": "c" * 64,
             "threshold": 0.48, "evaluator_version": 2}
    changed = {**ident, key: 0.5 if key == "threshold" else (3 if key == "evaluator_version" else "d" * 64)}
    with pytest.raises(RuntimeError, match=f"changed: {key}\\)"):
        check_cached_test({"evaluation": ident}, changed)


def _ident(**change) -> dict:
    return {"best_pt_sha256": "a" * 64, "manifest_sha256": V1, "annotations_sha256": "c" * 64,
            "threshold": 0.48, "evaluator_version": 2, **change}


def _ledger(tmp_path: Path, looks=()) -> Path:
    path = tmp_path / "test_looks.json"
    path.write_text(json.dumps({"schema_version": 1, "split_manifest_sha256": V1, "looks": list(looks)}))
    return path


def test_ledger_refuses_an_unknown_look_without_the_flag(tmp_path: Path):
    path = _ledger(tmp_path, [{"date": "2026-10-18", "evaluation_id": _ident(), "model": "m", "purpose": "p",
                               "source": "s"}])
    before = path.read_bytes()
    with pytest.raises(RuntimeError, match="not in the test-look ledger.*--new-look"):
        check_test_look(path, _ident(threshold=0.5))
    assert path.read_bytes() == before


def test_ledger_accepts_a_recorded_look_and_writes_nothing(tmp_path: Path):
    row = {"date": "2026-10-18", "evaluation_id": _ident(), "model": "m", "purpose": "p", "source": "s"}
    path = _ledger(tmp_path, [{"date": "x", "evaluation_id": None}, row])
    before = path.read_bytes()
    assert check_test_look(path, _ident()) == row
    assert check_test_look(path, _ident(), new_look=True, purpose="again") == row  # no second row
    assert path.read_bytes() == before


def test_new_look_appends_exactly_one_row(tmp_path: Path):
    path = _ledger(tmp_path, [{"date": "x", "evaluation_id": None}])
    row = check_test_look(path, _ident(), new_look=True, purpose="rule look", model="m", date="2026-12-18",
                          source=SRC)
    looks = json.loads(path.read_text())["looks"]
    assert len(looks) == 2 and looks[-1] == row and row["evaluation_id"] == _ident()
    check_test_look(path, _ident())  # now recorded: a re-read is allowed
    assert len(json.loads(path.read_text())["looks"]) == 2
    assert not list(tmp_path.glob("*.tmp"))


def test_new_look_needs_a_purpose(tmp_path: Path):
    with pytest.raises(ValueError, match="purpose"):
        check_test_look(_ledger(tmp_path), _ident(), new_look=True)


def test_ledger_belongs_to_one_split(tmp_path: Path):
    with pytest.raises(RuntimeError, match="use that split's own ledger"):
        check_test_look(_ledger(tmp_path), _ident(manifest_sha256="e" * 64), new_look=True, purpose="p")


@pytest.mark.parametrize("missing", ["split_manifest_sha256", "looks"])
def test_ledger_missing_a_key_is_refused_by_name(tmp_path: Path, missing):
    path = _ledger(tmp_path)
    data = json.loads(path.read_text())
    del data[missing]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=missing):
        check_test_look(path, _ident())


def test_new_look_is_written_as_utf8_whatever_the_locale(tmp_path: Path):
    # The committed ledger holds non-ASCII text; on Windows the default encoding is not UTF-8.
    path = _ledger(tmp_path)
    check_test_look(path, _ident(), new_look=True, purpose="label audit … résumé", model="m", source=SRC)
    assert "résumé" in path.read_bytes().decode("utf-8")


def test_ledger_is_read_and_written_as_utf8(tmp_path: Path, monkeypatch):
    # Pins both sides: on a UTF-8 machine (the Linux CI job) a dropped encoding would not show otherwise.
    path = _ledger(tmp_path)  # written before the spies go in: only the function's own calls count
    seen = []
    for name in ("read_text", "write_text"):
        original = getattr(Path, name)

        def spy(self, *args, _original=original, _name=name, **kwargs):
            seen.append((_name, kwargs.get("encoding")))
            return _original(self, *args, **kwargs)
        monkeypatch.setattr(Path, name, spy)
    check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    assert ("read_text", "utf-8") in seen and ("write_text", "utf-8") in seen
    assert all(encoding == "utf-8" for _, encoding in seen), seen


def test_new_look_writes_lf_line_endings(tmp_path: Path):
    path = _ledger(tmp_path)
    check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    assert b"\r\n" not in path.read_bytes()


@pytest.mark.parametrize("source", [None, "", "tools/test_look.py", "doc.md:", "doc.md:0", "doc.md:x"])
def test_new_look_needs_a_source_with_a_line(tmp_path: Path, source):
    path = _ledger(tmp_path)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="path:line"):
        check_test_look(path, _ident(), new_look=True, purpose="p", source=source)
    assert path.read_bytes() == before


@pytest.mark.parametrize("threshold", [float("nan"), float("inf")])
def test_non_finite_threshold_is_refused(tmp_path: Path, threshold):
    with pytest.raises(ValueError, match="finite"):
        check_test_look(_ledger(tmp_path), _ident(threshold=threshold), new_look=True, purpose="p", source=SRC)


@pytest.mark.parametrize("content", [[], {"schema_version": 1, "split_manifest_sha256": V1, "looks": {}},
                                     {"schema_version": 1, "split_manifest_sha256": V1, "looks": [1]}])
def test_malformed_ledger_is_refused(tmp_path: Path, content):
    path = tmp_path / "test_looks.json"
    path.write_text(json.dumps(content))
    with pytest.raises(ValueError):
        check_test_look(path, _ident())


def test_unsupported_schema_version_is_refused(tmp_path: Path):
    path = _ledger(tmp_path)
    data = json.loads(path.read_text())
    data["schema_version"] = 2
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="schema_version"):
        check_test_look(path, _ident())


def test_missing_ledger_is_created_only_for_a_new_look(tmp_path: Path):
    path = tmp_path / "new.json"
    with pytest.raises(RuntimeError, match="not in the test-look ledger"):
        check_test_look(path, _ident())
    assert not path.exists()
    check_test_look(path, _ident(), new_look=True, purpose="first look", source=SRC)
    assert json.loads(path.read_text())["split_manifest_sha256"] == V1


@pytest.mark.parametrize("crash_at", ["write", "replace"])
def test_crash_while_recording_a_look_leaves_the_ledger_whole(tmp_path: Path, monkeypatch, crash_at):
    path = _ledger(tmp_path, [{"date": "x", "evaluation_id": None}])
    before = path.read_bytes()
    real_write = Path.write_text

    def half_write(self, text, *a, **k):  # the process dies halfway through writing
        real_write(self, text[: len(text) // 2], *a, **k)
        raise OSError("crash during write")

    def no_replace(self, target):
        raise OSError("crash before replace")

    monkeypatch.setattr(Path, "write_text", half_write if crash_at == "write" else real_write)
    if crash_at == "replace":
        monkeypatch.setattr(Path, "replace", no_replace)
    with pytest.raises(OSError, match="crash"):
        check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    monkeypatch.undo()
    assert path.read_bytes() == before
    assert json.loads(path.read_text())["looks"] == [{"date": "x", "evaluation_id": None}]


def test_committed_ledger_is_split_v1_and_cites_its_sources():
    ledger = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))
    assert ledger["schema_version"] == 1 and ledger["split_manifest_sha256"] == V1
    # five evaluations (docs/model-cards/r50-v5.md: "evaluated five times") and the 2026-12-18 label audit
    assert len(ledger["looks"]) == 6
    for row in ledger["looks"]:
        assert set(row) >= {"date", "evaluation_id", "model", "purpose", "source"}
        doc, line = row["source"].rsplit(":", 1)
        assert (ROOT / doc).is_file() and int(line) > 0


def test_second_recorder_is_refused_while_the_first_holds_the_lock(tmp_path: Path, monkeypatch):
    """C1: a recorder that starts while another is between its read and its replace must not lose a look."""
    from rice_pest_detector import train

    path = _ledger(tmp_path, [{"date": "x", "evaluation_id": None}])
    real_write = train._atomic_write_text
    refused = []

    def interleaved(target, text):  # the second recorder runs after the first has read, before it writes
        if refused:  # without a lock the second recorder reaches this write too: let it through once
            return real_write(target, text)
        refused.append("")
        with pytest.raises(RuntimeError, match="lock") as err:
            check_test_look(path, _ident(threshold=0.5), new_look=True, purpose="second", source=SRC)
        refused[0] = str(err.value)
        real_write(target, text)

    monkeypatch.setattr(train, "_atomic_write_text", interleaved)
    check_test_look(path, _ident(), new_look=True, purpose="first", source=SRC)
    monkeypatch.undo()
    assert refused and str(path) in refused[0]
    looks = json.loads(path.read_text())["looks"]
    assert [r.get("purpose") for r in looks] == [None, "first"]
    assert not list(tmp_path.glob("*.lock"))  # released by the recorder that took it
    check_test_look(path, _ident(threshold=0.5), new_look=True, purpose="second", source=SRC)  # now free
    assert [r.get("purpose") for r in json.loads(path.read_text())["looks"]] == [None, "first", "second"]


def test_a_held_lock_is_left_to_its_owner(tmp_path: Path):
    path = _ledger(tmp_path)
    lock = tmp_path / "test_looks.json.lock"
    lock.write_text("held")
    before = path.read_bytes()
    with pytest.raises(RuntimeError, match="lock"):
        check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    assert path.read_bytes() == before and lock.read_text() == "held"


def test_a_stale_temp_file_of_another_writer_is_not_reused(tmp_path: Path):
    """Each write has its own temp name, so one writer never replaces the ledger with another's temp file."""
    path = _ledger(tmp_path)
    other = tmp_path / "test_looks.json.tmp"
    other.write_text("another writer's half-written ledger")
    check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    assert other.read_text() == "another writer's half-written ledger"
    assert len(json.loads(path.read_text())["looks"]) == 1
