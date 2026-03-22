from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from web_app import (  # noqa: E402
    build_status_snapshot,
    create_artifact_token,
    load_web_config,
    verify_artifact_token,
    write_json,
)


def make_config(tmp_path: Path):
    return load_web_config(
        env={
            "WEB_AUTH_ENABLED": "1",
            "WEB_LOGIN_PASSWORD": "test-password",
            "WEB_SESSION_SECRET": "test-secret",
            "WEB_OUT_ROOT": str(tmp_path / "requests"),
            "WEB_PUBLIC_BASE_URL": "https://example.test",
        },
        env_file_path=str(tmp_path / ".missing.env"),
    )


def test_artifact_token_roundtrip(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    artifact_rel = Path("pipeline_output/e2e_acceptance_report.md")
    token = create_artifact_token(config, "req_demo", artifact_rel)

    assert verify_artifact_token(config, token, "req_demo", artifact_rel) is True
    assert verify_artifact_token(config, token, "req_other", artifact_rel) is False
    assert verify_artifact_token(config, token, "req_demo", Path("pipeline_output/report_user_visible.md")) is False


def test_status_snapshot_uses_signed_artifact_urls_and_friendly_failure_copy(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    request_id = "req_demo"
    request_dir = config.out_root / request_id
    pipeline_dir = request_dir / "pipeline_output"
    pipeline_dir.mkdir(parents=True, exist_ok=True)

    (pipeline_dir / "report_user_visible.md").write_text("# report\n", encoding="utf-8")
    (pipeline_dir / "report_user_visible.docx").write_bytes(b"docx")
    (pipeline_dir / "e2e_acceptance_report.md").write_text("# gate\n", encoding="utf-8")
    write_json(
        request_dir / "web_request.json",
        {
            "request_id": request_id,
            "status": "failed",
            "updated_at": "2026-03-21T21:00:00+08:00",
            "errors": ["quality_gate_failed"],
            "stderr_tail": "",
        },
    )
    write_json(
        request_dir / "openclaw_handoff_receipt.json",
        {
            "pipeline_returncode": 1,
            "quality_gate_ok": False,
            "quality_gate_score": 91,
            "quality_gate_passed": 21,
            "quality_gate_total": 23,
            "errors": ["quality_gate_failed"],
        },
    )

    snapshot = build_status_snapshot(config, request_id)

    assert snapshot["download_urls"]["docx"].startswith(f"/artifacts/{request_id}/pipeline_output/report_user_visible.docx?token=")
    assert snapshot["download_urls"]["markdown"].startswith(f"/artifacts/{request_id}/pipeline_output/report_user_visible.md?token=")
    assert snapshot["download_urls"]["acceptance_report"].startswith(f"/artifacts/{request_id}/pipeline_output/e2e_acceptance_report.md?token=")
    assert "已核对 21/23 项" in snapshot["failure_detail"]
    assert "整体完成度 91/100" in snapshot["failure_detail"]
