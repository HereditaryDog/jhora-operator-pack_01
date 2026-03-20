from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_ROOT = PROJECT_ROOT / "out" / "openclaw_feishu"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from feishu_bridge import build_pipeline_input, load_city_index, resolve_location, write_json
from language_utils import resolve_report_language
from docx_export import markdown_to_docx
from report_assembler import build_final_report_from_reading_dir


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OpenClaw -> Gemini astrology pipeline handoff")
    parser.add_argument("--name", required=True, help="User display name")
    parser.add_argument("--gender", default="", help="Optional gender for request context only")
    parser.add_argument("--birth-date", required=True, help="Birth date in YYYY-MM-DD")
    parser.add_argument("--birth-time", required=True, help="Birth time in HH:MM or HH:MM:SS")
    parser.add_argument("--timezone", type=float, default=8.0, help="Numeric UTC offset")
    parser.add_argument("--location-name", required=True, help="Birth city or address")
    parser.add_argument("--lat", type=float, default=None, help="Latitude override")
    parser.add_argument("--lon", type=float, default=None, help="Longitude override")
    parser.add_argument("--focus", default="full-life", help="Operator focus")
    parser.add_argument("--question", default="请做一份完整测试解读", help="User question / request")
    parser.add_argument("--priority", default="", help="Requested priority focus from Feishu/OpenClaw")
    parser.add_argument("--interaction-language", default="auto", help="Interaction language, or auto")
    parser.add_argument("--report-language", default="auto", help="Output report language, or auto")
    parser.add_argument("--time-confidence", default="exact", choices=["exact", "approximate", "unknown"])
    parser.add_argument("--request-id", default="", help="Request identifier from OpenClaw/Feishu")
    parser.add_argument("--chat-id", default="", help="Chat identifier for audit context")
    parser.add_argument("--sender-id", default="", help="Sender identifier for audit context")
    parser.add_argument("--out-root", default=str(DEFAULT_OUT_ROOT), help="Root output directory for generated runs")
    parser.add_argument(
        "--reader-mode",
        default="all",
        choices=[
            "summary",
            "volume_1",
            "volume_2",
            "volume_3",
            "volume_4",
            "volume_5",
            "volume_6",
            "volume_7",
            "follow_up",
            "all",
        ],
    )
    parser.add_argument("--dry-run", action="store_true", help="Only build pipeline input and request context")
    return parser.parse_args()


def normalize_time(raw: str) -> str:
    value = raw.strip()
    if value.count(":") == 1:
        return f"{value}:00"
    return value


def resolve_lat_lon(location_name: str, lat: float | None, lon: float | None) -> tuple[str, float | None, float | None]:
    resolved_name = location_name.strip()
    resolved_lat = lat
    resolved_lon = lon
    if resolved_lat is not None and resolved_lon is not None:
        return resolved_name, resolved_lat, resolved_lon
    city_index = load_city_index()
    resolved = resolve_location(location_name, city_index)
    if resolved:
        resolved_name = str(resolved.get("name") or resolved_name)
        resolved_lat = resolved_lat if resolved_lat is not None else resolved.get("lat")
        resolved_lon = resolved_lon if resolved_lon is not None else resolved.get("lon")
    return resolved_name, resolved_lat, resolved_lon


def build_draft(args: argparse.Namespace) -> dict[str, Any]:
    location_name, lat, lon = resolve_lat_lon(args.location_name, args.lat, args.lon)
    if lat is None or lon is None:
        raise SystemExit("Missing coordinates. Provide --lat/--lon or a resolvable city in data/cities_cn.json.")
    interaction_language, report_language = resolve_report_language(
        explicit_report_language="" if args.report_language == "auto" else args.report_language,
        explicit_interaction_language="" if args.interaction_language == "auto" else args.interaction_language,
        fallback_texts=[args.question, args.focus, args.name, args.location_name],
        fallback="zh-CN",
    )
    return {
        "name": args.name,
        "gender": args.gender,
        "birth": {
            "date": args.birth_date,
            "time": normalize_time(args.birth_time),
            "timezone": args.timezone,
            "location": {
                "name": location_name,
                "lat": lat,
                "lon": lon,
            },
        },
        "meta": {
            "time_confidence": args.time_confidence,
            "approximate_time_confirmed": args.time_confidence != "unknown",
            "source": "openclaw_feishu",
            "interaction_language": interaction_language,
            "report_language": report_language,
        },
        "operator": {
            "focus": args.focus,
            "user_question": args.question,
            "user_questions": [],
            "assumptions": [],
        },
        "settings": {
            "ayanamsa_mode": "LAHIRI",
            "use_true_nodes": True,
            "include_western_planets": False,
        },
    }


def gather_user_visible_report(output_dir: Path) -> Path:
    destination = output_dir / "report_user_visible.md"
    reading_dir = output_dir / "reading"
    if reading_dir.exists():
        return build_final_report_from_reading_dir(
            reading_dir=reading_dir,
            destination_path=destination,
            include_follow_up=False,
        )

    root_candidates = [
        output_dir / "report_user_visible.md",
        output_dir / "final_report.md",
        output_dir / "reader_output.md",
    ]
    for candidate in root_candidates:
        if candidate.exists() and candidate.stat().st_size > 0:
            if candidate != destination:
                destination.write_text(candidate.read_text(encoding="utf-8"), encoding="utf-8")
            return destination

    destination.write_text("", encoding="utf-8")
    return destination


def build_user_visible_docx(*, report_path: Path, output_dir: Path, title: str) -> Path:
    destination = output_dir / "report_user_visible.docx"
    markdown_to_docx(report_path.read_text(encoding="utf-8"), destination, title=title)
    return destination


def run_pipeline(*, input_path: Path, output_dir: Path, reader_mode: str) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "pipeline_runner.py"),
        "--input",
        str(input_path),
        "--out",
        str(output_dir),
        "--reader-mode",
        reader_mode,
    ]
    env = os.environ.copy()
    env.setdefault("PROJECT_ROOT", str(PROJECT_ROOT))
    env.setdefault("OPENCLAW_WORKSPACE", str(PROJECT_ROOT))
    return subprocess.run(  # noqa: S603
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def build_request_context(
    *,
    args: argparse.Namespace,
    draft: dict[str, Any],
    request_dir: Path,
    input_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    meta = draft.get("meta") or {}
    return {
        "request_id": args.request_id or request_dir.name,
        "name": args.name,
        "gender": args.gender,
        "birth_date": args.birth_date,
        "birth_time": normalize_time(args.birth_time),
        "timezone": args.timezone,
        "chat_id": args.chat_id,
        "sender_id": args.sender_id,
        "created_at": now_iso(),
        "input_path": str(input_path),
        "output_dir": str(output_dir),
        "reader_mode": args.reader_mode,
        "focus": args.focus,
        "question": args.question,
        "requested_priority": args.priority,
        "time_confidence": args.time_confidence,
        "location_name": args.location_name,
        "interaction_language": meta.get("interaction_language", "zh-CN"),
        "report_language": meta.get("report_language", "zh-CN"),
        "dry_run": args.dry_run,
    }


def main() -> None:
    args = parse_args()
    draft = build_draft(args)
    payload = build_pipeline_input(draft)

    request_id = args.request_id or f"openclaw_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    request_dir = Path(args.out_root).expanduser().resolve() / request_id
    output_dir = request_dir / "pipeline_output"
    input_path = request_dir / "pipeline_input.json"
    request_context_path = request_dir / "request_context.json"
    handoff_receipt_path = request_dir / "openclaw_handoff_receipt.json"

    request_dir.mkdir(parents=True, exist_ok=True)
    write_json(input_path, payload)
    write_json(
        request_context_path,
        build_request_context(args=args, draft=draft, request_dir=request_dir, input_path=input_path, output_dir=output_dir),
    )

    receipt: dict[str, Any] = {
        "request_id": request_id,
        "created_at": now_iso(),
        "input_path": str(input_path),
        "request_context": str(request_context_path),
        "output_dir": str(output_dir),
        "reader_mode": args.reader_mode,
        "dry_run": args.dry_run,
        "pipeline_returncode": None,
        "quality_gate_ok": False,
        "quality_gate_score": 0,
        "quality_gate_passed": 0,
        "quality_gate_total": 0,
        "quality_gate_report": "",
        "report_user_visible": "",
        "report_user_visible_docx": "",
        "errors": [],
    }

    if not args.dry_run:
        proc = run_pipeline(input_path=input_path, output_dir=output_dir, reader_mode=args.reader_mode)
        receipt["pipeline_returncode"] = proc.returncode
        receipt["stdout_tail"] = proc.stdout[-2000:]
        receipt["stderr_tail"] = proc.stderr[-2000:]
        pipeline_receipt = {}
        pipeline_receipt_path = output_dir / "pipeline_receipt.json"
        if pipeline_receipt_path.exists():
            pipeline_receipt = json.loads(pipeline_receipt_path.read_text(encoding="utf-8"))
        receipt["quality_gate_ok"] = bool(pipeline_receipt.get("quality_gate_ok"))
        receipt["quality_gate_score"] = int(pipeline_receipt.get("quality_gate_score") or 0)
        receipt["quality_gate_passed"] = int(pipeline_receipt.get("quality_gate_passed") or 0)
        receipt["quality_gate_total"] = int(pipeline_receipt.get("quality_gate_total") or 0)
        receipt["quality_gate_report"] = str(pipeline_receipt.get("quality_gate_report") or (output_dir / "e2e_acceptance_report.md"))
        report_path = gather_user_visible_report(output_dir)
        receipt["report_user_visible"] = str(report_path)
        if report_path.exists() and report_path.stat().st_size > 0:
            try:
                docx_path = build_user_visible_docx(report_path=report_path, output_dir=output_dir, title=f"{args.name} Astrology Report")
                receipt["report_user_visible_docx"] = str(docx_path)
            except Exception as exc:
                receipt["errors"].append(f"docx_generation_failed:{exc}")
        if proc.returncode != 0:
            if receipt["quality_gate_report"] and not receipt["quality_gate_ok"]:
                receipt["errors"].append("quality_gate_failed")
            else:
                receipt["errors"].append("pipeline_failed")
            write_json(handoff_receipt_path, receipt)
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
            sys.exit(proc.returncode or 1)
    else:
        receipt["report_user_visible"] = str(output_dir / "report_user_visible.md")
        receipt["report_user_visible_docx"] = str(output_dir / "report_user_visible.docx")

    write_json(handoff_receipt_path, receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
