from __future__ import annotations

import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from feishu_runtime import FeishuConfig, write_json


class FeishuSender:
    mode = "base"

    def send_messages(self, *, chat_id: str, messages: list[dict[str, Any]], request_dir: Path) -> dict[str, Any]:
        raise NotImplementedError


class DryRunFeishuSender(FeishuSender):
    mode = "dry_run"

    def send_messages(self, *, chat_id: str, messages: list[dict[str, Any]], request_dir: Path) -> dict[str, Any]:
        results = []
        for index, message in enumerate(messages, start=1):
            text_preview = str(message.get("text") or "")[:160]
            results.append(
                {
                    "index": index,
                    "chat_id": chat_id,
                    "message_id": f"dryrun_{index:03d}",
                    "msg_type": message.get("message_type", "text"),
                    "text_preview": text_preview,
                    "file_name": message.get("file_name") or "",
                    "file_path": message.get("file_path") or "",
                    "status": "dry_run_sent",
                }
            )
        payload = {
            "sender_mode": self.mode,
            "receive_id_type": "chat_id",
            "chat_id": chat_id,
            "delivered": True,
            "message_count": len(results),
            "results": results,
            "errors": [],
        }
        path = request_dir / "sender_receipt.json"
        write_json(path, payload)
        payload["receipt_path"] = str(path)
        return payload


class RealFeishuSender(FeishuSender):
    mode = "real"

    def __init__(self, config: FeishuConfig, *, timeout: int = 30) -> None:
        self.config = config
        self.timeout = timeout
        self._tenant_access_token: str | None = None

    def _request_json(self, url: str, *, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}

    def _request_multipart(
        self,
        url: str,
        *,
        form_fields: dict[str, str],
        file_path: Path,
        file_field: str,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        boundary = f"----CodexBoundary{uuid.uuid4().hex}"
        body = bytearray()

        for key, value in form_fields.items():
            body.extend(f"--{boundary}\r\n".encode("utf-8"))
            body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
            body.extend(str(value).encode("utf-8"))
            body.extend(b"\r\n")

        mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode("utf-8")
        )
        body.extend(file_path.read_bytes())
        body.extend(b"\r\n")
        body.extend(f"--{boundary}--\r\n".encode("utf-8"))

        req = urllib.request.Request(url, data=bytes(body), method="POST")
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}

    def tenant_access_token(self) -> str:
        if self._tenant_access_token:
            return self._tenant_access_token
        payload = self._request_json(
            f"{self.config.base_url.rstrip('/')}/auth/v3/tenant_access_token/internal",
            payload={"app_id": self.config.app_id, "app_secret": self.config.app_secret},
        )
        token = str(payload.get("tenant_access_token") or "")
        if not token:
            raise RuntimeError(f"missing tenant_access_token in response: {payload}")
        self._tenant_access_token = token
        return token

    def upload_file(self, file_path: Path) -> dict[str, Any]:
        token = self.tenant_access_token()
        payload = self._request_multipart(
            f"{self.config.base_url.rstrip('/')}/im/v1/files",
            form_fields={"file_type": "stream", "file_name": file_path.name},
            file_path=file_path,
            file_field="file",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = payload.get("data") or {}
        file_key = str(data.get("file_key") or "")
        if not file_key:
            raise RuntimeError(f"missing file_key in upload response: {payload}")
        return {"file_key": file_key, "raw_response": payload}

    def send_messages(self, *, chat_id: str, messages: list[dict[str, Any]], request_dir: Path) -> dict[str, Any]:
        token = self.tenant_access_token()
        results: list[dict[str, Any]] = []
        errors: list[str] = []
        for index, message in enumerate(messages, start=1):
            try:
                message_type = str(message.get("message_type") or "text")
                if message_type == "file":
                    file_path = Path(str(message.get("file_path") or "")).expanduser().resolve()
                    if not file_path.exists():
                        raise RuntimeError(f"missing file for upload: {file_path}")
                    upload_result = self.upload_file(file_path)
                    payload = self._request_json(
                        f"{self.config.base_url.rstrip('/')}/im/v1/messages?receive_id_type=chat_id",
                        payload={
                            "receive_id": chat_id,
                            "msg_type": "file",
                            "content": json.dumps({"file_key": upload_result["file_key"]}, ensure_ascii=False),
                        },
                        headers={"Authorization": f"Bearer {token}"},
                    )
                else:
                    payload = self._request_json(
                        f"{self.config.base_url.rstrip('/')}/im/v1/messages?receive_id_type=chat_id",
                        payload={
                            "receive_id": chat_id,
                            "msg_type": "text",
                            "content": json.dumps({"text": message.get("text") or ""}, ensure_ascii=False),
                        },
                        headers={"Authorization": f"Bearer {token}"},
                    )
                data = payload.get("data") or {}
                results.append(
                    {
                        "index": index,
                        "chat_id": chat_id,
                        "message_id": data.get("message_id"),
                        "root_id": data.get("root_id"),
                        "msg_type": message_type,
                        "file_name": message.get("file_name") or "",
                        "status": "sent",
                        "raw_response": payload,
                    }
                )
            except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, json.JSONDecodeError) as exc:
                errors.append(str(exc))
                results.append(
                    {
                        "index": index,
                        "chat_id": chat_id,
                        "message_id": "",
                        "status": "error",
                        "error": str(exc),
                    }
                )
                break
            time.sleep(0.1)

        payload = {
            "sender_mode": self.mode,
            "receive_id_type": "chat_id",
            "chat_id": chat_id,
            "delivered": not errors,
            "message_count": len(results),
            "results": results,
            "errors": errors,
        }
        path = request_dir / "sender_receipt.json"
        write_json(path, payload)
        payload["receipt_path"] = str(path)
        return payload
