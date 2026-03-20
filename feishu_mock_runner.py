#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from feishu_bridge import process_feishu_mock_event


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a local Feishu mock event through the operator pipeline.")
    parser.add_argument("--event", required=True, help="Path to a mock Feishu event JSON file")
    parser.add_argument("--work-root", default="out/feishu_mock", help="Directory for request state, audit files, and delivery receipts")
    parser.add_argument("--mock-report", default="", help="Optional canned markdown report for Phase 1 mock-chain validation")
    parser.add_argument("--run-live-pipeline", action="store_true", help="Run the real local pipeline instead of using a canned report")
    parser.add_argument("--reader-mode", default="all", help="Reader mode used when --run-live-pipeline is enabled")
    parser.add_argument("--base-url", default="", help="Reader base URL for live pipeline runs")
    parser.add_argument("--api-key", default="", help="Reader API key for live pipeline runs")
    parser.add_argument("--model", default="", help="Reader model for live pipeline runs")
    parser.add_argument("--max-tokens", type=int, default=1200, help="Reader max tokens for live pipeline runs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = process_feishu_mock_event(
        event_path=Path(args.event),
        work_root=Path(args.work_root),
        mock_report_path=Path(args.mock_report) if args.mock_report else None,
        run_live_pipeline_flag=args.run_live_pipeline,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        max_tokens=args.max_tokens,
        reader_mode=args.reader_mode,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
