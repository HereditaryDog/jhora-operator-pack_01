from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from feishu_bridge import process_feishu_mock_event, read_json, write_json
from feishu_runtime import FeishuConfig
from feishu_sender import DryRunFeishuSender, FeishuSender, RealFeishuSender


def build_sender(config: FeishuConfig) -> FeishuSender:
    if config.dry_run_sender or config.missing_required_for_real():
        return DryRunFeishuSender()
    return RealFeishuSender(config)


def update_delivery_receipt_with_sender(*, request_dir: Path, sender_result: dict[str, Any]) -> None:
    latest_receipt_path = request_dir / "delivery_receipt.json"
    latest_receipt = read_json(latest_receipt_path) if latest_receipt_path.exists() else {}
    if not isinstance(latest_receipt, dict):
        latest_receipt = {}
    latest_receipt["sender_mode"] = sender_result.get("sender_mode")
    latest_receipt["sender_receipt"] = sender_result.get("receipt_path")
    latest_receipt["sender_delivered"] = sender_result.get("delivered")
    latest_receipt["sender_errors"] = sender_result.get("errors") or []
    write_json(latest_receipt_path, latest_receipt)


def process_feishu_event_real(
    *,
    event_path: Path,
    config: FeishuConfig,
    sender: FeishuSender | None = None,
    mock_report_path: Path | None = None,
    run_live_pipeline: bool = False,
) -> dict[str, Any]:
    sender = sender or build_sender(config)
    effective_mock_report = mock_report_path or (Path(config.mock_report_path) if config.mock_report_path else None)
    result = process_feishu_mock_event(
        event_path=event_path,
        work_root=Path(config.work_root),
        mock_report_path=effective_mock_report,
        run_live_pipeline_flag=run_live_pipeline,
        run_openclaw_agent_flag=(not run_live_pipeline and not effective_mock_report and config.agent_mode.lower() == "openclaw"),
        openclaw_agent_command=config.openclaw_agent_command,
        openclaw_timeout_seconds=config.openclaw_timeout_seconds,
        base_url=config.reader_base_url,
        api_key=config.reader_api_key,
        model=config.reader_model,
        max_tokens=config.reader_max_tokens,
        reader_mode=config.reader_mode,
        report_chunk_size=config.report_chunk_size,
        default_reply_mode=config.default_reply_mode,
    )
    if result.get("status") not in {"awaiting_user", "completed"}:
        return result

    request_dir = Path(str(result["request_dir"]))
    request_context = read_json(request_dir / "request_context.json")
    outbox = read_json(Path(str(result["outbox"])))
    if not isinstance(outbox, list):
        outbox = []
    sender_result = sender.send_messages(chat_id=str(request_context.get("chat_id") or ""), messages=outbox, request_dir=request_dir)
    update_delivery_receipt_with_sender(request_dir=request_dir, sender_result=sender_result)
    result["sender_receipt"] = sender_result.get("receipt_path")
    result["sender_mode"] = sender_result.get("sender_mode")
    result["sender_delivered"] = sender_result.get("delivered")
    return result
