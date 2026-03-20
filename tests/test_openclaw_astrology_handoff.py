from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_openclaw_astrology_handoff_dry_run_builds_pipeline_input(tmp_path: Path) -> None:
    request_id = "req_openclaw_dry_run"
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(PROJECT_ROOT / "tools" / "openclaw_astrology_handoff.py"),
            "--name",
            "栗靖然",
            "--birth-date",
            "1999-11-17",
            "--birth-time",
            "04:30",
            "--location-name",
            "昆明",
            "--question",
            "请做一份完整测试解读",
            "--request-id",
            request_id,
            "--out-root",
            str(tmp_path),
            "--dry-run",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr

    receipt = json.loads(proc.stdout)
    request_dir = tmp_path / request_id
    pipeline_input = json.loads((request_dir / "pipeline_input.json").read_text(encoding="utf-8"))
    request_context = json.loads((request_dir / "request_context.json").read_text(encoding="utf-8"))

    assert receipt["dry_run"] is True
    assert pipeline_input["name"] == "栗靖然"
    assert pipeline_input["birth"]["time"] == "04:30:00"
    assert pipeline_input["birth"]["location"]["name"]
    assert pipeline_input["birth"]["location"]["lat"] is not None
    assert pipeline_input["birth"]["location"]["lon"] is not None
    assert pipeline_input["meta"]["interaction_language"] == "zh-CN"
    assert pipeline_input["meta"]["report_language"] == "zh-CN"
    assert request_context["request_id"] == request_id
    assert request_context["reader_mode"] == "all"
    assert request_context["interaction_language"] == "zh-CN"
    assert request_context["report_language"] == "zh-CN"
    assert receipt["report_user_visible_docx"].endswith("report_user_visible.docx")


def test_openclaw_astrology_handoff_detects_english_report_language(tmp_path: Path) -> None:
    request_id = "req_openclaw_en_dry_run"
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(PROJECT_ROOT / "tools" / "openclaw_astrology_handoff.py"),
            "--name",
            "Li Jingran",
            "--birth-date",
            "1999-11-17",
            "--birth-time",
            "04:30",
            "--location-name",
            "Kunming",
            "--question",
            "Please produce a complete reading focused on career and relationships.",
            "--request-id",
            request_id,
            "--out-root",
            str(tmp_path),
            "--dry-run",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr

    request_dir = tmp_path / request_id
    pipeline_input = json.loads((request_dir / "pipeline_input.json").read_text(encoding="utf-8"))
    request_context = json.loads((request_dir / "request_context.json").read_text(encoding="utf-8"))

    assert pipeline_input["meta"]["interaction_language"] == "en-US"
    assert pipeline_input["meta"]["report_language"] == "en-US"
    assert request_context["interaction_language"] == "en-US"
    assert request_context["report_language"] == "en-US"
