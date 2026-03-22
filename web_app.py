#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import queue
import secrets
import subprocess
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from feishu_bridge import load_city_index, resolve_location

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env.local"
STATIC_ROOT = PROJECT_ROOT / "web" / "static"
DEFAULT_OUT_ROOT = PROJECT_ROOT / "out" / "web_app" / "requests"
CITY_INDEX = load_city_index()
VERSION_FILE = PROJECT_ROOT / "VERSION"
STATUS_SNAPSHOT_FILE = "web_status_snapshot.json"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def load_project_version() -> str:
    if VERSION_FILE.exists():
        return VERSION_FILE.read_text(encoding="utf-8").strip() or "0.0.0"
    return "0.0.0"


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :].strip()
        key, raw_value = stripped.split("=", 1)
        values[key.strip()] = raw_value.strip().strip("'").strip('"')
    return values


def first_value(env: dict[str, str], env_file: dict[str, str], *names: str) -> str:
    for name in names:
        file_value = env_file.get(name, "").strip()
        if file_value:
            return file_value
        value = env.get(name, "").strip()
        if value:
            return value
    return ""


@dataclass
class WebConfig:
    host: str
    port: int
    title: str
    public_base_url: str
    out_root: Path
    env_file: Path
    max_concurrent_jobs: int
    auth_enabled: bool
    login_password: str
    session_secret: str
    session_cookie_name: str
    session_ttl_seconds: int
    session_secure_cookie: bool
    app_version: str

    @property
    def public_url(self) -> str:
        if self.public_base_url:
            return self.public_base_url.rstrip("/")
        return f"http://{self.host}:{self.port}"


def load_web_config(*, env: dict[str, str] | None = None, env_file_path: str | None = None) -> WebConfig:
    env = env or dict(os.environ)
    env_file_path = env_file_path or str(DEFAULT_ENV_FILE)
    env_file = parse_env_file(Path(env_file_path).expanduser())
    host = first_value(env, env_file, "WEB_HOST") or "127.0.0.1"
    port = int(first_value(env, env_file, "WEB_PORT") or "8790")
    title = first_value(env, env_file, "WEB_TITLE") or "JHora Astrology Portal"
    public_base_url = first_value(env, env_file, "WEB_PUBLIC_BASE_URL")
    out_root_raw = first_value(env, env_file, "WEB_OUT_ROOT")
    out_root = Path(out_root_raw).expanduser().resolve() if out_root_raw else DEFAULT_OUT_ROOT.resolve()
    max_concurrent_jobs = int(first_value(env, env_file, "WEB_MAX_CONCURRENT_JOBS") or "2")
    auth_enabled = (first_value(env, env_file, "WEB_AUTH_ENABLED") or "1").strip().lower() in {"1", "true", "yes", "on"}
    login_password = first_value(env, env_file, "WEB_LOGIN_PASSWORD")
    session_secret = first_value(env, env_file, "WEB_SESSION_SECRET") or secrets.token_hex(32)
    session_cookie_name = first_value(env, env_file, "WEB_SESSION_COOKIE_NAME") or "jhora_web_session"
    session_ttl_seconds = int(first_value(env, env_file, "WEB_SESSION_TTL_SECONDS") or "43200")
    session_secure_cookie = (first_value(env, env_file, "WEB_SESSION_COOKIE_SECURE") or "").strip().lower() in {"1", "true", "yes", "on"}
    if not first_value(env, env_file, "WEB_SESSION_COOKIE_SECURE") and public_base_url.startswith("https://"):
        session_secure_cookie = True
    return WebConfig(
        host=host,
        port=port,
        title=title,
        public_base_url=public_base_url,
        out_root=out_root,
        env_file=Path(env_file_path).expanduser().resolve(),
        max_concurrent_jobs=max(1, max_concurrent_jobs),
        auth_enabled=auth_enabled,
        login_password=login_password,
        session_secret=session_secret,
        session_cookie_name=session_cookie_name,
        session_ttl_seconds=max(300, session_ttl_seconds),
        session_secure_cookie=session_secure_cookie,
        app_version=load_project_version(),
    )


def make_request_id(prefix: str = "web") -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(3)}"


def create_session_token(config: WebConfig) -> str:
    expires_at = int(time.time()) + config.session_ttl_seconds
    nonce = secrets.token_hex(8)
    payload = f"{expires_at}:{nonce}"
    signature = hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{payload}:{signature}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def verify_session_token(config: WebConfig, token: str) -> bool:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        expires_raw, nonce, signature = decoded.split(":", 2)
        payload = f"{expires_raw}:{nonce}"
        expected = hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return False
        return int(expires_raw) >= int(time.time())
    except Exception:
        return False


def create_artifact_token(config: WebConfig, request_id: str, artifact_rel: Path) -> str:
    expires_at = int(time.time()) + config.session_ttl_seconds
    rel_path = artifact_rel.as_posix()
    payload = f"{expires_at}:{request_id}:{rel_path}"
    signature = hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{payload}:{signature}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def verify_artifact_token(config: WebConfig, token: str, request_id: str, artifact_rel: Path) -> bool:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        expires_raw, token_request_id, rel_path, signature = decoded.split(":", 3)
        payload = f"{expires_raw}:{token_request_id}:{rel_path}"
        expected = hmac.new(config.session_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return False
        if token_request_id != request_id or rel_path != artifact_rel.as_posix():
            return False
        return int(expires_raw) >= int(time.time())
    except Exception:
        return False


def build_artifact_download_url(config: WebConfig, request_id: str, artifact_rel: Path) -> str:
    token = create_artifact_token(config, request_id, artifact_rel)
    return f"/artifacts/{request_id}/{artifact_rel.as_posix()}?token={token}"


def parse_cookie_header(raw: str) -> SimpleCookie[str]:
    cookie = SimpleCookie()
    if raw:
        cookie.load(raw)
    return cookie


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_path, path)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def try_read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        return read_json(path), None
    except FileNotFoundError:
        return None, "missing"
    except json.JSONDecodeError:
        return None, "invalid_json"
    except OSError:
        return None, "io_error"


def request_dir_for(config: WebConfig, request_id: str) -> Path:
    return config.out_root / request_id


def status_snapshot_path_for(config: WebConfig, request_id: str) -> Path:
    return request_dir_for(config, request_id) / STATUS_SNAPSHOT_FILE


def build_transport_snapshot(config: WebConfig, request_id: str, warning: str, *, detail: str | None = None) -> dict[str, Any]:
    stable_snapshot, _ = try_read_json(status_snapshot_path_for(config, request_id))
    snapshot: dict[str, Any]
    if stable_snapshot and stable_snapshot.get("ok"):
        snapshot = dict(stable_snapshot)
    else:
        snapshot = {
            "ok": True,
            "request_id": request_id,
            "status": "unknown",
            "updated_at": now_iso(),
        }
    snapshot["ok"] = True
    snapshot["request_id"] = request_id
    snapshot["transport_warning"] = warning
    snapshot["transport_message"] = detail or "状态连接短暂中断，正在重试。"
    return snapshot


def is_process_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def build_job_command(config: WebConfig, request_id: str, payload: dict[str, Any]) -> list[str]:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "tools" / "openclaw_astrology_handoff.py"),
        "--name",
        str(payload["name"]),
        "--birth-date",
        str(payload["birth_date"]),
        "--birth-time",
        str(payload["birth_time"]),
        "--location-name",
        str(payload["location_name"]),
        "--question",
        str(payload.get("question") or "请做一份完整解读"),
        "--focus",
        str(payload.get("focus") or "full-life"),
        "--reader-mode",
        str(payload.get("reader_mode") or "all"),
        "--out-root",
        str(config.out_root),
        "--request-id",
        request_id,
    ]
    if payload.get("gender"):
        cmd.extend(["--gender", str(payload["gender"])])
    if payload.get("timezone") not in (None, ""):
        cmd.extend(["--timezone", str(payload["timezone"])])
    if payload.get("location_lat") not in (None, ""):
        cmd.extend(["--lat", str(payload["location_lat"])])
    if payload.get("location_lon") not in (None, ""):
        cmd.extend(["--lon", str(payload["location_lon"])])
    if payload.get("priority"):
        cmd.extend(["--priority", str(payload["priority"])])
    if payload.get("interaction_language"):
        cmd.extend(["--interaction-language", str(payload["interaction_language"])])
    if payload.get("report_language"):
        cmd.extend(["--report-language", str(payload["report_language"])])
    if payload.get("time_confidence"):
        cmd.extend(["--time-confidence", str(payload["time_confidence"])])
    return cmd


def build_initial_job_record(request_id: str, payload: dict[str, Any], cmd: list[str]) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "status": "queued",
        "pid": None,
        "command": cmd,
        "submission": payload,
        "returncode": None,
        "stdout_tail": "",
        "stderr_tail": "",
        "handoff_receipt": "",
        "docx_path": "",
        "report_path": "",
        "quality_gate_ok": False,
        "quality_gate_score": 0,
        "errors": [],
    }


def build_status_snapshot(config: WebConfig, request_id: str, *, persist: bool = True) -> dict[str, Any]:
    request_dir = request_dir_for(config, request_id)
    job_path = request_dir / "web_request.json"
    if not request_dir.exists():
        return {"ok": False, "error": "request_not_found", "request_id": request_id}

    stable_snapshot_path = status_snapshot_path_for(config, request_id)
    stable_snapshot, _ = try_read_json(stable_snapshot_path)
    snapshot: dict[str, Any]
    if stable_snapshot and stable_snapshot.get("ok"):
        snapshot = dict(stable_snapshot)
    else:
        snapshot = {"ok": True, "request_id": request_id, "status": "queued"}
    snapshot["ok"] = True
    snapshot["request_id"] = request_id
    transient_errors: list[str] = []

    job_record, job_error = try_read_json(job_path)
    if job_record:
        snapshot.update(job_record)
    elif job_error not in {None, "missing"}:
        transient_errors.append(f"web_request:{job_error}")

    handoff_receipt_path = request_dir / "openclaw_handoff_receipt.json"
    reading_state_path = request_dir / "pipeline_output" / "reading_state.json"
    acceptance_report_path = request_dir / "pipeline_output" / "e2e_acceptance_report.md"
    report_path = request_dir / "pipeline_output" / "report_user_visible.md"
    docx_path = request_dir / "pipeline_output" / "report_user_visible.docx"

    handoff, handoff_error = try_read_json(handoff_receipt_path)
    if handoff:
        snapshot["handoff_receipt"] = str(handoff_receipt_path)
        snapshot["quality_gate_ok"] = bool(handoff.get("quality_gate_ok"))
        snapshot["quality_gate_score"] = int(handoff.get("quality_gate_score") or 0)
        snapshot["quality_gate_passed"] = int(handoff.get("quality_gate_passed") or 0)
        snapshot["quality_gate_total"] = int(handoff.get("quality_gate_total") or 0)
        snapshot["handoff_errors"] = handoff.get("errors") or []
        snapshot["report_path"] = str(report_path) if report_path.exists() else ""
        snapshot["docx_path"] = str(docx_path) if docx_path.exists() else ""
        if handoff.get("pipeline_returncode") == 0 and handoff.get("quality_gate_ok") and docx_path.exists():
            snapshot["status"] = "completed"
        elif handoff.get("pipeline_returncode") not in (None, 0):
            snapshot["status"] = "failed"
            if handoff.get("errors"):
                snapshot["failure_reason"] = str((handoff.get("errors") or ["failed"])[0])
    elif handoff_error not in {None, "missing"}:
        transient_errors.append(f"handoff:{handoff_error}")

    reading_state, reading_state_error = try_read_json(reading_state_path)
    if reading_state:
        snapshot["reading_state"] = {
            "status": reading_state.get("status"),
            "current_mode": reading_state.get("current_mode"),
            "completed_modes": reading_state.get("completed_modes", []),
        }
        if snapshot.get("status") not in {"completed", "failed"}:
            snapshot["status"] = "running"
    elif reading_state_error not in {None, "missing"}:
        transient_errors.append(f"reading_state:{reading_state_error}")

    if acceptance_report_path.exists():
        snapshot["acceptance_report_path"] = str(acceptance_report_path)

    pid = snapshot.get("pid")
    if snapshot.get("status") in {"queued", "running"} and not is_process_alive(pid):
        if snapshot.get("status") != "completed" and snapshot.get("status") != "failed":
            snapshot["status"] = "unknown"

    if snapshot.get("status") == "failed":
        stderr_tail = str(snapshot.get("stderr_tail") or "").strip()
        handoff_errors = snapshot.get("handoff_errors") or snapshot.get("errors") or []
        if not snapshot.get("failure_reason") and handoff_errors:
            snapshot["failure_reason"] = str(handoff_errors[0])
        if stderr_tail:
            lines = [line.strip() for line in stderr_tail.splitlines() if line.strip()]
            if lines:
                snapshot["failure_detail"] = lines[-1]
        if not snapshot.get("failure_detail") and snapshot.get("failure_reason") == "quality_gate_failed":
            score = snapshot.get("quality_gate_score") or 0
            passed = snapshot.get("quality_gate_passed") or 0
            total = snapshot.get("quality_gate_total") or 0
            remaining = max(0, total - passed)
            if total:
                snapshot["failure_detail"] = f"还有 {remaining} 处内容建议再确认（已核对 {passed}/{total} 项，整体完成度 {score}/100）"
            elif score:
                snapshot["failure_detail"] = f"还有少量内容建议再确认（整体完成度 {score}/100）"
            else:
                snapshot["failure_detail"] = "这份内容已经成稿，但还差最后几处确认。"
        if not snapshot.get("failure_detail") and snapshot.get("failure_reason"):
            snapshot["failure_detail"] = str(snapshot["failure_reason"])

    download_urls: dict[str, str] = {}
    if docx_path.exists():
        download_urls["docx"] = build_artifact_download_url(config, request_id, Path("pipeline_output/report_user_visible.docx"))
    if report_path.exists():
        download_urls["markdown"] = build_artifact_download_url(config, request_id, Path("pipeline_output/report_user_visible.md"))
    if acceptance_report_path.exists():
        download_urls["acceptance_report"] = build_artifact_download_url(config, request_id, Path("pipeline_output/e2e_acceptance_report.md"))
    if download_urls:
        snapshot["download_urls"] = download_urls
    elif "download_urls" in snapshot:
        snapshot.pop("download_urls", None)

    if transient_errors:
        snapshot["transport_warning"] = "status_snapshot_retry"
        snapshot["transport_message"] = "状态正在刷新，已保留最近一次进度。"
        snapshot["transport_errors"] = transient_errors
    else:
        snapshot.pop("transport_warning", None)
        snapshot.pop("transport_message", None)
        snapshot.pop("transport_errors", None)
        if persist and snapshot.get("ok"):
            write_json(stable_snapshot_path, snapshot)
    return snapshot


def refresh_status_snapshot(config: WebConfig, request_id: str) -> None:
    try:
        build_status_snapshot(config, request_id, persist=True)
    except Exception:
        return


class ConfiguredHTTPServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], request_handler_class: type[BaseHTTPRequestHandler], *, config: WebConfig) -> None:
        self.config = config
        self.job_queue: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue()
        super().__init__(server_address, request_handler_class)
        self._start_workers()
        self._recover_pending_requests()

    def _start_workers(self) -> None:
        for index in range(self.config.max_concurrent_jobs):
            thread = threading.Thread(target=self._worker_loop, name=f"jhora-worker-{index + 1}", daemon=True)
            thread.start()

    def _worker_loop(self) -> None:
        while True:
            request_id, payload = self.job_queue.get()
            try:
                self._run_request_job(request_id, payload)
            finally:
                self.job_queue.task_done()

    def _recover_pending_requests(self) -> None:
        if not self.config.out_root.exists():
            return
        for request_dir in sorted(self.config.out_root.iterdir(), key=lambda item: item.stat().st_mtime):
            if not request_dir.is_dir():
                continue
            record_path = request_dir / "web_request.json"
            submission_path = request_dir / "web_submission.json"
            if not record_path.exists() or not submission_path.exists():
                continue
            record, record_error = try_read_json(record_path)
            payload, payload_error = try_read_json(submission_path)
            if record_error or payload_error or not record or not payload:
                continue
            if record.get("status") not in {"queued", "running", "unknown"}:
                continue
            record["status"] = "queued"
            record["pid"] = None
            record["updated_at"] = now_iso()
            write_json(record_path, record)
            refresh_status_snapshot(self.config, request_dir.name)
            self.job_queue.put((request_dir.name, payload))

    def launch_request(self, request_id: str, payload: dict[str, Any]) -> None:
        request_dir = request_dir_for(self.config, request_id)
        request_dir.mkdir(parents=True, exist_ok=True)
        cmd = build_job_command(self.config, request_id, payload)
        write_json(request_dir / "web_submission.json", payload)
        write_json(request_dir / "web_request.json", build_initial_job_record(request_id, payload, cmd))
        refresh_status_snapshot(self.config, request_id)
        self.job_queue.put((request_id, payload))

    def _run_request_job(self, request_id: str, payload: dict[str, Any]) -> None:
        request_dir = request_dir_for(self.config, request_id)
        cmd = build_job_command(self.config, request_id, payload)
        record_path = request_dir / "web_request.json"
        record, record_error = try_read_json(record_path)
        if record_error or not record:
            record = build_initial_job_record(request_id, payload, cmd)
        proc = subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(PROJECT_ROOT),
            env={**os.environ, "PROJECT_ROOT": str(PROJECT_ROOT), "OPENCLAW_WORKSPACE": str(PROJECT_ROOT)},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        record["status"] = "running"
        record["pid"] = proc.pid
        record["updated_at"] = now_iso()
        write_json(record_path, record)
        refresh_status_snapshot(self.config, request_id)

        stdout, stderr = proc.communicate()
        handoff_receipt_path = request_dir / "openclaw_handoff_receipt.json"
        handoff, handoff_error = try_read_json(handoff_receipt_path)
        if handoff_error or not handoff:
            handoff = {}
        record["returncode"] = proc.returncode
        record["stdout_tail"] = (stdout or "")[-4000:]
        record["stderr_tail"] = (stderr or "")[-4000:]
        record["handoff_receipt"] = str(handoff_receipt_path) if handoff_receipt_path.exists() else ""
        record["quality_gate_ok"] = bool(handoff.get("quality_gate_ok"))
        record["quality_gate_score"] = int(handoff.get("quality_gate_score") or 0)
        record["report_path"] = str((request_dir / "pipeline_output" / "report_user_visible.md")) if (request_dir / "pipeline_output" / "report_user_visible.md").exists() else ""
        record["docx_path"] = str((request_dir / "pipeline_output" / "report_user_visible.docx")) if (request_dir / "pipeline_output" / "report_user_visible.docx").exists() else ""
        record["errors"] = handoff.get("errors") or []
        if proc.returncode == 0 and handoff.get("quality_gate_ok") and record["docx_path"]:
            record["status"] = "completed"
        else:
            record["status"] = "failed"
        record["updated_at"] = now_iso()
        write_json(record_path, record)
        refresh_status_snapshot(self.config, request_id)


class WebHandler(BaseHTTPRequestHandler):
    server_version = "JHoraWebApp/1.0"

    @property
    def app(self) -> ConfiguredHTTPServer:
        return self.server  # type: ignore[return-value]

    def is_authenticated(self) -> bool:
        if not self.app.config.auth_enabled:
            return True
        cookie = parse_cookie_header(self.headers.get("Cookie", ""))
        morsel = cookie.get(self.app.config.session_cookie_name)
        if not morsel:
            return False
        return verify_session_token(self.app.config, morsel.value)

    def require_auth(self) -> bool:
        if self.is_authenticated():
            return True
        self.respond_json({"ok": False, "error": "unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
        return False

    def has_valid_artifact_token(self, parsed_path: Any) -> bool:
        remainder = parsed_path.path[len("/artifacts/") :].strip("/")
        parts = [unquote(part) for part in remainder.split("/") if part]
        if len(parts) < 2:
            return False
        request_id = parts[0]
        artifact_rel = Path(*parts[1:])
        token = (parse_qs(parsed_path.query).get("token") or [""])[0]
        if not token:
            return False
        return verify_artifact_token(self.app.config, token, request_id, artifact_rel)

    def set_session_cookie(self) -> None:
        token = create_session_token(self.app.config)
        cookie = SimpleCookie()
        cookie[self.app.config.session_cookie_name] = token
        cookie[self.app.config.session_cookie_name]["path"] = "/"
        cookie[self.app.config.session_cookie_name]["httponly"] = True
        cookie[self.app.config.session_cookie_name]["samesite"] = "Lax"
        cookie[self.app.config.session_cookie_name]["max-age"] = str(self.app.config.session_ttl_seconds)
        if self.app.config.session_secure_cookie:
            cookie[self.app.config.session_cookie_name]["secure"] = True
        self.send_header("Set-Cookie", cookie.output(header="").strip())

    def clear_session_cookie(self) -> None:
        cookie = SimpleCookie()
        cookie[self.app.config.session_cookie_name] = ""
        cookie[self.app.config.session_cookie_name]["path"] = "/"
        cookie[self.app.config.session_cookie_name]["httponly"] = True
        cookie[self.app.config.session_cookie_name]["samesite"] = "Lax"
        cookie[self.app.config.session_cookie_name]["expires"] = "Thu, 01 Jan 1970 00:00:00 GMT"
        cookie[self.app.config.session_cookie_name]["max-age"] = "0"
        if self.app.config.session_secure_cookie:
            cookie[self.app.config.session_cookie_name]["secure"] = True
        self.send_header("Set-Cookie", cookie.output(header="").strip())

    def read_json_body(self) -> dict[str, Any] | None:
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self.respond_json({"ok": False, "error": "invalid_json"}, status=HTTPStatus.BAD_REQUEST)
            return None

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._do_GET()
        except BrokenPipeError:
            return
        except Exception:
            try:
                self.respond_json({"ok": False, "error": "internal_error"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            except BrokenPipeError:
                return

    def _do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/health":
            self.respond_json(
                {
                    "status": "ok",
                    "version": self.app.config.app_version,
                    "title": self.app.config.title,
                    "public_url": self.app.config.public_url,
                    "out_root": str(self.app.config.out_root),
                }
            )
            return
        if path == "/api/me":
            self.respond_json(
                {
                    "ok": True,
                    "authenticated": self.is_authenticated(),
                    "auth_enabled": self.app.config.auth_enabled,
                    "title": self.app.config.title,
                    "version": self.app.config.app_version,
                }
            )
            return
        if path == "/api/requests":
            if not self.require_auth():
                return
            self.respond_json(self.list_requests())
            return
        if path.startswith("/api/requests/"):
            if not self.require_auth():
                return
            request_id = path.rsplit("/", 1)[-1]
            try:
                snapshot = build_status_snapshot(self.app.config, request_id)
            except Exception:
                request_dir = request_dir_for(self.app.config, request_id)
                if not request_dir.exists():
                    self.respond_json({"ok": False, "error": "request_not_found", "request_id": request_id}, status=HTTPStatus.NOT_FOUND)
                    return
                snapshot = build_transport_snapshot(self.app.config, request_id, "status_unavailable")
            if not snapshot.get("ok"):
                self.respond_json(snapshot, status=HTTPStatus.NOT_FOUND)
                return
            self.respond_json(snapshot)
            return
        if path.startswith("/artifacts/"):
            if not self.is_authenticated() and not self.has_valid_artifact_token(parsed):
                self.respond_json({"ok": False, "error": "unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
                return
            self.serve_artifact(path)
            return
        self.serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._do_POST()
        except BrokenPipeError:
            return
        except Exception:
            try:
                self.respond_json({"ok": False, "error": "internal_error"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            except BrokenPipeError:
                return

    def _do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            payload = self.read_json_body()
            if payload is None:
                return
            password = str(payload.get("password") or "")
            if not self.app.config.auth_enabled:
                self.respond_json({"ok": True, "authenticated": True})
                return
            if not self.app.config.login_password:
                self.respond_json({"ok": False, "error": "missing_login_password"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            if not hmac.compare_digest(password, self.app.config.login_password):
                self.respond_json({"ok": False, "error": "invalid_password"}, status=HTTPStatus.UNAUTHORIZED)
                return
            body = json.dumps({"ok": True, "authenticated": True}, ensure_ascii=False).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.set_session_cookie()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/api/logout":
            body = json.dumps({"ok": True, "authenticated": False}, ensure_ascii=False).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.clear_session_cookie()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path != "/api/requests":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not self.require_auth():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        prepared_payload, error = prepare_submission(payload)
        if error:
            self.respond_json({"ok": False, "error": error}, status=HTTPStatus.BAD_REQUEST)
            return
        request_id = make_request_id()
        self.app.launch_request(request_id, prepared_payload)
        self.respond_json(
            {
                "ok": True,
                "request_id": request_id,
                "status_url": f"/api/requests/{request_id}",
            },
            status=HTTPStatus.ACCEPTED,
        )

    def serve_static(self, path: str) -> None:
        normalized = path or "/"
        if normalized == "/":
            normalized = "/index.html"
        candidate = (STATIC_ROOT / normalized.lstrip("/")).resolve()
        if not str(candidate).startswith(str(STATIC_ROOT.resolve())) or not candidate.exists() or not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = candidate.read_bytes()
        mime, _ = mimetypes.guess_type(str(candidate))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-JHora-Version", self.app.config.app_version)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_artifact(self, path: str) -> None:
        remainder = path[len("/artifacts/") :].strip("/")
        parts = [unquote(part) for part in remainder.split("/") if part]
        if len(parts) < 2:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        request_id = parts[0]
        artifact_rel = Path(*parts[1:])
        request_dir = request_dir_for(self.app.config, request_id).resolve()
        artifact_path = (request_dir / artifact_rel).resolve()
        if not str(artifact_path).startswith(str(request_dir)) or not artifact_path.exists() or not artifact_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = artifact_path.read_bytes()
        mime, _ = mimetypes.guess_type(str(artifact_path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        if artifact_path.suffix.lower() == ".docx":
            self.send_header("Content-Disposition", f'attachment; filename="{artifact_path.name}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def list_requests(self) -> dict[str, Any]:
        requests: list[dict[str, Any]] = []
        if self.app.config.out_root.exists():
            for request_dir in sorted(self.app.config.out_root.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True):
                if not request_dir.is_dir():
                    continue
                try:
                    snapshot = build_status_snapshot(self.app.config, request_dir.name)
                except Exception:
                    snapshot = build_transport_snapshot(self.app.config, request_dir.name, "status_unavailable")
                if snapshot.get("ok"):
                    requests.append(
                        {
                            "request_id": snapshot["request_id"],
                            "status": snapshot.get("status"),
                            "created_at": snapshot.get("created_at"),
                            "updated_at": snapshot.get("updated_at"),
                            "quality_gate_ok": snapshot.get("quality_gate_ok"),
                            "quality_gate_score": snapshot.get("quality_gate_score"),
                        }
                    )
                if len(requests) >= 20:
                    break
        return {"ok": True, "requests": requests}

    def respond_json(self, payload: dict[str, Any], *, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-JHora-Version", self.app.config.app_version)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


def validate_submission(payload: dict[str, Any]) -> str | None:
    required = ("name", "birth_date", "birth_time", "location_name")
    for key in required:
        if not str(payload.get(key) or "").strip():
            return f"missing_{key}"
    return None


def prepare_submission(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    error = validate_submission(payload)
    if error:
        return None, error

    normalized = dict(payload)
    location_name = str(normalized.get("location_name") or "").strip()
    resolved = resolve_location(location_name, CITY_INDEX)
    lat = resolved.get("lat")
    lon = resolved.get("lon")
    if lat is None or lon is None:
        return None, "unresolvable_location"

    normalized["location_name"] = str(resolved.get("name") or location_name)
    normalized["location_lat"] = lat
    normalized["location_lon"] = lon
    return normalized, None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Minimal web frontend for JHora astrology workflow")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Optional env file")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_web_config(env_file_path=args.env_file)
    if config.auth_enabled and not config.login_password:
        raise SystemExit("WEB_AUTH_ENABLED=1 but WEB_LOGIN_PASSWORD is empty")
    config.out_root.mkdir(parents=True, exist_ok=True)
    server = ConfiguredHTTPServer((config.host, config.port), WebHandler, config=config)
    print(
        json.dumps(
            {
                "status": "listening",
                "title": config.title,
                "web_url": config.public_url,
                "host": config.host,
                "port": config.port,
                "out_root": str(config.out_root),
                "env_file": str(config.env_file),
                "max_concurrent_jobs": config.max_concurrent_jobs,
                "auth_enabled": config.auth_enabled,
            },
            ensure_ascii=False,
        )
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
