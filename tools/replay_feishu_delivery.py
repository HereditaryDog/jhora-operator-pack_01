from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from feishu_bridge import write_json


DEFAULT_CHUNK_SIZE = 3200
OPENCLAW_CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay a completed astrology report back to Feishu")
    parser.add_argument("--request-dir", required=True, help="Completed request directory")
    parser.add_argument("--chat-id", required=True, help="Feishu chat id")
    parser.add_argument("--reply-to-message-id", default="", help="Reply to original Feishu message id")
    parser.add_argument("--reply-in-thread", action="store_true", help="Reply inside Feishu thread")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE, help="Text chunk size")
    parser.add_argument("--skip-text", action="store_true", help="Only send the file artifact without replaying markdown text")
    parser.add_argument("--intro-text", default="完整报告如下，我先发 docx 文档，再按原文分段发送正文。", help="Intro text for first text chunk")
    return parser.parse_args()


def load_openclaw_feishu_config() -> dict[str, str]:
    raw = json.loads(OPENCLAW_CONFIG_PATH.read_text(encoding="utf-8"))
    feishu = (raw.get("channels") or {}).get("feishu") or {}
    config = {
        "app_id": str(feishu.get("appId") or ""),
        "app_secret": str(feishu.get("appSecret") or ""),
        "domain": str(feishu.get("domain") or "feishu"),
    }
    if not config["app_id"] or not config["app_secret"]:
        raise RuntimeError("OpenClaw Feishu app credentials are not configured")
    return config


def resolve_base_url(domain: str) -> str:
    normalized = domain.strip().lower()
    if not normalized or normalized == "feishu":
        return "https://open.feishu.cn/open-apis"
    if normalized == "lark":
        return "https://open.larksuite.com/open-apis"
    if normalized.startswith("http://") or normalized.startswith("https://"):
        return normalized.rstrip("/")
    return f"https://{normalized.rstrip('/')}/open-apis"


def tenant_access_token(*, base_url: str, app_id: str, app_secret: str) -> str:
    response = requests.post(
        f"{base_url}/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    token = str(payload.get("tenant_access_token") or "")
    if not token:
        raise RuntimeError(f"missing tenant_access_token: {payload}")
    return token


def detect_file_type(file_name: str) -> str:
    suffix = Path(file_name).suffix.lower()
    if suffix in {".doc", ".docx"}:
        return "doc"
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".xls", ".xlsx"}:
        return "xls"
    if suffix in {".ppt", ".pptx"}:
        return "ppt"
    return "stream"


def upload_file(*, base_url: str, token: str, file_path: Path) -> dict[str, Any]:
    with file_path.open("rb") as handle:
        response = requests.post(
            f"{base_url}/im/v1/files",
            headers={"Authorization": f"Bearer {token}"},
            data={"file_type": detect_file_type(file_path.name), "file_name": file_path.name},
            files={"file": (file_path.name, handle, "application/octet-stream")},
            timeout=120,
        )
    response.raise_for_status()
    payload = response.json()
    file_key = str(((payload.get("data") or {}).get("file_key")) or "")
    if not file_key:
        raise RuntimeError(f"missing file_key: {payload}")
    return {"file_key": file_key, "raw_response": payload}


def send_reply(*, base_url: str, token: str, reply_to_message_id: str, msg_type: str, content: dict[str, Any], reply_in_thread: bool) -> dict[str, Any]:
    response = requests.post(
        f"{base_url}/im/v1/messages/{reply_to_message_id}/reply",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "content": json.dumps(content, ensure_ascii=False),
            "msg_type": msg_type,
            **({"reply_in_thread": True} if reply_in_thread else {}),
        },
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def send_message(*, base_url: str, token: str, chat_id: str, msg_type: str, content: dict[str, Any]) -> dict[str, Any]:
    response = requests.post(
        f"{base_url}/im/v1/messages?receive_id_type=chat_id",
        headers={"Authorization": f"Bearer {token}"},
        json={"receive_id": chat_id, "msg_type": msg_type, "content": json.dumps(content, ensure_ascii=False)},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def chunk_text(text: str, chunk_size: int) -> list[str]:
    normalized = text.replace("\r\n", "\n")
    chunks: list[str] = []
    cursor = 0
    while cursor < len(normalized):
        end = min(cursor + chunk_size, len(normalized))
        if end < len(normalized):
            break_at = max(normalized.rfind("\n\n", cursor, end), normalized.rfind("\n", cursor, end))
            if break_at > cursor + 400:
                end = break_at
        chunks.append(normalized[cursor:end])
        cursor = end
    return [chunk for chunk in chunks if chunk]


def find_report_paths(request_dir: Path) -> tuple[Path, Path | None]:
    output_dir = request_dir / "pipeline_output"
    markdown_path = output_dir / "report_user_visible.md"
    if not markdown_path.exists():
        raise RuntimeError(f"missing markdown report: {markdown_path}")
    docx_path = output_dir / "report_user_visible.docx"
    return markdown_path, docx_path if docx_path.exists() else None


def main() -> None:
    args = parse_args()
    request_dir = Path(args.request_dir).expanduser().resolve()
    markdown_path, docx_path = find_report_paths(request_dir)
    config = load_openclaw_feishu_config()
    base_url = resolve_base_url(config["domain"])
    token = tenant_access_token(base_url=base_url, app_id=config["app_id"], app_secret=config["app_secret"])

    receipt: dict[str, Any] = {
        "request_dir": str(request_dir),
        "chat_id": args.chat_id,
        "reply_to_message_id": args.reply_to_message_id,
        "reply_in_thread": args.reply_in_thread,
        "created_at": now_iso(),
        "markdown_path": str(markdown_path),
        "docx_path": str(docx_path) if docx_path else "",
        "file_delivery": {},
        "text_delivery": [],
        "errors": [],
    }

    try:
        file_path = docx_path or markdown_path
        upload_result = upload_file(base_url=base_url, token=token, file_path=file_path)
        if args.reply_to_message_id:
            file_payload = send_reply(
                base_url=base_url,
                token=token,
                reply_to_message_id=args.reply_to_message_id,
                msg_type="file",
                content={"file_key": upload_result["file_key"]},
                reply_in_thread=args.reply_in_thread,
            )
        else:
            file_payload = send_message(
                base_url=base_url,
                token=token,
                chat_id=args.chat_id,
                msg_type="file",
                content={"file_key": upload_result["file_key"]},
            )
        receipt["file_delivery"] = {
            "uploaded_file": str(file_path),
            "file_key": upload_result["file_key"],
            "response": file_payload,
        }

        if not args.skip_text:
            report_text = markdown_path.read_text(encoding="utf-8")
            for index, chunk in enumerate(chunk_text(report_text, args.chunk_size), start=1):
                text = f"{args.intro_text}\n\n{chunk}" if index == 1 and args.intro_text else chunk
                if args.reply_to_message_id:
                    payload = send_reply(
                        base_url=base_url,
                        token=token,
                        reply_to_message_id=args.reply_to_message_id,
                        msg_type="text",
                        content={"text": text},
                        reply_in_thread=args.reply_in_thread,
                    )
                else:
                    payload = send_message(
                        base_url=base_url,
                        token=token,
                        chat_id=args.chat_id,
                        msg_type="text",
                        content={"text": text},
                    )
                receipt["text_delivery"].append({"index": index, "response": payload})
    except Exception as exc:
        receipt["errors"].append(str(exc))
        write_json(request_dir / "feishu_delivery_receipt.manual.json", receipt)
        raise

    write_json(request_dir / "feishu_delivery_receipt.manual.json", receipt)
    print(json.dumps({"ok": True, "receipt_path": str(request_dir / "feishu_delivery_receipt.manual.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
