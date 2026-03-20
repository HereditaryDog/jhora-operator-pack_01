#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from feishu_real_mode import build_sender, process_feishu_event_real
from feishu_runtime import DEFAULT_ENV_FILE, FeishuConfig, load_feishu_config
from feishu_sender import DryRunFeishuSender


PROJECT_ROOT = Path(__file__).resolve().parent


def build_url_verification_response(payload: dict[str, Any]) -> dict[str, Any]:
    return {"challenge": payload.get("challenge", "")}


class FeishuWebhookHandler(BaseHTTPRequestHandler):
    server_version = "FeishuWebhookServer/1.0"

    def do_POST(self) -> None:  # noqa: N802
        server: "ConfiguredHTTPServer" = self.server  # type: ignore[assignment]
        if self.path != server.config.webhook_path:
            self.send_error(404, "not found")
            return

        raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
        payload = json.loads(raw.decode("utf-8") or "{}")
        if payload.get("type") == "url_verification":
            response = build_url_verification_response(payload)
            body = json.dumps(response, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            if server.once:
                threading.Thread(target=server.shutdown, daemon=True).start()
            return

        events_dir = Path(server.config.work_root) / "webhook_events"
        events_dir.mkdir(parents=True, exist_ok=True)
        event_path = events_dir / f"{payload.get('header', {}).get('event_id', 'unknown_event')}.json"
        event_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result = process_feishu_event_real(
            event_path=event_path,
            config=server.config,
            sender=server.sender,
            mock_report_path=server.mock_report_path,
            run_live_pipeline=server.run_live_pipeline,
        )
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if server.once:
            threading.Thread(target=server.shutdown, daemon=True).start()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


class ConfiguredHTTPServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler_class: type[BaseHTTPRequestHandler],
        *,
        config: FeishuConfig,
        sender: Any,
        mock_report_path: Path | None,
        run_live_pipeline: bool,
        once: bool,
    ) -> None:
        self.config = config
        self.sender = sender
        self.mock_report_path = mock_report_path
        self.run_live_pipeline = run_live_pipeline
        self.once = once
        super().__init__(server_address, request_handler_class)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Feishu webhook server")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Optional env file")
    parser.add_argument("--work-root", default="", help="Optional override for FEISHU_WORK_ROOT")
    parser.add_argument("--mock-report", default="", help="Optional mock report path")
    parser.add_argument("--run-live-pipeline", action="store_true", help="Run the real local pipeline instead of a mock report")
    parser.add_argument("--run-openclaw-agent", action="store_true", help="Run the configured local OpenClaw agent command")
    parser.add_argument("--dry-run-sender", action="store_true", help="Use dry-run sender even when app credentials exist")
    parser.add_argument("--once", action="store_true", help="Process one request and exit")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_feishu_config(env_file_path=args.env_file)
    if args.work_root:
        config.work_root = args.work_root
    if args.dry_run_sender:
        config.dry_run_sender = True
    if args.mock_report:
        config.mock_report_path = args.mock_report
    if args.run_openclaw_agent:
        config.agent_mode = "openclaw"
        config.mock_report_path = ""
    if args.run_live_pipeline:
        config.agent_mode = "pipeline"
        config.mock_report_path = ""

    sender = DryRunFeishuSender() if config.dry_run_sender else build_sender(config)
    server = ConfiguredHTTPServer(
        (config.webhook_host, config.webhook_port),
        FeishuWebhookHandler,
        config=config,
        sender=sender,
        mock_report_path=Path(config.mock_report_path) if config.mock_report_path else None,
        run_live_pipeline=args.run_live_pipeline,
        once=args.once,
    )
    print(
        json.dumps(
            {
                "status": "listening",
                "webhook_url": config.webhook_url,
                "public_webhook_url": config.public_webhook_url,
                "work_root": config.work_root,
                "sender_mode": getattr(sender, "mode", "unknown"),
                "enable_real_send": config.enable_real_send,
                "enable_signature_verify": config.enable_signature_verify,
                "default_reply_mode": config.default_reply_mode,
                "agent_mode": config.agent_mode,
                "openclaw_agent_command_present": bool(config.openclaw_agent_command),
                "run_live_pipeline": args.run_live_pipeline,
            },
            ensure_ascii=False,
        )
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
