"""The command line of tools/verify_kaggle_run.py: what each form writes, appends and exits with.

Synthetic runs and ledgers in temporary folders; the two anonymous Kaggle requests answer from a stand-in.
"""

import datetime
import json
import sys
import types
from pathlib import Path

import pytest

import tools.verify_kaggle_run as vk
from tools import build_notebook as bn

pytest.importorskip("pycocotools")

from test_verify_kaggle_run import LEDGER, VARIANT, _Response, perfect, run  # noqa: F401  (fixtures)

# The fixtures imported above are parameters of the tests below.
# ruff: noqa: F811

SLUG = bn.KAGGLE_VARIANTS[VARIANT]["slug"]
DECLARATION = bn.committed_path(VARIANT).parent / "declaration.json"


def _kaggle(monkeypatch, is_private=False):
    def urlopen(request, timeout=None):
        if "/api/" in request.full_url:
            return _Response(200, json.dumps({"metadata": {"isPrivate": is_private}}).encode())
        return _Response(200)
    monkeypatch.setattr(vk.urllib.request, "urlopen", urlopen)


def _ledger(tmp_path: Path) -> Path:
    ledger = tmp_path / "LEDGER.md"
    ledger.write_text(LEDGER
                      + f"| 2026-10-21 | {VARIANT} | 1 | 1111111 | aaaaaaaaaaaa… | Tesla T4 | 6.4 h | VERIFIED | r50v5/a.json |\n"
                      + f"| 2026-10-22 | {VARIANT} | 2 | 2222222 | bbbbbbbbbbbb… | Tesla T4 | 6.4 h | VERIFIED-REMOTE | r50v5/b.json |\n"
                      + f"| 2026-10-23 | {VARIANT} | 3 | 3333333 | cccccccccccc… | Tesla T4 | 6.4 h | VERIFIED | r50v5/c.json |\n"
                      + f"| 2026-10-24 | {VARIANT} | 4 | 4444444 | dddddddddddd… | Tesla T4 | 6.4 h | DIFFERS | r50v5/d.json |\n"
                      + "| 2026-10-25 | dfine-l-kaggle | 1 | 5555555 | eeeeeeeeeeee… | Tesla T4 | 6.4 h | VERIFIED | x.json |\n",
                      encoding="utf-8")
    return ledger


def _receipt(tmp_path: Path, ledger: Path, out: Path) -> int:
    return vk.main(["receipt", f"owner/{SLUG}", "--authorized", "2026-10-25", "--public-version", "4",
                    "--out", str(out), "--ledger", str(ledger)])


# ------------------------------------------------------------------ receipt form


def test_receipt_cli_writes_the_receipt_and_a_public_row_on_the_last_verified_run(tmp_path, monkeypatch, capsys):
    _kaggle(monkeypatch)
    late_utc = datetime.datetime(2026, 12, 31, 23, 30, tzinfo=datetime.UTC)

    class Clock(datetime.datetime):  # the row is dated in UTC, not in the machine's time zone
        @classmethod
        def now(cls, tz=None):
            return late_utc if tz is datetime.UTC else datetime.datetime(2027, 1, 1, 7, 30)
    monkeypatch.setattr(vk, "datetime", types.SimpleNamespace(datetime=Clock, UTC=datetime.UTC))
    ledger, out = _ledger(tmp_path), tmp_path / "docs" / "r50v5" / "receipt.json"
    before = ledger.read_text(encoding="utf-8")
    assert _receipt(tmp_path, ledger, out) == 0
    rec = json.loads(out.read_text(encoding="utf-8"))
    assert rec["ref"] == f"owner/{SLUG}" and rec["public_version"] == 4
    assert rec["anonymous_api_is_private"] is False
    assert rec["authorized_by"].startswith("owner, 2026-10-25 ")  # the --authorized date reaches the receipt
    assert out.read_text(encoding="utf-8") == json.dumps(rec, indent=1, ensure_ascii=False) + "\n"  # the committed layout
    assert json.loads(capsys.readouterr().out) == rec
    after = ledger.read_text(encoding="utf-8")
    assert after.startswith(before) and len(after.splitlines()) == len(before.splitlines()) + 1
    row = vk.ledger_rows(after)[-1]
    assert row == {"date": "2026-12-31", "edition": VARIANT,
                   "version": "4", "commit": "3333333", "source": "cccccccccccc…", "gpu": "-", "time": "-",
                   "verdict": "PUBLIC", "evidence": "r50v5/receipt.json"}


def test_receipt_cli_records_not_public_and_exits_1_while_kaggle_says_private(tmp_path, monkeypatch):
    _kaggle(monkeypatch, is_private=True)
    ledger, out = _ledger(tmp_path), tmp_path / "receipt.json"
    assert _receipt(tmp_path, ledger, out) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["anonymous_api_is_private"] is True
    assert vk.ledger_rows(ledger.read_text(encoding="utf-8"))[-1]["verdict"] == "NOT-PUBLIC"


@pytest.mark.parametrize("page, api, private", [(404, 200, False), (200, 404, None)], ids=["page", "api"])
def test_receipt_cli_is_not_public_unless_page_and_api_both_answer(tmp_path, monkeypatch, page, api, private):
    def urlopen(request, timeout=None):
        if "/api/" in request.full_url:
            return _Response(api, json.dumps({"metadata": {"isPrivate": False}}).encode())
        return _Response(page)
    monkeypatch.setattr(vk.urllib.request, "urlopen", urlopen)
    ledger, out = _ledger(tmp_path), tmp_path / "receipt.json"
    assert _receipt(tmp_path, ledger, out) == 1
    assert vk.ledger_rows(ledger.read_text(encoding="utf-8"))[-1]["verdict"] == "NOT-PUBLIC"


def test_both_cli_forms_read_and_write_text_as_utf8(run, tmp_path, monkeypatch):
    run_dir, _, _ = run
    _kaggle(monkeypatch)
    seen = []
    real_read, real_write = Path.read_text, Path.write_text

    def read_text(self, *args, **kwargs):
        seen.append(("read", self.name, kwargs.get("encoding")))
        return real_read(self, *args, **kwargs)

    def write_text(self, *args, **kwargs):
        seen.append(("write", self.name, kwargs.get("encoding")))
        return real_write(self, *args, **kwargs)
    ledger = _ledger(tmp_path)
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "write_text", write_text)
    _receipt(tmp_path, ledger, tmp_path / "receipt.json")
    vk.main([str(run_dir), "--declaration", str(DECLARATION), "--out", str(tmp_path / "v.json")])
    assert ("write", "receipt.json", "utf-8") in seen and ("write", "v.json", "utf-8") in seen
    assert ("read", "declaration.json", "utf-8") in seen
    assert all(encoding == "utf-8" for *_, encoding in seen), seen


@pytest.mark.parametrize("drop", ["--authorized", "--public-version", "--out", "--ledger"])
def test_receipt_cli_needs_every_option(tmp_path, monkeypatch, drop):
    _kaggle(monkeypatch)
    ledger = _ledger(tmp_path)
    before = ledger.read_text(encoding="utf-8")
    opts = {"--authorized": "2026-10-25", "--public-version": "4", "--out": str(tmp_path / "r.json"),
            "--ledger": str(ledger)}
    with pytest.raises(SystemExit) as stop:
        vk.main(["receipt", f"owner/{SLUG}", *[x for k, v in opts.items() if k != drop for x in (k, v)]])
    assert stop.value.code == 2 and ledger.read_text(encoding="utf-8") == before


def test_receipt_cli_reads_the_public_version_as_a_number(tmp_path, monkeypatch):
    _kaggle(monkeypatch)
    out = tmp_path / "receipt.json"
    _receipt(tmp_path, _ledger(tmp_path), out)
    assert json.loads(out.read_text(encoding="utf-8"))["public_version"] == 4


def test_cli_reads_its_arguments_from_the_command_line_when_none_are_passed(tmp_path, monkeypatch):
    _kaggle(monkeypatch)
    ledger, out = _ledger(tmp_path), tmp_path / "receipt.json"
    monkeypatch.setattr(sys, "argv", ["verify_kaggle_run.py", "receipt", f"owner/{SLUG}", "--authorized",
                                      "2026-10-25", "--public-version", "4", "--out", str(out), "--ledger", str(ledger)])
    assert vk.main() == 0 and json.loads(out.read_text(encoding="utf-8"))["public_version"] == 4


# ------------------------------------------------------------------ verify form


def test_verify_cli_writes_to_the_edition_folder_by_default_and_appends_nothing_without_a_ledger(
        run, tmp_path, monkeypatch, capsys):
    run_dir, _, _ = run
    monkeypatch.setattr(vk, "ROOT", tmp_path)
    assert vk.main([str(run_dir), "--declaration", str(DECLARATION)]) == 0
    out = tmp_path / "docs" / "kaggle-runs" / "r50v5" / "verification.json"
    text = out.read_text(encoding="utf-8")
    assert json.loads(text)["verdict"] == "VERIFIED-REMOTE"
    assert text == json.dumps(json.loads(text), indent=1) + "\n"  # the committed layout
    assert json.loads(capsys.readouterr().out) == json.loads(text)
    assert not list(tmp_path.rglob("LEDGER.md"))


def test_verify_cli_exits_1_on_a_failed_run_and_records_it(run, tmp_path):
    run_dir, _, _ = run
    (run_dir / "history.jsonl").unlink()
    ledger, out = _ledger(tmp_path), tmp_path / "v.json"
    code = vk.main([str(run_dir), "--declaration", str(DECLARATION), "--out", str(out), "--ledger", str(ledger)])
    assert code == 1 and json.loads(out.read_text(encoding="utf-8"))["verdict"] == "FAILED"
    row = vk.ledger_rows(ledger.read_text(encoding="utf-8"))[-1]
    assert row["verdict"] == "FAILED" and row["evidence"] == "r50v5/v.json"


def test_verify_cli_passes_the_notebook_and_images_through(run, tmp_path, monkeypatch):
    run_dir, _, _ = run
    elsewhere = tmp_path / "executed-elsewhere.ipynb"
    (run_dir / "executed.ipynb").replace(elsewhere)
    seen = {}

    def local_check(run_dir_, manifest, declaration, images):
        seen["images"] = images
        return "PASS"
    monkeypatch.setattr(vk, "local_onnx_check", local_check)
    out = tmp_path / "v.json"
    code = vk.main([str(run_dir), "--declaration", str(DECLARATION), "--notebook", str(elsewhere),
                    "--images", str(tmp_path), "--kernel-version", "7", "--code-commit", "abcdef0123", "--out",
                    str(out)])
    result = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and result["verdict"] == "VERIFIED" and Path(seen["images"]) == tmp_path
    assert result["kernel_version"] == 7 and result["code_commit"] == "abcdef0123"


def test_verify_cli_needs_a_declaration(run):
    run_dir, _, _ = run
    with pytest.raises(SystemExit) as stop:
        vk.main([str(run_dir)])
    assert stop.value.code == 2
