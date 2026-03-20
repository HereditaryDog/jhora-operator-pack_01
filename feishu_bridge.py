from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from feishu_openclaw_adapter import run_openclaw_agent
from language_utils import resolve_report_language
from report_assembler import build_final_report_from_reading_dir


PROJECT_ROOT = Path(__file__).resolve().parent
CITY_INDEX_PATH = PROJECT_ROOT / "data" / "cities_cn.json"
LOCATION_CACHE_PATH = PROJECT_ROOT / "state" / "location_resolution_cache.json"
CHUNK_SIZE = 3200
DEFAULT_TIMEZONE = 8.0
MISSING_FIELD_HINTS = {
    "name": "Name: <full name>",
    "birth.date": "Birth Date: YYYY-MM-DD",
    "birth.time": "Birth Time: HH:MM",
    "birth.timezone": "Timezone: 8",
    "birth.location.name": "Location: <city or address>",
    "birth.location.lat": "Latitude: <decimal>",
    "birth.location.lon": "Longitude: <decimal>",
}
MISSING_FIELD_HINTS_ZH = {
    "name": "姓名：<你的姓名>",
    "birth.date": "出生日期：YYYY-MM-DD",
    "birth.time": "出生时间：HH:MM",
    "birth.timezone": "时区：8",
    "birth.location.name": "出生地：<城市或地址>",
    "birth.location.lat": "纬度：<十进制>",
    "birth.location.lon": "经度：<十进制>",
}
FIELD_PATTERNS = {
    "name": [r"(?im)^\s*(?:name|姓名)\s*[:：]\s*(.+?)\s*$"],
    "birth.date": [r"(?im)^\s*(?:birth\s*date|date|出生日期)\s*[:：]\s*(.+?)\s*$"],
    "birth.time": [r"(?im)^\s*(?:birth\s*time|time|出生时间)\s*[:：]\s*(.+?)\s*$"],
    "birth.timezone": [r"(?im)^\s*(?:timezone|tz|时区)\s*[:：]\s*(.+?)\s*$"],
    "birth.location.name": [r"(?im)^\s*(?:location|city|address|出生地|地点)\s*[:：]\s*(.+?)\s*$"],
    "birth.location.lat": [r"(?im)^\s*(?:latitude|lat|纬度)\s*[:：]\s*(.+?)\s*$"],
    "birth.location.lon": [r"(?im)^\s*(?:longitude|lon|经度)\s*[:：]\s*(.+?)\s*$"],
    "operator.user_question": [r"(?im)^\s*(?:question|request|问题|需求)\s*[:：]\s*(.+?)\s*$"],
    "operator.focus": [r"(?im)^\s*(?:focus|方向)\s*[:：]\s*(.+?)\s*$"],
}


@dataclass
class NormalizedFeishuEvent:
    event_id: str
    message_id: str
    chat_id: str
    chat_type: str
    sender_id: str
    text: str
    mentions_bot: bool
    chat_name: str = ""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def safe_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._-")
    return slug or "unknown"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_city_index() -> dict[str, dict[str, Any]]:
    if not CITY_INDEX_PATH.exists():
        return {}
    payload = read_json(CITY_INDEX_PATH)
    return payload if isinstance(payload, dict) else {}


def parse_message_content(raw_content: Any) -> str:
    if isinstance(raw_content, dict):
        text = raw_content.get("text")
        return text.strip() if isinstance(text, str) else ""
    if isinstance(raw_content, str):
        stripped = raw_content.strip()
        if not stripped:
            return ""
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            return stripped
        if isinstance(parsed, dict):
            text = parsed.get("text")
            return text.strip() if isinstance(text, str) else stripped
        return stripped
    return ""


def parse_feishu_event(payload: dict[str, Any]) -> NormalizedFeishuEvent:
    header = payload.get("header") or {}
    event = payload.get("event") or {}
    message = event.get("message") or payload.get("message") or {}
    sender = event.get("sender") or payload.get("sender") or {}
    sender_id = (
        ((sender.get("sender_id") or {}).get("open_id"))
        or ((sender.get("sender_id") or {}).get("user_id"))
        or sender.get("open_id")
        or sender.get("user_id")
        or payload.get("sender_id")
        or "unknown_sender"
    )
    mentions = message.get("mentions") or event.get("mentions") or payload.get("mentions") or []
    return NormalizedFeishuEvent(
        event_id=str(header.get("event_id") or payload.get("event_id") or "unknown_event"),
        message_id=str(message.get("message_id") or payload.get("message_id") or "unknown_message"),
        chat_id=str(message.get("chat_id") or payload.get("chat_id") or "unknown_chat"),
        chat_type=str(message.get("chat_type") or payload.get("chat_type") or "p2p"),
        sender_id=str(sender_id),
        text=parse_message_content(message.get("content") or payload.get("content")),
        mentions_bot=bool(mentions),
        chat_name=str((message.get("chat_name") or payload.get("chat_name") or "")),
    )


def match_first(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return ""


def normalize_date(raw: str) -> str:
    value = raw.strip().replace("/", "-").replace(".", "-")
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", value):
        parts = value.split("-")
        return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
    return raw.strip()


def normalize_time(raw: str) -> str:
    value = raw.strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", value):
        hours, minutes = value.split(":")
        return f"{int(hours):02d}:{int(minutes):02d}:00"
    if re.fullmatch(r"\d{1,2}:\d{2}:\d{2}", value):
        hours, minutes, seconds = value.split(":")
        return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
    return raw.strip()


def parse_float(raw: str) -> float | None:
    value = raw.strip().upper().replace("UTC", "")
    value = value.lstrip("+")
    try:
        return float(value)
    except ValueError:
        return None


def load_location_cache() -> dict[str, dict[str, Any]]:
    if not LOCATION_CACHE_PATH.exists():
        return {}
    try:
        payload = read_json(LOCATION_CACHE_PATH)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def save_location_cache(cache: dict[str, dict[str, Any]]) -> None:
    write_json(LOCATION_CACHE_PATH, cache)


def add_candidate(candidates: list[str], value: str) -> None:
    cleaned = re.sub(r"\s+", "", value or "").strip("，,。；;:：")
    if cleaned and cleaned not in candidates:
        candidates.append(cleaned)


def location_query_candidates(location_name: str) -> list[str]:
    stripped = re.sub(r"\s+", "", location_name.strip())
    candidates: list[str] = []
    add_candidate(candidates, stripped)

    prefix_match = re.match(r"^(.+?(?:省|自治区|特别行政区)?.+?(?:市|州|盟|区|县))", stripped)
    if prefix_match:
        add_candidate(candidates, prefix_match.group(1))

    for match in re.finditer(r"(.+?(?:市|区|县|州|盟))", stripped):
        add_candidate(candidates, match.group(1))

    for marker in ("路", "街", "道", "巷", "弄", "栋", "号", "楼", "室", "单元", "村", "社区", "花园", "广场", "大厦"):
        index = stripped.find(marker)
        if index > 0:
            add_candidate(candidates, stripped[:index])

    return candidates


def geocode_location(location_name: str) -> dict[str, Any]:
    stripped = re.sub(r"\s+", "", location_name.strip())
    if not stripped:
        return {}

    cache = load_location_cache()
    cached = cache.get(stripped)
    if isinstance(cached, dict) and cached.get("lat") is not None and cached.get("lon") is not None:
        return dict(cached)

    for candidate in location_query_candidates(stripped):
        url = "https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&accept-language=zh-CN&q=" + candidate
        proc = subprocess.run(  # noqa: S603
            [
                "curl",
                "-A",
                "jhora-location-resolver/1.0",
                "-sS",
                "--get",
                "--max-time",
                "12",
                "--data-urlencode",
                "format=jsonv2",
                "--data-urlencode",
                "limit=1",
                "--data-urlencode",
                "accept-language=zh-CN",
                "--data-urlencode",
                f"q={candidate}",
                "https://nominatim.openstreetmap.org/search",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            continue
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, list) or not payload:
            continue
        first = payload[0] or {}
        try:
            lat = float(first.get("lat"))
            lon = float(first.get("lon"))
        except (TypeError, ValueError):
            continue
        resolved = {"name": candidate, "lat": lat, "lon": lon, "source": "nominatim"}
        cache[stripped] = resolved
        save_location_cache(cache)
        return resolved

    return {}


def resolve_location(location_name: str, city_index: dict[str, dict[str, Any]]) -> dict[str, Any]:
    stripped = location_name.strip()
    if not stripped:
        return {}
    if stripped in city_index:
        return dict(city_index[stripped])
    lowered = stripped.lower()
    if lowered in city_index:
        return dict(city_index[lowered])
    for key, record in city_index.items():
        if stripped in key or key in stripped:
            return dict(record)
        record_name = str(record.get("name") or "")
        if record_name and record_name in stripped:
            return dict(record)
    return geocode_location(stripped)


def deep_merge(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(base, ensure_ascii=False)) if base else {}
    for key, value in incoming.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        elif value not in ("", None, [], {}):
            merged[key] = value
    return merged


def extract_request_fields(text: str, city_index: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    city_index = city_index or {}
    interaction_language, report_language = resolve_report_language(fallback_texts=[text], fallback="zh-CN")
    extracted: dict[str, Any] = {
        "birth": {"location": {}},
        "operator": {"user_questions": [], "assumptions": []},
        "meta": {
            "time_confidence": "exact",
            "approximate_time_confirmed": True,
            "source": "feishu_message",
            "interaction_language": interaction_language,
            "report_language": report_language,
        },
        "settings": {"ayanamsa_mode": "LAHIRI", "use_true_nodes": True, "include_western_planets": False},
    }
    for field_name, patterns in FIELD_PATTERNS.items():
        value = match_first(text, patterns)
        if not value:
            continue
        if field_name == "name":
            extracted["name"] = value
        elif field_name == "birth.date":
            extracted["birth"]["date"] = normalize_date(value)
        elif field_name == "birth.time":
            extracted["birth"]["time"] = normalize_time(value)
        elif field_name == "birth.timezone":
            parsed = parse_float(value)
            if parsed is not None:
                extracted["birth"]["timezone"] = parsed
        elif field_name == "birth.location.name":
            extracted["birth"]["location"]["name"] = value
        elif field_name == "birth.location.lat":
            parsed = parse_float(value)
            if parsed is not None:
                extracted["birth"]["location"]["lat"] = parsed
        elif field_name == "birth.location.lon":
            parsed = parse_float(value)
            if parsed is not None:
                extracted["birth"]["location"]["lon"] = parsed
        elif field_name == "operator.user_question":
            extracted["operator"]["user_question"] = value
        elif field_name == "operator.focus":
            extracted["operator"]["focus"] = value

    location_name = ((extracted.get("birth") or {}).get("location") or {}).get("name") or ""
    resolved = resolve_location(location_name, city_index)
    if resolved:
        extracted["birth"]["location"].setdefault("name", str(resolved.get("name") or location_name))
        extracted["birth"]["location"].setdefault("lat", resolved.get("lat"))
        extracted["birth"]["location"].setdefault("lon", resolved.get("lon"))
        extracted["birth"].setdefault("timezone", DEFAULT_TIMEZONE)

    extracted["operator"].setdefault("focus", "full-life")
    extracted["operator"].setdefault("user_question", "Please produce a complete reading.")
    return extracted


def missing_fields(draft: dict[str, Any]) -> list[str]:
    birth = draft.get("birth") or {}
    location = birth.get("location") or {}
    required = [
        ("name", draft.get("name")),
        ("birth.date", birth.get("date")),
        ("birth.time", birth.get("time")),
        ("birth.timezone", birth.get("timezone")),
        ("birth.location.name", location.get("name")),
        ("birth.location.lat", location.get("lat")),
        ("birth.location.lon", location.get("lon")),
    ]
    return [field for field, value in required if value in ("", None)]


def build_follow_up_message(request_id: str, missing: list[str]) -> str:
    return build_follow_up_message_for_language(request_id=request_id, missing=missing, report_language="en-US")


def build_follow_up_message_for_language(*, request_id: str, missing: list[str], report_language: str) -> str:
    if report_language == "zh-CN":
        hints = [MISSING_FIELD_HINTS_ZH[field] for field in missing if field in MISSING_FIELD_HINTS_ZH]
        body = "\n".join(f"- {hint}" for hint in hints)
        return (
            f"我可以继续处理请求 `{request_id}`，但还缺这些信息：\n"
            f"{body}\n"
            "请直接在这个会话里只补充缺失的几行。"
        )

    hints = [MISSING_FIELD_HINTS[field] for field in missing if field in MISSING_FIELD_HINTS]
    body = "\n".join(f"- {hint}" for hint in hints)
    return (
        f"I can continue request `{request_id}`, but I still need:\n"
        f"{body}\n"
        "Please reply in this same chat with the missing lines only."
    )


def derive_request_id(event: NormalizedFeishuEvent) -> str:
    digest = hashlib.sha256(f"{event.chat_id}:{event.message_id}:{event.event_id}".encode("utf-8")).hexdigest()
    return f"req_{digest[:12]}"


def build_pipeline_input(draft: dict[str, Any]) -> dict[str, Any]:
    birth = draft.get("birth") or {}
    location = birth.get("location") or {}
    operator = draft.get("operator") or {}
    meta = draft.get("meta") or {}
    settings = draft.get("settings") or {}
    return {
        "name": draft.get("name"),
        "birth": {
            "date": birth.get("date"),
            "time": birth.get("time"),
            "timezone": birth.get("timezone"),
            "location": {
                "name": location.get("name"),
                "lat": location.get("lat"),
                "lon": location.get("lon"),
            },
        },
        "meta": {
            "time_confidence": meta.get("time_confidence", "exact"),
            "approximate_time_confirmed": bool(meta.get("approximate_time_confirmed", True)),
            "source": meta.get("source", "feishu_message"),
            "interaction_language": meta.get("interaction_language", "zh-CN"),
            "report_language": meta.get("report_language", meta.get("interaction_language", "zh-CN")),
        },
        "operator": {
            "focus": operator.get("focus", "full-life"),
            "user_question": operator.get("user_question", "Please produce a complete reading."),
            "user_questions": operator.get("user_questions") or [],
            "assumptions": operator.get("assumptions") or [],
        },
        "settings": {
            "ayanamsa_mode": settings.get("ayanamsa_mode", "LAHIRI"),
            "use_true_nodes": bool(settings.get("use_true_nodes", True)),
            "include_western_planets": bool(settings.get("include_western_planets", False)),
        },
    }


def split_report(text: str, chunk_size: int = CHUNK_SIZE) -> list[str]:
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            split_at = text.rfind("\n\n", start, end)
            if split_at <= start + chunk_size // 2:
                split_at = text.rfind("\n", start, end)
            if split_at <= start:
                split_at = end
        else:
            split_at = end
        chunk = text[start:split_at]
        if chunk:
            chunks.append(chunk)
        start = split_at
    return chunks


def load_thread_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = read_json(path)
    return payload if isinstance(payload, dict) else {}


def write_thread_state(path: Path, payload: dict[str, Any]) -> None:
    write_json(path, payload)


def write_delivery_artifacts(
    *,
    request_dir: Path,
    message_id: str,
    outbox: list[dict[str, Any]],
    receipt: dict[str, Any],
) -> tuple[Path, Path]:
    history_dir = request_dir / "delivery_history"
    history_dir.mkdir(parents=True, exist_ok=True)
    outbox_snapshot = history_dir / f"{safe_slug(message_id)}_outbox.json"
    receipt_snapshot = history_dir / f"{safe_slug(message_id)}_receipt.json"
    latest_outbox = request_dir / "delivery_outbox.json"
    latest_receipt = request_dir / "delivery_receipt.json"
    write_json(outbox_snapshot, outbox)
    write_json(receipt_snapshot, receipt)
    write_json(latest_outbox, outbox)
    write_json(latest_receipt, receipt)
    return outbox_snapshot, receipt_snapshot


def gather_user_visible_report(pipeline_output_dir: Path, destination_path: Path) -> Path:
    reading_dir = pipeline_output_dir / "reading"
    if reading_dir.exists():
        return build_final_report_from_reading_dir(
            reading_dir=reading_dir,
            destination_path=destination_path,
            include_follow_up=False,
        )

    root_candidates = [
        pipeline_output_dir / "report_user_visible.md",
        pipeline_output_dir / "final_report.md",
        pipeline_output_dir / "reader_output.md",
    ]
    for candidate in root_candidates:
        if candidate.exists() and candidate.stat().st_size > 0:
            shutil.copyfile(candidate, destination_path)
            return destination_path

    destination_path.write_text("", encoding="utf-8")
    return destination_path


def run_pipeline(
    *,
    input_path: Path,
    output_dir: Path,
    reader_mode: str,
    base_url: str,
    api_key: str,
    model: str,
    max_tokens: int,
) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "pipeline_runner.py"),
        "--input",
        str(input_path),
        "--out",
        str(output_dir),
        "--reader-mode",
        reader_mode,
        "--base-url",
        base_url,
        "--api-key",
        api_key,
        "--model",
        model,
        "--max-tokens",
        str(max_tokens),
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


def build_outbox_messages(
    *,
    report_text: str,
    report_path: Path,
    reply_mode: str,
    chunk_size: int,
) -> list[dict[str, Any]]:
    chunks = split_report(report_text, chunk_size=chunk_size)
    outbox: list[dict[str, Any]] = []

    if reply_mode in {"file_only", "file_then_chunked_full_report"}:
        outbox.append(
            {
                "index": len(outbox) + 1,
                "message_type": "file",
                "file_path": str(report_path),
                "file_name": report_path.name,
            }
        )

    if reply_mode in {"chunked_full_report", "file_then_chunked_full_report"}:
        for chunk in chunks:
            outbox.append(
                {
                    "index": len(outbox) + 1,
                    "message_type": "text",
                    "text": chunk,
                }
            )

    return outbox


def process_feishu_mock_event(
    *,
    event_path: Path,
    work_root: Path,
    mock_report_path: Path | None = None,
    run_live_pipeline_flag: bool = False,
    run_openclaw_agent_flag: bool = False,
    openclaw_agent_command: str = "",
    openclaw_timeout_seconds: int = 300,
    base_url: str = "",
    api_key: str = "",
    model: str = "",
    max_tokens: int = 1200,
    reader_mode: str = "all",
    report_chunk_size: int = CHUNK_SIZE,
    default_reply_mode: str = "chunked_full_report",
) -> dict[str, Any]:
    payload = read_json(event_path)
    event = parse_feishu_event(payload)
    city_index = load_city_index()

    work_root.mkdir(parents=True, exist_ok=True)
    threads_dir = work_root / "threads"
    requests_dir = work_root / "requests"
    thread_state_path = threads_dir / f"{safe_slug(event.chat_id)}.json"
    existing_thread = load_thread_state(thread_state_path)
    is_group = event.chat_type.lower() == "group"
    if is_group and not event.mentions_bot:
        return {
            "status": "ignored",
            "reason": "group_message_without_bot_mention",
            "chat_id": event.chat_id,
            "message_id": event.message_id,
        }

    request_id = existing_thread.get("request_id") if existing_thread.get("status") == "awaiting_user" else derive_request_id(event)
    request_dir = requests_dir / request_id
    request_dir.mkdir(parents=True, exist_ok=True)
    incoming_events_dir = request_dir / "incoming_events"
    incoming_events_dir.mkdir(parents=True, exist_ok=True)
    write_json(incoming_events_dir / f"{safe_slug(event.message_id)}.json", payload)

    previous_draft = existing_thread.get("draft") if isinstance(existing_thread.get("draft"), dict) else {}
    parsed_draft = extract_request_fields(event.text, city_index=city_index)
    draft = deep_merge(previous_draft or {}, parsed_draft)
    interaction_language, report_language = resolve_report_language(
        explicit_report_language=str(((draft.get("meta") or {}).get("report_language") or "")),
        explicit_interaction_language=str(((draft.get("meta") or {}).get("interaction_language") or "")),
        fallback_texts=[event.text, str(((draft.get("operator") or {}).get("user_question") or ""))],
        fallback="zh-CN",
    )
    draft.setdefault("meta", {})
    draft["meta"]["interaction_language"] = interaction_language
    draft["meta"]["report_language"] = report_language
    missing = missing_fields(draft)

    pipeline_input_path = request_dir / "pipeline_input.json"
    request_context_path = request_dir / "request_context.json"
    delivery_receipt_path = request_dir / "delivery_receipt.json"
    write_json(pipeline_input_path, build_pipeline_input(draft))

    request_context = {
        "request_id": request_id,
        "chat_id": event.chat_id,
        "chat_type": event.chat_type,
        "sender_id": event.sender_id,
        "message_id": event.message_id,
        "event_id": event.event_id,
        "request_dir": str(request_dir),
        "output_dir": "",
        "delivery_receipt": str(delivery_receipt_path),
        "status": "",
        "updated_at": now_iso(),
        "interaction_language": interaction_language,
        "report_language": report_language,
    }
    write_json(request_context_path, request_context)

    if missing:
        follow_up_text = build_follow_up_message_for_language(
            request_id=request_id,
            missing=missing,
            report_language=report_language,
        )
        outbox = [{"index": 1, "message_type": "text", "text": follow_up_text}]
        receipt = {
            "request_id": request_id,
            "chat_id": event.chat_id,
            "sender_id": event.sender_id,
            "delivery_mode": "follow_up",
            "delivered": True,
            "message_count": len(outbox),
            "messages_path": "",
            "delivered_at": now_iso(),
        }
        outbox_path, delivery_receipt_snapshot = write_delivery_artifacts(
            request_dir=request_dir,
            message_id=event.message_id,
            outbox=outbox,
            receipt=receipt,
        )
        receipt["messages_path"] = str(outbox_path)
        write_json(delivery_receipt_snapshot, receipt)
        write_json(delivery_receipt_path, receipt)
        thread_state = {
            "request_id": request_id,
            "chat_id": event.chat_id,
            "sender_id": event.sender_id,
            "status": "awaiting_user",
            "missing_fields": missing,
            "draft": draft,
            "request_dir": str(request_dir),
            "updated_at": now_iso(),
        }
        write_thread_state(thread_state_path, thread_state)
        request_context["status"] = "awaiting_user"
        write_json(request_context_path, request_context)
        return {
            "status": "awaiting_user",
            "request_id": request_id,
            "request_dir": str(request_dir),
            "delivery_receipt": str(delivery_receipt_snapshot),
            "outbox": str(outbox_path),
            "missing_fields": missing,
        }

    pipeline_output_dir = request_dir / "pipeline_output"
    report_path = request_dir / "report_user_visible.md"
    if mock_report_path:
        pipeline_output_dir.mkdir(parents=True, exist_ok=True)
        report_path.write_text(Path(mock_report_path).read_text(encoding="utf-8"), encoding="utf-8")
        mock_receipt = {
            "started_at": now_iso(),
            "finished_at": now_iso(),
            "active_workdir": str(PROJECT_ROOT),
            "input_path": str(pipeline_input_path),
            "output_dir": str(pipeline_output_dir),
            "compute_ok": True,
            "reader_ok": True,
            "model": "mock-feishu-reader",
            "base_url_policy": "mock-feishu-phase-1",
            "errors": [],
        }
        write_json(pipeline_output_dir / "pipeline_receipt.json", mock_receipt)
    else:
        if not run_live_pipeline_flag and not run_openclaw_agent_flag:
            raise ValueError("Either mock_report_path, run_live_pipeline_flag, or run_openclaw_agent_flag must be set.")
        if run_openclaw_agent_flag:
            if not openclaw_agent_command:
                raise ValueError("openclaw_agent_command is required when run_openclaw_agent_flag is true.")
            proc = run_openclaw_agent(
                command_template=openclaw_agent_command,
                project_root=PROJECT_ROOT,
                input_path=pipeline_input_path,
                output_dir=pipeline_output_dir,
                request_context_path=request_context_path,
                request_id=request_id,
                chat_id=event.chat_id,
                sender_id=event.sender_id,
                timeout_seconds=openclaw_timeout_seconds,
            )
            command_receipt_name = "openclaw_command_receipt.json"
            failure_code = "openclaw_agent_failed"
        else:
            proc = run_pipeline(
                input_path=pipeline_input_path,
                output_dir=pipeline_output_dir,
                reader_mode=reader_mode,
                base_url=base_url,
                api_key=api_key,
                model=model,
                max_tokens=max_tokens,
            )
            command_receipt_name = "pipeline_command_receipt.json"
            failure_code = "pipeline_failed"
        write_json(
            request_dir / command_receipt_name,
            {
                "argv": proc.args,
                "returncode": proc.returncode,
                "stdout_tail": proc.stdout[-4000:],
                "stderr_tail": proc.stderr[-4000:],
            },
        )
        if proc.returncode != 0:
            receipt = {
                "request_id": request_id,
                "chat_id": event.chat_id,
                "sender_id": event.sender_id,
                "delivery_mode": "error",
                "delivered": False,
                "message_count": 0,
                "messages_path": "",
                "delivered_at": now_iso(),
                "errors": [failure_code],
            }
            outbox_path, delivery_receipt_snapshot = write_delivery_artifacts(
                request_dir=request_dir,
                message_id=event.message_id,
                outbox=[],
                receipt=receipt,
            )
            receipt["messages_path"] = str(outbox_path)
            write_json(delivery_receipt_snapshot, receipt)
            write_json(delivery_receipt_path, receipt)
            thread_state = {
                "request_id": request_id,
                "chat_id": event.chat_id,
                "sender_id": event.sender_id,
                "status": "error",
                "missing_fields": [],
                "draft": draft,
                "request_dir": str(request_dir),
                "updated_at": now_iso(),
            }
            write_thread_state(thread_state_path, thread_state)
            request_context["status"] = "error"
            request_context["output_dir"] = str(pipeline_output_dir)
            write_json(request_context_path, request_context)
            return {
                "status": "error",
                "request_id": request_id,
                "request_dir": str(request_dir),
                "delivery_receipt": str(delivery_receipt_snapshot),
                "outbox": str(outbox_path),
                "output_dir": str(pipeline_output_dir),
            }
        gather_user_visible_report(pipeline_output_dir, report_path)

    report_text = report_path.read_text(encoding="utf-8")
    outbox = build_outbox_messages(
        report_text=report_text,
        report_path=report_path,
        reply_mode=default_reply_mode,
        chunk_size=report_chunk_size,
    )
    delivery_receipt = {
        "request_id": request_id,
        "chat_id": event.chat_id,
        "sender_id": event.sender_id,
        "delivery_mode": default_reply_mode,
        "delivered": True,
        "message_count": len(outbox),
        "messages_path": "",
        "report_path": str(report_path),
        "output_dir": str(pipeline_output_dir),
        "delivered_at": now_iso(),
    }
    outbox_path, delivery_receipt_snapshot = write_delivery_artifacts(
        request_dir=request_dir,
        message_id=event.message_id,
        outbox=outbox,
        receipt=delivery_receipt,
    )
    delivery_receipt["messages_path"] = str(outbox_path)
    write_json(delivery_receipt_snapshot, delivery_receipt)
    write_json(delivery_receipt_path, delivery_receipt)
    thread_state = {
        "request_id": request_id,
        "chat_id": event.chat_id,
        "sender_id": event.sender_id,
        "status": "completed",
        "missing_fields": [],
        "draft": draft,
        "request_dir": str(request_dir),
        "output_dir": str(pipeline_output_dir),
        "updated_at": now_iso(),
    }
    write_thread_state(thread_state_path, thread_state)
    request_context["status"] = "completed"
    request_context["output_dir"] = str(pipeline_output_dir)
    write_json(request_context_path, request_context)
    return {
        "status": "completed",
        "request_id": request_id,
        "request_dir": str(request_dir),
        "delivery_receipt": str(delivery_receipt_snapshot),
        "output_dir": str(pipeline_output_dir),
        "outbox": str(outbox_path),
        "report_path": str(report_path),
    }
