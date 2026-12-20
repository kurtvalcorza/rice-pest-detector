"""Rules of the test-look ledger that the mutation run found unchecked (train.check_test_look, evaluation_id,
_atomic_write_text). Synthetic identities and temporary ledgers only."""

import datetime
import json
import os
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from rice_pest_detector import train
from rice_pest_detector.train import check_test_look, evaluation_id

pytestmark = pytest.mark.torch

SPLIT = "d" * 64
SRC = "docs/evaluation-record.md:1"
KEYS = {"best_pt_sha256", "manifest_sha256", "annotations_sha256", "threshold", "evaluator_version"}


def _ident(**change) -> dict:
    return {"best_pt_sha256": "a" * 64, "manifest_sha256": SPLIT, "annotations_sha256": "c" * 64,
            "threshold": 0.48, "evaluator_version": 2, **change}


def _ledger(tmp_path: Path, looks=()) -> Path:
    path = tmp_path / "test_looks.json"
    path.write_text(json.dumps({"schema_version": 1, "split_manifest_sha256": SPLIT, "looks": list(looks)}))
    return path


# ------------------------------------------------------------------ evaluation identity


def test_evaluation_id_has_exactly_the_five_keys(tmp_path: Path):
    (tmp_path / "best.pt").write_bytes(b"w")
    (tmp_path / "ann.json").write_text("{}")
    assert set(evaluation_id(tmp_path / "best.pt", {"images": []}, tmp_path / "ann.json", 0.48)) == KEYS


def test_evaluation_id_binds_the_manifest_contents(tmp_path: Path):
    (tmp_path / "best.pt").write_bytes(b"w")
    (tmp_path / "ann.json").write_text("{}")
    one = evaluation_id(tmp_path / "best.pt", {"images": [{"file": "a.jpg"}]}, tmp_path / "ann.json", 0.48)
    two = evaluation_id(tmp_path / "best.pt", {"images": [{"file": "b.jpg"}]}, tmp_path / "ann.json", 0.48)
    assert one["manifest_sha256"] != two["manifest_sha256"]
    assert {k: v for k, v in one.items() if k != "manifest_sha256"} == {
        k: v for k, v in two.items() if k != "manifest_sha256"}


# ------------------------------------------------------------------ recording a look


def test_a_new_look_row_carries_its_date_and_source(tmp_path: Path):
    row = check_test_look(_ledger(tmp_path), _ident(), new_look=True, purpose="p", model="m", source=SRC,
                          date="2026-12-18")
    assert row == {"date": "2026-12-18", "evaluation_id": _ident(), "model": "m", "purpose": "p", "source": SRC}


def test_a_new_look_without_a_date_is_dated_today(tmp_path: Path):
    row = check_test_look(_ledger(tmp_path), _ident(), new_look=True, purpose="p", source=SRC)
    assert row["date"] in {datetime.date.today().isoformat(),
                           (datetime.date.today() - datetime.timedelta(days=1)).isoformat()}


def test_a_source_path_that_contains_a_colon_is_accepted(tmp_path: Path):
    source = "C:/records/evaluation-record.md:12"  # a Windows path: the line is after the last colon
    row = check_test_look(_ledger(tmp_path), _ident(), new_look=True, purpose="p", source=source)
    assert row["source"] == source


def test_a_ledger_started_by_a_new_look_can_be_read_back(tmp_path: Path):
    path = tmp_path / "fresh.json"
    row = check_test_look(path, _ident(), new_look=True, purpose="first", source=SRC)
    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == train.TEST_LOOKS_SCHEMA
    assert check_test_look(path, _ident()) == row  # the ledger it wrote is one it accepts


def test_the_ledger_is_written_in_the_committed_layout(tmp_path: Path):
    path = _ledger(tmp_path)
    check_test_look(path, _ident(), new_look=True, purpose="résumé …", source=SRC)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert path.read_text(encoding="utf-8") == json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def test_the_lock_names_the_recorder_process(tmp_path: Path, monkeypatch):
    path = _ledger(tmp_path)
    real_write = train._atomic_write_text
    held = []

    def write_and_look(target, text):  # inside the recorder, while it holds the lock
        held.append((tmp_path / "test_looks.json.lock").read_text())
        real_write(target, text)
    monkeypatch.setattr(train, "_atomic_write_text", write_and_look)
    check_test_look(path, _ident(), new_look=True, purpose="p", source=SRC)
    assert held == [str(os.getpid())]


# ------------------------------------------------------------------ the atomic write


def test_atomic_write_asks_for_utf8_and_lf(tmp_path: Path, monkeypatch):
    seen = []
    real_write = Path.write_text

    def spy(self, text, *args, **kwargs):
        seen.append((kwargs.get("encoding"), kwargs.get("newline")))
        return real_write(self, text, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", spy)
    train._atomic_write_text(tmp_path / "f.json", "a\nb\n")
    assert seen == [("utf-8", "\n")]
    assert (tmp_path / "f.json").read_bytes() == b"a\nb\n"


def test_a_write_that_fails_before_the_temp_file_exists_raises_its_own_error(tmp_path: Path, monkeypatch):
    def refuse(self, *args, **kwargs):
        raise PermissionError("no write access")
    monkeypatch.setattr(Path, "write_text", refuse)
    with pytest.raises(PermissionError, match="no write access"):
        train._atomic_write_text(tmp_path / "f.json", "x")
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ tools/test_look.py command line


def _cli_files(tmp_path: Path) -> dict:
    (tmp_path / "best.pt").write_bytes(b"synthetic weights")
    (tmp_path / "manifest.json").write_text(json.dumps({"images": [{"file": "a.jpg", "split": "test"}]}),
                                            encoding="utf-8")
    (tmp_path / "ann.json").write_text(json.dumps({"images": [], "annotations": []}), encoding="utf-8")
    return {"--best": str(tmp_path / "best.pt"), "--manifest": str(tmp_path / "manifest.json"),
            "--annotations": str(tmp_path / "ann.json"), "--threshold": "0.48"}


def _cli_ledger(tmp_path: Path, files: dict) -> Path:
    identity = evaluation_id(Path(files["--best"]), json.loads(Path(files["--manifest"]).read_text()),
                             Path(files["--annotations"]), 0.48)
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"schema_version": 1, "split_manifest_sha256": identity["manifest_sha256"],
                                "looks": []}), encoding="utf-8")
    return path


@pytest.mark.parametrize("drop", ["--best", "--manifest", "--annotations", "--threshold"])
def test_cli_needs_every_input(tmp_path: Path, drop):
    from tools import test_look

    files = _cli_files(tmp_path)
    ledger = _cli_ledger(tmp_path, files)
    with pytest.raises(SystemExit) as stop:
        test_look.main([*[x for k, v in files.items() if k != drop for x in (k, v)], "--ledger", str(ledger)])
    assert stop.value.code == 2


def test_cli_uses_the_committed_ledger_path_by_default(tmp_path: Path, monkeypatch, capsys):
    from tools import test_look

    files = _cli_files(tmp_path)
    ledger = _cli_ledger(tmp_path, files)
    monkeypatch.setattr(test_look, "LEDGER", ledger)
    code = test_look.main([*[x for kv in files.items() for x in kv], "--new-look", "--purpose", "p", "--model", "m",
                           "--source", SRC])
    assert code == 0 and len(json.loads(ledger.read_text(encoding="utf-8"))["looks"]) == 1


def test_cli_reads_the_manifest_as_utf8(tmp_path: Path, monkeypatch):
    from tools import test_look

    files = _cli_files(tmp_path)
    ledger = _cli_ledger(tmp_path, files)
    seen = []
    real_read = Path.read_text

    def spy(self, *args, **kwargs):
        seen.append((self.name, kwargs.get("encoding")))
        return real_read(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", spy)
    test_look.main([*[x for kv in files.items() for x in kv], "--ledger", str(ledger)])
    assert ("manifest.json", "utf-8") in seen and all(e == "utf-8" for _, e in seen), seen


def test_cli_refusal_prints_the_identity_on_stderr(tmp_path: Path, capsys):
    from tools import test_look

    files = _cli_files(tmp_path)
    ledger = _cli_ledger(tmp_path, files)
    assert test_look.main([*[x for kv in files.items() for x in kv], "--ledger", str(ledger)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    reason, identity = captured.err.split("\n", 1)
    assert reason.startswith("refused: ")
    assert json.loads(identity) == evaluation_id(Path(files["--best"]), json.loads(Path(files["--manifest"])
                                                 .read_text()), Path(files["--annotations"]), 0.48)
