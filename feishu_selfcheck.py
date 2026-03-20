#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from feishu_real_mode import process_feishu_event_real
from feishu_runtime import DEFAULT_ENV_FILE, load_feishu_config, write_json
from feishu_sender import DryRunFeishuSender


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_EVENT = PROJECT_ROOT / "tests" / "fixtures" / "feishu_private_complete_event.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Feishu ready-for-creds selfcheck")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Optional env file")
    parser.add_argument("--event", default=str(DEFAULT_EVENT), help="Sample event used for dry-run validation")
    parser.add_argument("--work-root", default=str(PROJECT_ROOT / "out" / "feishu_selfcheck"), help="Output directory for selfcheck artifacts")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_feishu_config(env_file_path=args.env_file)
    work_root = Path(args.work_root)
    work_root.mkdir(parents=True, exist_ok=True)

    dry_run_result = process_feishu_event_real(
        event_path=Path(args.event),
        config=config,
        sender=DryRunFeishuSender(),
        run_live_pipeline=False,
    )
    payload = {
        "ready_for_creds": True,
        "config": config.redacted(),
        "missing_required_for_real": config.missing_required_for_real(),
        "webhook_url": config.webhook_url,
        "public_webhook_url": config.public_webhook_url,
        "agent_mode": config.agent_mode,
        "openclaw_agent_command_present": bool(config.openclaw_agent_command),
        "enable_real_send": config.enable_real_send,
        "enable_signature_verify": config.enable_signature_verify,
        "default_reply_mode": config.default_reply_mode,
        "sample_event": str(Path(args.event)),
        "dry_run_result": dry_run_result,
    }
    output_path = work_root / "selfcheck.json"
    write_json(output_path, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
