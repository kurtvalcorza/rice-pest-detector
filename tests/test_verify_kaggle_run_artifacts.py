"""R18: a Kaggle run is verified only when every artifact it must ship is recorded and its hash matches.

The rule, stated without the code: best.pt and model.onnx are required outputs of every run; a run whose
run_summary.json leaves one of them out, records it as null, or records a hash the file on disk does not
have, must not get a verified verdict (VERIFIED or VERIFIED-REMOTE). Reuses the synthetic `run` fixture of
tests/test_verify_kaggle_run.py (read-only), which builds a run that verifies.
"""

import json
import socket

import pytest

import tools.verify_kaggle_run as vk

pytest.importorskip("pycocotools")

from test_verify_kaggle_run import perfect, run  # noqa: F401  (fixtures)

REQUIRED_ARTIFACTS = ("best.pt", "model.onnx")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args, **_kwargs):
        raise RuntimeError("network access in an offline test")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def _edit_summary(run_dir, change) -> None:
    path = run_dir / "run_summary.json"
    summary = json.loads(path.read_text())
    change(summary)
    path.write_text(json.dumps(summary))


def _is_verified(run_dir, decl) -> bool:
    """No crash is caught here: a verify() that raises fails the test instead of counting as "not verified"."""
    return vk.verify(run_dir, decl)["verdict"] in vk.VERIFIED_VERDICTS


def test_the_fixture_run_verifies(run):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    assert _is_verified(run_dir, decl)


@pytest.mark.parametrize("name", REQUIRED_ARTIFACTS)
def test_recorded_hash_that_differs_does_not_verify(run, name):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    _edit_summary(run_dir, lambda s: s["artifacts"][name].update(sha256="f" * 64))
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED" and result["artifacts"][name] == "MISMATCH"


@pytest.mark.parametrize("name", REQUIRED_ARTIFACTS)
def test_file_changed_on_disk_does_not_verify(run, name):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    (run_dir / name).write_bytes(b"swapped after the run")
    assert vk.verify(run_dir, decl)["verdict"] == "FAILED"


@pytest.mark.parametrize("name", REQUIRED_ARTIFACTS)
def test_null_artifact_record_does_not_verify(run, name):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    _edit_summary(run_dir, lambda s: s["artifacts"].update({name: None}))
    assert not _is_verified(run_dir, decl)


def test_summary_without_the_onnx_entry_does_not_verify(run):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    _edit_summary(run_dir, lambda s: s["artifacts"].pop("model.onnx"))
    assert not _is_verified(run_dir, decl)


@pytest.mark.parametrize("change", [lambda a: a.update({"model.onnx": None}), lambda a: a.pop("model.onnx")],
                         ids=["null", "missing"])
def test_unrecorded_onnx_is_reported_failed_not_raised(run, change):  # noqa: F811  (fixture imported above)
    """F5 and its null form: verify() returns FAILED and names the entry, instead of raising."""
    run_dir, decl, _ = run
    _edit_summary(run_dir, lambda s: change(s["artifacts"]))
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED"
    assert any("model.onnx" in f and "run_summary.json" in f for f in result["findings"]), result["findings"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="R18 weak spot: verify() checks hashes only for the entries run_summary.json "
                                        "lists (tools/verify_kaggle_run.py:162-166), so a summary that omits best.pt "
                                        "still verifies")
def test_summary_without_the_checkpoint_entry_does_not_verify(run):  # noqa: F811  (fixture imported above)
    run_dir, decl, _ = run
    _edit_summary(run_dir, lambda s: s["artifacts"].pop("best.pt"))
    assert not _is_verified(run_dir, decl)
