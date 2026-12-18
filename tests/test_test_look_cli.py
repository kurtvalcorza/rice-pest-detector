"""tools/test_look.py consults the test-look ledger; the committed ledger's identities match the test records."""

import json
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from rice_pest_detector.train import evaluation_id
from tools import test_look

pytestmark = pytest.mark.torch

ROOT = Path(__file__).resolve().parents[1]
RECORDS = {"r50-v5": "run-r50v5", "RF-DETR-M": "run-rfdetr-m", "D-FINE-L": "run-dfine-l"}


def _files(tmp_path: Path) -> list[str]:
    """Tiny synthetic best.pt, manifest and annotations: the tool only hashes them."""
    (tmp_path / "best.pt").write_bytes(b"synthetic weights")
    (tmp_path / "manifest.json").write_text(json.dumps({"images": [{"file": "a.jpg", "split": "test"}]}))
    (tmp_path / "ann.json").write_text(json.dumps({"images": [], "annotations": [], "categories": []}))
    return ["--best", str(tmp_path / "best.pt"), "--manifest", str(tmp_path / "manifest.json"),
            "--annotations", str(tmp_path / "ann.json"), "--threshold", "0.48"]


def _identity(tmp_path: Path) -> dict:
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    return evaluation_id(tmp_path / "best.pt", manifest, tmp_path / "ann.json", 0.48)


def _ledger(tmp_path: Path, identity: dict, looks=()) -> Path:
    path = tmp_path / "test_looks.json"
    path.write_text(json.dumps({"schema_version": 1, "split_manifest_sha256": identity["manifest_sha256"],
                                "looks": list(looks)}))
    return path


def test_cli_prints_a_recorded_look_and_exits_0(tmp_path: Path, capsys):
    args = _files(tmp_path)
    row = {"date": "2026-10-18", "evaluation_id": _identity(tmp_path), "model": "m", "purpose": "p",
           "source": "s"}
    ledger = _ledger(tmp_path, row["evaluation_id"], [row])
    before = ledger.read_bytes()
    assert test_look.main([*args, "--ledger", str(ledger)]) == 0
    assert json.loads(capsys.readouterr().out) == row
    assert ledger.read_bytes() == before  # re-reading spends nothing


def test_cli_refuses_an_unknown_look_with_exit_2(tmp_path: Path, capsys):
    args = _files(tmp_path)
    ledger = _ledger(tmp_path, _identity(tmp_path), [{"date": "x", "evaluation_id": None}])
    before = ledger.read_bytes()
    assert test_look.main([*args, "--ledger", str(ledger)]) == 2
    assert "not in the test-look ledger" in capsys.readouterr().err
    assert ledger.read_bytes() == before


def test_cli_records_a_new_look_and_exits_0(tmp_path: Path, capsys):
    args = _files(tmp_path)
    identity = _identity(tmp_path)
    ledger = _ledger(tmp_path, identity)
    code = test_look.main([*args, "--ledger", str(ledger), "--new-look", "--purpose", "owner decision",
                           "--model", "m", "--source", "docs/evaluation-record.md:1"])
    assert code == 0
    looks = json.loads(ledger.read_text())["looks"]
    assert len(looks) == 1 and looks[0]["evaluation_id"] == identity
    assert looks[0]["purpose"] == "owner decision" and looks[0]["model"] == "m"
    assert json.loads(capsys.readouterr().out) == looks[0]


def test_cli_refuses_a_ledger_for_another_split(tmp_path: Path):
    args = _files(tmp_path)
    ledger = _ledger(tmp_path, {**_identity(tmp_path), "manifest_sha256": "f" * 64})
    assert test_look.main([*args, "--ledger", str(ledger), "--new-look", "--purpose", "p", "--model", "m",
                           "--source", "docs/evaluation-record.md:1"]) == 2


@pytest.mark.parametrize("drop", ["--purpose", "--model", "--source"])
def test_cli_new_look_needs_purpose_model_and_source(tmp_path: Path, drop):
    args = _files(tmp_path)
    ledger = _ledger(tmp_path, _identity(tmp_path))
    before = ledger.read_bytes()
    flags = {"--purpose": "p", "--model": "m", "--source": "docs/evaluation-record.md:1"}
    extra = [x for k, v in flags.items() if k != drop for x in (k, v)]
    with pytest.raises(SystemExit) as stop:
        test_look.main([*args, "--ledger", str(ledger), "--new-look", *extra])
    assert stop.value.code == 2
    assert ledger.read_bytes() == before


def test_cli_refuses_a_missing_ledger_instead_of_starting_one(tmp_path: Path, capsys):
    args = _files(tmp_path)
    missing = tmp_path / "typo" / "test_looks.json"
    code = test_look.main([*args, "--ledger", str(missing), "--new-look", "--purpose", "p", "--model", "m",
                           "--source", "docs/evaluation-record.md:1"])
    assert code == 2 and not missing.exists()
    assert "no ledger" in capsys.readouterr().err


def test_cli_refuses_a_missing_input_file(tmp_path: Path, capsys):
    args = _files(tmp_path)
    ledger = _ledger(tmp_path, _identity(tmp_path))
    (tmp_path / "best.pt").unlink()
    assert test_look.main([*args, "--ledger", str(ledger)]) == 2
    assert "refused" in capsys.readouterr().err


def test_committed_ledger_identities_equal_the_test_records():
    ledger = json.loads((ROOT / "data" / "test_looks.json").read_text(encoding="utf-8"))
    filled = {row["model"]: row for row in ledger["looks"] if row["evaluation_id"] is not None}
    assert set(filled) == set(RECORDS)
    for model, run in RECORDS.items():
        record = json.loads((ROOT / "runs" / run / "test_metrics.json").read_text(encoding="utf-8"))
        assert filled[model]["evaluation_id"] == record["evaluation"], model
        assert record["evaluation"]["threshold"] == record["threshold"]
    assert [row["evaluation_id"] for row in ledger["looks"] if row["model"] == "r18-1"] == [None, None]
