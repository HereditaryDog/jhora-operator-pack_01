from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from feishu_real_mode import process_feishu_event_real
from feishu_runtime import load_feishu_config
from feishu_sender import DryRunFeishuSender
from feishu_webhook_server import build_url_verification_response


FIXTURES = PROJECT_ROOT / "tests" / "fixtures"


def test_load_feishu_config_reports_missing_real_creds() -> None:
    config = load_feishu_config(env={"PATH": "", "HOME": "/"}, env_file_path=str(PROJECT_ROOT / ".env.example"))
    assert "FEISHU_APP_ID" in config.missing_required_for_real()
    assert "FEISHU_APP_SECRET" in config.missing_required_for_real()
    assert config.webhook_path == "/feishu/webhook"
    assert config.work_root == str((PROJECT_ROOT / "out" / "feishu_real").resolve())
    assert config.mock_report_path == ""
    assert config.agent_mode == "openclaw"
    assert "mock_openclaw_agent.py" in config.openclaw_agent_command
    assert config.enable_real_send is False
    assert config.enable_signature_verify is False
    assert config.default_reply_mode == "file_then_chunked_full_report"
    assert config.public_webhook_url == "http://127.0.0.1:8787/feishu/webhook"
    assert config.enable_real_send is False
    assert config.enable_signature_verify is False
    assert config.default_reply_mode == "file_then_chunked_full_report"


def test_process_feishu_event_real_with_dry_run_sender(tmp_path: Path) -> None:
    config = load_feishu_config(
        env={
            "PATH": "",
            "HOME": "/",
            "FEISHU_WORK_ROOT": str(tmp_path),
            "FEISHU_DRY_RUN_SENDER": "true",
            "FEISHU_AGENT_MODE": "openclaw",
            "OPENCLAW_AGENT_COMMAND": (
                f"python3 {PROJECT_ROOT / 'tools' / 'mock_openclaw_agent.py'} "
                "--input {input_path} --out {output_dir} --request-context {request_context_path}"
            ),
        },
        env_file_path=str(PROJECT_ROOT / ".env.example"),
    )
    result = process_feishu_event_real(
        event_path=FIXTURES / "feishu_private_complete_event.json",
        config=config,
        sender=DryRunFeishuSender(),
        run_live_pipeline=False,
    )
    request_dir = Path(str(result["request_dir"]))
    delivery_receipt = json.loads((request_dir / "delivery_receipt.json").read_text(encoding="utf-8"))
    sender_receipt = json.loads((request_dir / "sender_receipt.json").read_text(encoding="utf-8"))
    openclaw_receipt = json.loads((request_dir / "openclaw_command_receipt.json").read_text(encoding="utf-8"))
    pipeline_receipt = json.loads((request_dir / "pipeline_output" / "pipeline_receipt.json").read_text(encoding="utf-8"))

    assert result["status"] == "completed"
    assert delivery_receipt["sender_mode"] == "dry_run"
    assert sender_receipt["delivered"] is True
    assert sender_receipt["message_count"] >= 1
    assert sender_receipt["results"][0]["msg_type"] == "file"
    assert any(item["msg_type"] == "text" for item in sender_receipt["results"])
    assert openclaw_receipt["returncode"] == 0
    assert pipeline_receipt["model"] == "mock-openclaw-agent"


def test_build_url_verification_response() -> None:
    response = build_url_verification_response({"challenge": "hello-world"})
    assert response == {"challenge": "hello-world"}
