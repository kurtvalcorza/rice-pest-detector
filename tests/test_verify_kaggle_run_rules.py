"""Rules of the Kaggle run checker that the mutation run found unchecked (tools/verify_kaggle_run.py).

Each test states one rule of the checker's observable output: the verdict, the findings, the recorded fields,
the ledger text and the receipt. Synthetic runs only; reuses the `run` fixture of tests/test_verify_kaggle_run.py.
"""

import datetime
import json
import re
import types
from pathlib import Path

import pytest

import tools.verify_kaggle_run as vk
from tools import build_notebook as bn

pytest.importorskip("pycocotools")

from test_verify_kaggle_run import LEDGER, VARIANT, _Response, perfect, run  # noqa: F401  (fixtures)

# The fixtures imported above are parameters of the tests below.
# ruff: noqa: F811

ROW_KEYS = ("date", "edition", "version", "commit", "source", "gpu", "time", "verdict", "evidence")


def _edit(run_dir: Path, name: str, change) -> None:
    path = run_dir / name
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def _strings(findings) -> bool:
    return all(isinstance(f, str) and f for f in findings)


# ------------------------------------------------------------------ number equality


def test_equal_holds_within_the_exact_margin_and_on_its_edge():
    assert vk._equal(0.0, vk.EXACT) and vk._equal({"a": 1.0}, {"a": 1.0 + vk.EXACT / 2})
    assert not vk._equal(0.0, 3 * vk.EXACT)


def test_equal_compares_other_values_by_equality():
    assert vk._equal("x", "x") and vk._equal(None, None)
    assert not vk._equal("x", "y")


def test_equal_never_matches_a_dict_with_a_number_or_a_number_with_text():
    assert not vk._equal({"a": 1}, 1)
    assert not vk._equal(1, {"a": 1})
    assert not vk._equal(1, "1")
    assert not vk._equal({"a": 1}, {"a": 1, "b": 2})


# ------------------------------------------------------------------ recomputed numbers (independent oracle)


def _val_detections(change=lambda c: c, score=0.9, threshold=0.48) -> dict:
    coco = json.loads((bn.DATA_DIR / "annotations_val.json").read_text(encoding="utf-8"))
    files = {img["id"]: img["file_name"] for img in coco["images"]}
    images = {i: [] for i in files}
    for a in coco["annotations"]:
        images[a["image_id"]].append({"category_id": change(a["category_id"]), "score": score, "bbox": a["bbox"]})
    return {"threshold": threshold, "score_floor": 0.0,
            "images": [{"image_id": i, "file": files[i], "detections": d} for i, d in images.items()]}


@pytest.fixture(scope="module")
def manifest():
    return json.loads((bn.DATA_DIR / "split_manifest.json").read_text(encoding="utf-8"))


def test_detections_equal_to_the_ground_truth_score_perfectly(manifest):
    numbers = vk.recompute(_val_detections(), manifest)
    assert numbers["map50_species"] == pytest.approx(1.0) and numbers["map50_four_class"] == pytest.approx(1.0)
    assert set(numbers["map50_by_class"]) == {"RBB_FEMALE", "RBB_MALE", "WSB_FEMALE", "WSB_MALE"}
    assert all(v == pytest.approx(1.0) for v in numbers["map50_by_class"].values())
    assert numbers["count_accuracy"] == 1.0 and numbers["mae"] == {"rbb": 0.0, "wsb": 0.0}
    assert numbers["wsb30_mae"] == 0.0 and numbers["wsb30_images"] > 0
    assert numbers["count_accuracy_no_detection_baseline"] < 1.0


def test_species_map_groups_the_sexes_and_four_class_map_does_not(manifest):
    swapped = {1: 2, 2: 1, 3: 4, 4: 3}  # every box labelled with the other sex of the same species
    numbers = vk.recompute(_val_detections(change=swapped.get), manifest)
    assert numbers["map50_species"] == pytest.approx(1.0)
    assert numbers["map50_four_class"] < 0.5
    assert numbers["count_accuracy"] == 1.0  # counts are per species


def test_a_detection_scored_exactly_at_the_threshold_is_counted(manifest):
    numbers = vk.recompute(_val_detections(score=0.5, threshold=0.5), manifest)
    assert numbers["count_accuracy"] == 1.0


# ------------------------------------------------------------------ comparison with the record


def test_comparison_rows_report_tolerances_and_the_fixed_rows(run):
    _, _, summary = run
    rows = {r["metric"]: r for r in vk.compare(VARIANT, summary)}
    assert rows["onnx_bytes"]["tolerance"] == "±1%"
    assert rows["count_accuracy"]["tolerance"] == vk.TOLERANCE["count_accuracy"]
    assert rows["count_accuracy_no_detection_baseline"] == {
        "metric": "count_accuracy_no_detection_baseline",
        "kaggle": summary["validation"]["count_accuracy_no_detection_baseline"], "recorded": vk.BASELINE,
        "tolerance": "exact to 3 places", "verdict": "WITHIN"}
    assert rows["best_epoch"] == {"metric": "best_epoch", "kaggle": 2, "recorded": 1,
                                  "tolerance": "recorded, not compared", "verdict": "RECORDED"}


def test_a_no_detection_baseline_off_the_record_is_outside(run, monkeypatch):
    _, _, summary = run
    monkeypatch.setattr(vk, "BASELINE", round(vk.BASELINE + 0.001, 3))
    rows = {r["metric"]: r for r in vk.compare(VARIANT, summary)}
    assert rows["count_accuracy_no_detection_baseline"]["verdict"] == "OUTSIDE"


# ------------------------------------------------------------------ verify(): notebook, outputs, summary fields


def test_result_names_the_kernel_and_both_sides_of_source_and_lock(run):
    run_dir, decl, _ = run
    result = vk.verify(run_dir, decl)
    assert result["kernel"] == decl["kaggle"]["id"]
    assert result["source"]["declared"] == decl["cell_sources_sha256"] == result["source"]["observed"]
    assert result["lock"]["declared"] == decl["lock"]["sha256"] == result["lock"]["observed"]


def test_a_run_without_its_executed_notebook_fails_and_says_so(run):
    run_dir, decl, _ = run
    (run_dir / "executed.ipynb").unlink()
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED" and "executed notebook missing" in result["findings"]
    assert result["source"]["observed"] is None and result["errors_in_executed_notebook"] is None
    assert _strings(result["findings"])


def test_a_named_notebook_that_does_not_exist_fails_instead_of_raising(run, tmp_path):
    run_dir, decl, _ = run
    result = vk.verify(run_dir, decl, notebook=tmp_path / "no-such.ipynb")
    assert result["verdict"] == "FAILED" and "executed notebook missing" in result["findings"]


def test_a_notebook_named_outside_the_run_folder_is_the_one_checked(run, tmp_path):
    run_dir, decl, _ = run
    elsewhere = tmp_path / "kept-apart.ipynb"
    (run_dir / "executed.ipynb").replace(elsewhere)
    result = vk.verify(run_dir, decl, notebook=elsewhere)
    assert result["source"]["match"] and result["verdict"] == "VERIFIED-REMOTE", result["findings"]


def test_an_output_missing_from_the_run_is_named(run):
    run_dir, decl, _ = run
    (run_dir / "history.jsonl").unlink()
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED"
    assert any("missing outputs" in f and "history.jsonl" in f for f in result["findings"]), result["findings"]


def test_a_summary_without_environment_runtime_or_durations_fails_without_raising(run):
    run_dir, decl, _ = run

    def strip(s):
        for key in ("environment", "runtime", "durations_s"):
            s.pop(key)
    _edit(run_dir, "run_summary.json", strip)
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED" and result["gpu"] == "" and result["training_seconds"] is None
    assert result["lock"]["observed"] is None and not result["lock"]["match"]


def test_a_run_status_other_than_pass_fails_and_quotes_the_status(run):
    run_dir, decl, _ = run
    _edit(run_dir, "run_summary.json", lambda s: s.update(status="ERROR"))
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED" and "run status 'ERROR'" in result["findings"]


def test_recomputed_mismatch_names_only_the_numbers_that_differ(run):
    run_dir, decl, _ = run
    _edit(run_dir, "run_summary.json",
          lambda s: s["validation"].update(count_accuracy=s["validation"]["count_accuracy"] - 0.01))
    result = vk.verify(run_dir, decl)
    found = [f for f in result["findings"] if f.startswith("recomputed numbers differ")]
    assert len(found) == 1 and found[0].split(": ", 1)[1].split(", ") == ["count_accuracy"]


def test_every_finding_is_text(run):
    run_dir, decl, _ = run
    (run_dir / "executed.ipynb").unlink()
    _edit(run_dir, "run_summary.json", lambda s: s.update(status="ERROR"))
    _edit(run_dir, "reload_check.json", lambda r: r.update(max_score_diff=0.5))
    result = vk.verify(run_dir, decl)
    assert result["verdict"] == "FAILED" and _strings(result["findings"]), result["findings"]


# ------------------------------------------------------------------ reload report boundaries


def _reload_problems(run_dir: Path, decl: dict, manifest: dict) -> list:
    summary = json.loads((run_dir / "run_summary.json").read_text())
    return vk.reload_problems(run_dir, summary, manifest, decl)


@pytest.mark.parametrize("change", [
    lambda r: r.update(detections_compared=1),
    lambda r: r.update(min_iou=r["iou_min"]),
    lambda r: r.update(max_score_diff=r["score_diff_max"]),
], ids=["one-detection", "iou-on-the-limit", "score-on-the-limit"])
def test_a_reload_report_on_its_limits_holds_up(run, manifest, change):
    run_dir, decl, _ = run
    _edit(run_dir, "reload_check.json", change)
    _edit(run_dir, "run_summary.json", lambda s: s["reload_check"].update(
        detections_compared=json.loads((run_dir / "reload_check.json").read_text())["detections_compared"]))
    assert _reload_problems(run_dir, decl, manifest) == []


def test_a_failed_reload_verdict_without_listed_failures_is_a_problem(run, manifest):
    run_dir, decl, _ = run
    _edit(run_dir, "reload_check.json", lambda r: r.update(verdict="FAIL"))
    _edit(run_dir, "run_summary.json", lambda s: s["reload_check"].update(verdict="FAIL"))
    assert any("verdict 'FAIL'" in p for p in _reload_problems(run_dir, decl, manifest))


def test_a_score_difference_above_the_limit_is_a_problem_naming_both_values(run, manifest):
    run_dir, decl, _ = run
    _edit(run_dir, "reload_check.json", lambda r: r.update(max_score_diff=0.5))
    problems = _reload_problems(run_dir, decl, manifest)
    assert problems == [f"max score difference 0.5 above {vk.RELOAD_TOLERANCES['score_diff_max']}"]


# ------------------------------------------------------------------ local ONNX check (runtime stubbed)


@pytest.fixture
def local_check(run, monkeypatch):
    """A run with the notebook's ONNX detections on disk, and an ONNX runtime stand-in that returns `ours`."""
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    run_dir, decl, _ = run
    theirs = [[{"class_id": 0, "score": 0.8, "x0": 10.0, "y0": 10.0, "x1": 50.0, "y1": 60.0}]
              for _ in range(vk.kd.RELOAD_PHOTOS)]
    (run_dir / "reload_onnx_detections.json").write_text(json.dumps(theirs), encoding="utf-8")
    state = {"ours": json.loads(json.dumps(theirs)), "calls": []}

    def onnx_detect(model_path, records, image_root, size, threshold):
        state["calls"].append((model_path, records, image_root, size, threshold))
        return state["ours"]
    monkeypatch.setattr(vk.kd, "onnx_detect", onnx_detect)
    return run_dir, decl, state


def test_local_onnx_check_runs_the_downloaded_model_on_the_reload_photos(local_check, manifest, tmp_path):
    run_dir, decl, state = local_check
    assert vk.local_onnx_check(run_dir, manifest, decl, str(tmp_path)) == "PASS"
    edition = bn.kaggle_edition(VARIANT, decl["model"]["revision"])
    (model_path, records, image_root, size, threshold), = state["calls"]
    assert model_path == run_dir / "model.onnx" and image_root == tmp_path
    assert records == [r for r in manifest["images"] if r["split"] == "val"][:vk.kd.RELOAD_PHOTOS]
    assert size == edition["input_size"] and threshold == edition["threshold"]


def test_local_onnx_check_fails_on_a_score_difference_for_an_enforcing_edition(local_check, manifest, tmp_path):
    run_dir, decl, state = local_check
    assert bn.kaggle_edition(VARIANT)["score_tolerance_enforced"]
    state["ours"][0][0]["score"] += 0.05
    assert vk.local_onnx_check(run_dir, manifest, decl, tmp_path) == "FAIL"


def test_local_onnx_check_compares_with_the_notebooks_detections(local_check, manifest, tmp_path):
    run_dir, decl, state = local_check
    state["ours"][3] = []
    assert vk.local_onnx_check(run_dir, manifest, decl, tmp_path) == "FAIL"


def test_a_passing_local_check_makes_the_run_verified(local_check, tmp_path):
    run_dir, decl, state = local_check
    result = vk.verify(run_dir, decl, images=tmp_path)
    assert result["local_onnx_check"] == "PASS" and result["verdict"] == "VERIFIED", result["findings"]
    assert state["calls"][0][0] == run_dir / "model.onnx"


def test_a_failed_local_check_fails_the_run(local_check, tmp_path):
    run_dir, decl, state = local_check
    state["ours"][0] = []
    result = vk.verify(run_dir, decl, images=tmp_path)
    assert result["local_onnx_check"] == "FAIL" and result["verdict"] == "FAILED"
    assert "local ONNX check failed" in result["findings"] and _strings(result["findings"])


# ------------------------------------------------------------------ ledger


def test_ledger_rows_skips_the_header_and_names_every_column():
    assert vk.ledger_rows(LEDGER) == []
    rows = vk.ledger_rows(LEDGER + "| 2026-10-22 | e | 2 | b | abc… | Tesla T4 | 6.4 h | VERIFIED | x.json |\n")
    assert rows == [dict(zip(ROW_KEYS, ["2026-10-22", "e", "2", "b", "abc…", "Tesla T4", "6.4 h", "VERIFIED",
                                        "x.json"], strict=True))]


def test_a_missing_ledger_is_refused_as_having_no_header(tmp_path):
    with pytest.raises(ValueError):
        vk.append_ledger(tmp_path / "LEDGER.md", dict.fromkeys(ROW_KEYS, "x"))
    assert not (tmp_path / "LEDGER.md").exists()


def test_a_row_appended_to_a_ledger_without_a_final_newline_starts_its_own_line(tmp_path):
    ledger = tmp_path / "LEDGER.md"
    ledger.write_text(LEDGER.rstrip("\n"), encoding="utf-8")
    vk.append_ledger(ledger, dict(zip(ROW_KEYS, ["2026-12-20", "e", "1", "c", "s…", "g", "t", "VERIFIED", "x"],
                                      strict=True)))
    assert ledger.read_text(encoding="utf-8") == (LEDGER + "| 2026-12-20 | e | 1 | c | s… | g | t | VERIFIED | x |\n")


def _spy_text_io(monkeypatch) -> list:
    """Records the encoding and newline of every text read and every text write or append through pathlib."""
    seen = []
    real_read, real_open = Path.read_text, Path.open

    def read_text(self, *args, **kwargs):
        seen.append(("read", kwargs.get("encoding"), None))
        return real_read(self, *args, **kwargs)

    def open_(self, mode="r", *args, **kwargs):
        if "b" not in mode and mode != "r":  # read_text opens with "r" itself; it is recorded above
            seen.append(("open", kwargs.get("encoding"), kwargs.get("newline")))
        return real_open(self, mode, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "open", open_)
    return seen


def test_the_ledger_is_read_and_appended_as_utf8_with_lf_whatever_the_locale(tmp_path, monkeypatch):
    ledger = tmp_path / "LEDGER.md"
    ledger.write_text(LEDGER, encoding="utf-8")
    seen = _spy_text_io(monkeypatch)
    vk.append_ledger(ledger, dict.fromkeys(ROW_KEYS, "…"))
    assert seen == [("read", "utf-8", None), ("open", "utf-8", "\n")]


def test_the_checker_reads_every_text_file_as_utf8(run, monkeypatch):
    run_dir, decl, _ = run
    seen = _spy_text_io(monkeypatch)
    vk.verify(run_dir, decl)
    assert seen and all(encoding == "utf-8" for _, encoding, _ in seen), seen


def test_the_local_onnx_check_reads_the_notebook_detections_as_utf8(local_check, manifest, tmp_path, monkeypatch):
    run_dir, decl, _ = local_check
    seen = _spy_text_io(monkeypatch)
    assert vk.local_onnx_check(run_dir, manifest, decl, str(tmp_path)) == "PASS"
    assert ("read", "utf-8", None) in seen and all(encoding == "utf-8" for _, encoding, _ in seen), seen


def test_ledger_row_defaults_when_the_run_left_fields_out():
    row = vk._row({"variant": VARIANT, "source": {"observed": None}, "verdict": "FAILED"}, "e/v.json")
    assert {k: row[k] for k in ("version", "commit", "source", "gpu", "time")} == {
        "version": "?", "commit": "?", "source": "none…", "gpu": "?", "time": "?"}


def test_ledger_row_keeps_the_gpu_and_rounds_hours_to_one_place():
    row = vk._row({"variant": VARIANT, "source": {"observed": "a" * 64}, "verdict": "VERIFIED", "gpu": "Tesla T4",
                   "training_seconds": 180, "kernel_version": 4, "code_commit": "0123456789"}, "e/v.json")
    assert row["gpu"] == "Tesla T4" and row["time"] == "0.1 h" and row["version"] == 4 and row["commit"] == "0123456"


def test_ledger_row_is_dated_in_utc(monkeypatch):
    late_utc = datetime.datetime(2026, 12, 31, 23, 30, tzinfo=datetime.UTC)

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return late_utc if tz is datetime.UTC else datetime.datetime(2027, 1, 1, 7, 30)
    monkeypatch.setattr(vk, "datetime", types.SimpleNamespace(datetime=Clock, UTC=datetime.UTC))
    row = vk._row({"variant": VARIANT, "source": {"observed": None}, "verdict": "FAILED"}, "e/v.json")
    assert row["date"] == "2026-12-31" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"])


# ------------------------------------------------------------------ edition status


def test_a_row_recording_a_shorter_source_prefix_is_current():
    decl = json.loads((bn.committed_path(VARIANT).parent / "declaration.json").read_text(encoding="utf-8"))
    rows = f"| 2026-10-22 | {VARIANT} | 2 | b | {decl['cell_sources_sha256'][:8]}… | T4 | 6 h | VERIFIED | v.json |\n"
    status = vk.edition_status(LEDGER + rows, decl)
    assert status["state"] == "verified" and len(status["current"]) == 1 and status["history"] == []


# ------------------------------------------------------------------ receipt


def _fake_kaggle(monkeypatch, api_status=200, body=None):
    seen = []

    def urlopen(request, timeout=None):
        seen.append(timeout)
        if "/api/" in request.full_url:
            payload = json.dumps({"metadata": {"isPrivate": False}}).encode() if body is None else body
            return _Response(api_status, payload)
        return _Response(200)
    monkeypatch.setattr(vk.urllib.request, "urlopen", urlopen)
    return seen


def _verified_ledger(tmp_path, variant=VARIANT) -> Path:
    ledger = tmp_path / "LEDGER.md"
    ledger.write_text(LEDGER + f"| 2026-10-22 | {variant} | 2 | b | abc… | Tesla T4 | 6.4 h | VERIFIED | v.json |\n",
                      encoding="utf-8")
    return ledger


def test_requests_never_wait_without_a_time_limit(tmp_path, monkeypatch):
    seen = _fake_kaggle(monkeypatch)
    vk.receipt(f"owner/{bn.KAGGLE_VARIANTS[VARIANT]['slug']}", _verified_ledger(tmp_path), "2026-10-25", 2)
    assert len(seen) == 2 and all(isinstance(t, (int, float)) and t > 0 for t in seen)


def test_receipt_records_its_fields(tmp_path, monkeypatch):
    _fake_kaggle(monkeypatch)
    ref = f"owner/{bn.KAGGLE_VARIANTS[VARIANT]['slug']}"
    rec = vk.receipt(ref, _verified_ledger(tmp_path), "2026-10-25", 2)
    assert rec["ref"] == ref and rec["new_version_created"] is False
    assert rec["authorized_by"].startswith("owner, 2026-10-25")


@pytest.mark.parametrize("status, body", [(200, b"not json"), (202, None)], ids=["unreadable", "not-200"])
def test_an_api_answer_that_is_not_a_readable_200_leaves_the_private_flag_unknown(tmp_path, monkeypatch,
                                                                                  status, body):
    _fake_kaggle(monkeypatch, api_status=status, body=body)
    rec = vk.receipt(f"owner/{bn.KAGGLE_VARIANTS[VARIANT]['slug']}", _verified_ledger(tmp_path), "2026-10-25", 2)
    assert rec["anonymous_api_is_private"] is None


def test_an_unknown_edition_is_refused_with_value_error(tmp_path, monkeypatch):
    _fake_kaggle(monkeypatch)
    with pytest.raises(ValueError):
        vk.receipt("owner/not-an-edition", _verified_ledger(tmp_path), "2026-10-25", 2)


def test_a_private_edition_receipt_says_its_metadata_is_not_yet_public(tmp_path, monkeypatch):
    _fake_kaggle(monkeypatch)
    monkeypatch.setitem(bn.KAGGLE_VARIANTS, VARIANT, {**bn.KAGGLE_VARIANTS[VARIANT], "public": False})
    rec = vk.receipt(f"owner/{bn.KAGGLE_VARIANTS[VARIANT]['slug']}", _verified_ledger(tmp_path), "2026-10-25", 1)
    assert rec["metadata_updated"].startswith("not yet")
