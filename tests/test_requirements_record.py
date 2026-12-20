"""The requirements record (docs/requirements.md) is valid and holds the README's gates."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs" / "requirements.md"


def _tool():
    spec = importlib.util.spec_from_file_location("requirements_record", ROOT / "tools" / "requirements_record.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gates():
    tool = _tool()
    return tool, tool.parse_gates(tool.extract_block(RECORD.read_text(encoding="utf-8")))


def test_record_passes_check():
    assert _tool().check_text(RECORD.read_text(encoding="utf-8")) == []


def test_record_holds_the_readme_gates():
    _, gates = _gates()
    assert [g["id"] for g in gates] == [
        "species-map50-test", "count-accuracy-test",
        "sex-map50-rbb-female-test", "sex-map50-rbb-male-test",
        "sex-map50-wsb-female-test", "sex-map50-wsb-male-test",
        "onnx-size", "parity-iou", "parity-score-delta", "parity-unmatched", "cpu-latency",
        "field-validation", "wording-review", "data-protection", "phone-latency",
    ]
    by_id = {g["id"]: g for g in gates}
    assert (by_id["species-map50-test"]["op"], by_id["species-map50-test"]["threshold"]) == (">=", 0.80)
    assert (by_id["count-accuracy-test"]["op"], by_id["count-accuracy-test"]["threshold"]) == (">=", 0.80)
    assert all(by_id[f"sex-map50-{c}-test"]["threshold"] == 0.70 for c in
               ("rbb-female", "rbb-male", "wsb-female", "wsb-male"))
    assert (by_id["onnx-size"]["op"], by_id["onnx-size"]["threshold"]) == ("<=", 200)
    assert by_id["parity-iou"]["threshold"] == 0.99
    assert by_id["parity-score-delta"]["threshold"] == 0.001
    assert by_id["parity-unmatched"]["threshold"] == 0
    assert (by_id["cpu-latency"]["op"], by_id["cpu-latency"]["threshold"]) == ("<=", 5)


def test_blocking_matches_the_done_section():
    _, gates = _gates()
    non_blocking = {g["id"] for g in gates if not g["blocking"]}
    assert non_blocking == {
        "sex-map50-rbb-female-test", "sex-map50-rbb-male-test",
        "sex-map50-wsb-female-test", "sex-map50-wsb-male-test",
        "field-validation", "wording-review", "data-protection", "phone-latency",
    }


def test_every_gate_is_fixed_from_the_first_public_readme():
    _, gates = _gates()
    for gate in gates:
        ref = gate["fixed_from"]
        assert (ref["file"], ref["commit"], str(ref["date"])) == ("README.md", "1febbb9", "2026-10-18"), gate["id"]
