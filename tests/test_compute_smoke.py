from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_compute_smoke_pipeline_receipt(tmp_path: Path) -> None:
    golden = json.loads((PROJECT_ROOT / "tests" / "goldens" / "compute_expected_structure.json").read_text(encoding="utf-8"))
    out_dir = tmp_path / "compute-smoke"

    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(PROJECT_ROOT / "pipeline_runner.py"),
            "--input",
            str(PROJECT_ROOT / "tests" / "sample_input.json"),
            "--out",
            str(out_dir),
            "--skip-reader",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr

    receipt = json.loads((out_dir / "pipeline_receipt.json").read_text(encoding="utf-8"))
    chart = json.loads((out_dir / "chart.json").read_text(encoding="utf-8"))
    state = json.loads((out_dir / "reading_state.json").read_text(encoding="utf-8"))
    payload_text = (out_dir / "reader_payload.md").read_text(encoding="utf-8")

    for key in golden["receipt_keys"]:
        assert key in receipt, f"missing receipt key: {key}"
    for key in golden["chart_keys"]:
        assert key in chart, f"missing chart key: {key}"
    for key in golden["divisional_keys"]:
        assert key in chart["divisional"], f"missing divisional key: {key}"

    assert receipt["compute_ok"] is True
    assert receipt["reader_ok"] is False
    assert receipt["errors"] == []
    assert state["status"] == "computed"
    assert "python reader_runner.py" in payload_text
    assert "manual copy-paste handoff" in payload_text
    assert "INTERACTION_LANGUAGE: en-US" in payload_text
    assert "REPORT_LANGUAGE: en-US" in payload_text
    assert "## TRANSIT_EPHEMERIS_POLICY" in payload_text
    assert "EPHEMERIS_VISUAL_REF:" in payload_text
    assert chart["facts"]["divisional_chart_inventory"], "canonical divisional inventory should not be empty"
    present_ids = {item["canonical_id"] for item in chart["facts"]["divisional_chart_inventory"] if item["source_present"]}
    assert {"D8", "D9", "D10"}.issubset(present_ids)
    assert chart["facts"]["shadbala_summary"]["available"] is True
    assert "## Canonical Divisional Chart Inventory" in payload_text
    assert "## Shadbala Summary" in payload_text
    assert "No strong named Yoga is available in the current compute facts." in payload_text
