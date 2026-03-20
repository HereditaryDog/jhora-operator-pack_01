#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Mock local OpenClaw agent for Feishu ingress validation")
    parser.add_argument("--input", required=True, help="Pipeline input JSON path")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--request-context", required=True, help="Request context path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_path = Path(args.input).resolve()
    output_dir = Path(args.out).resolve()
    request_context_path = Path(args.request_context).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    request = json.loads(input_path.read_text(encoding="utf-8"))
    context = json.loads(request_context_path.read_text(encoding="utf-8"))
    birth = request.get("birth") or {}
    location = birth.get("location") or {}
    meta = request.get("meta") or {}
    report_language = str(meta.get("report_language") or meta.get("interaction_language") or "zh-CN")

    if report_language == "zh-CN":
        report = "\n".join(
            [
                "# OpenClaw Agent 解读报告",
                "",
                f"请求 ID：{context.get('request_id')}",
                f"姓名：{request.get('name')}",
                f"出生信息：{birth.get('date')} {birth.get('time')} UTC{birth.get('timezone')}",
                f"出生地：{location.get('name')} ({location.get('lat')}, {location.get('lon')})",
                "",
                "这份报告由本地 OpenClaw agent 适配链路产出。",
                "当前已验证 Feishu 入站、request context、local agent handoff 和分段回投链路在 dry-run 模式下正常工作。",
            ]
        )
    else:
        report = "\n".join(
            [
                "# OpenClaw Agent Reading",
                "",
                f"Request ID: {context.get('request_id')}",
                f"Name: {request.get('name')}",
                f"Birth: {birth.get('date')} {birth.get('time')} UTC{birth.get('timezone')}",
                f"Location: {location.get('name')} ({location.get('lat')}, {location.get('lon')})",
                "",
                "This report was produced by the local OpenClaw agent adapter path.",
                "Feishu ingress, request context, local agent handoff, and delivery fan-out are all active in dry-run mode.",
            ]
        )
    (output_dir / "report_user_visible.md").write_text(report + "\n", encoding="utf-8")

    pipeline_receipt = {
        "started_at": now_iso(),
        "finished_at": now_iso(),
        "active_workdir": str(Path.cwd()),
        "input_path": str(input_path),
        "output_dir": str(output_dir),
        "compute_ok": True,
        "reader_ok": True,
        "model": "mock-openclaw-agent",
        "base_url_policy": "local_openclaw_agent_command",
        "errors": [],
    }
    (output_dir / "pipeline_receipt.json").write_text(
        json.dumps(pipeline_receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "openclaw_agent_receipt.json").write_text(
        json.dumps(
            {
                "request_id": context.get("request_id"),
                "chat_id": context.get("chat_id"),
                "sender_id": context.get("sender_id"),
                "input_path": str(input_path),
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"ok": True, "output_dir": str(output_dir)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
