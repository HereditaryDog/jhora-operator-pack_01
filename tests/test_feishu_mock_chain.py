from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"


def run_mock(event_name: str, work_root: Path) -> dict[str, object]:
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(PROJECT_ROOT / "feishu_mock_runner.py"),
            "--event",
            str(FIXTURES / event_name),
            "--work-root",
            str(work_root),
            "--mock-report",
            str(FIXTURES / "mock_final_report.md"),
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert isinstance(payload, dict)
    return payload


def test_feishu_mock_chain_private_complete_generates_delivery_receipt(tmp_path: Path) -> None:
    result = run_mock("feishu_private_complete_event.json", tmp_path)
    request_dir = Path(str(result["request_dir"]))
    context = json.loads((request_dir / "request_context.json").read_text(encoding="utf-8"))
    receipt = json.loads((request_dir / "delivery_receipt.json").read_text(encoding="utf-8"))
    outbox = json.loads((request_dir / "delivery_outbox.json").read_text(encoding="utf-8"))

    assert result["status"] == "completed"
    assert context["request_id"] == result["request_id"]
    assert context["chat_id"] == "oc_private_chat_001"
    assert context["sender_id"] == "ou_private_user_001"
    assert Path(context["delivery_receipt"]).exists()
    assert receipt["message_count"] >= 1
    assert receipt["output_dir"].endswith("pipeline_output")
    assert any("Mock User Visible Report" in item["text"] for item in outbox)


def test_feishu_mock_chain_follow_up_resumes_same_request(tmp_path: Path) -> None:
    first = run_mock("feishu_private_incomplete_event.json", tmp_path)
    second = run_mock("feishu_private_followup_event.json", tmp_path)
    first_request_dir = Path(str(first["request_dir"]))
    second_request_dir = Path(str(second["request_dir"]))
    first_receipt = json.loads(Path(str(first["delivery_receipt"])).read_text(encoding="utf-8"))
    second_context = json.loads((second_request_dir / "request_context.json").read_text(encoding="utf-8"))

    assert first["status"] == "awaiting_user"
    assert "birth.time" in first["missing_fields"]
    assert first_receipt["delivery_mode"] == "follow_up"
    assert second["status"] == "completed"
    assert first["request_id"] == second["request_id"]
    assert second_context["chat_id"] == "oc_private_chat_002"


def test_feishu_mock_chain_group_message_with_mention_completes(tmp_path: Path) -> None:
    result = run_mock("feishu_group_complete_event.json", tmp_path)
    request_dir = Path(str(result["request_dir"]))
    context = json.loads((request_dir / "request_context.json").read_text(encoding="utf-8"))

    assert result["status"] == "completed"
    assert context["chat_type"] == "group"
    assert context["chat_id"] == "oc_group_chat_001"
