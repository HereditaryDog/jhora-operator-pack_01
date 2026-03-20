from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env.local"
ENV_VAR_PATTERN = re.compile(r"\$(\w+)|\$\{([^}]+)\}")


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


def expand_env_refs(raw: str, scope: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2) or ""
        return scope.get(name, match.group(0))

    return ENV_VAR_PATTERN.sub(replace, raw)


def first_value(env: dict[str, str], env_file: dict[str, str], *names: str) -> str:
    for name in names:
        file_value = env_file.get(name, "").strip()
        if file_value:
            return file_value
        value = env.get(name, "").strip()
        if value:
            return value
    return ""


def parse_bool(raw: str, default: bool = False) -> bool:
    if not raw:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def resolve_value(raw: str, scope: dict[str, str]) -> str:
    return expand_env_refs(raw, scope).strip()


def resolve_path(raw: str, scope: dict[str, str]) -> str:
    if not raw:
        return ""
    expanded = expand_env_refs(raw, scope)
    return str(Path(expanded).expanduser().resolve())


@dataclass
class FeishuConfig:
    app_id: str
    app_secret: str
    verify_token: str
    encrypt_key: str
    enable_real_send: bool
    enable_signature_verify: bool
    base_url: str
    webhook_host: str
    webhook_port: int
    webhook_path: str
    public_base_url: str
    work_root: str
    report_chunk_size: int
    require_group_mention: bool
    dry_run_sender: bool
    default_reply_mode: str
    bot_name: str
    reader_base_url: str
    reader_api_key: str
    reader_model: str
    reader_mode: str
    reader_max_tokens: int
    agent_mode: str
    openclaw_agent_command: str
    openclaw_timeout_seconds: int
    mock_report_path: str

    def missing_required_for_real(self) -> list[str]:
        missing: list[str] = []
        if not self.app_id:
            missing.append("FEISHU_APP_ID")
        if not self.app_secret:
            missing.append("FEISHU_APP_SECRET")
        return missing

    def redacted(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("app_id", "app_secret", "reader_api_key"):
            value = str(payload.get(key) or "")
            payload[key] = value[:4] + "..." if value else ""
        return payload

    @property
    def webhook_url(self) -> str:
        return f"http://{self.webhook_host}:{self.webhook_port}{self.webhook_path}"

    @property
    def public_webhook_url(self) -> str:
        if self.public_base_url:
            return f"{self.public_base_url.rstrip('/')}{self.webhook_path}"
        return self.webhook_url


def load_feishu_config(*, env: dict[str, str] | None = None, env_file_path: str | None = None) -> FeishuConfig:
    env = env or dict(os.environ)
    env_file = parse_env_file(Path(env_file_path).expanduser()) if env_file_path else parse_env_file(DEFAULT_ENV_FILE)
    scope = {
        **{key: str(value) for key, value in env.items()},
        **{key: str(value) for key, value in env_file.items()},
    }
    scope.setdefault("PROJECT_ROOT", str(PROJECT_ROOT))
    scope.setdefault("OPENCLAW_WORKSPACE", scope["PROJECT_ROOT"])
    scope.setdefault("HOME", str(Path.home()))

    reader_base_url = resolve_value(first_value(env, env_file, "FEISHU_READER_BASE_URL", "READER_BASE_URL", "OPENAI_BASE_URL"), scope)
    reader_api_key = resolve_value(first_value(env, env_file, "FEISHU_READER_API_KEY", "READER_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"), scope)
    reader_model = resolve_value(first_value(env, env_file, "FEISHU_READER_MODEL", "READER_MODEL", "OPENAI_MODEL"), scope)
    raw_enable_real_send = resolve_value(first_value(env, env_file, "FEISHU_ENABLE_REAL_SEND"), scope)
    if raw_enable_real_send:
        enable_real_send = parse_bool(raw_enable_real_send, default=False)
        dry_run_sender = not enable_real_send
    else:
        dry_run_sender = parse_bool(resolve_value(first_value(env, env_file, "FEISHU_DRY_RUN_SENDER"), scope), default=False)
        enable_real_send = not dry_run_sender
    return FeishuConfig(
        app_id=resolve_value(first_value(env, env_file, "FEISHU_APP_ID"), scope),
        app_secret=resolve_value(first_value(env, env_file, "FEISHU_APP_SECRET"), scope),
        verify_token=resolve_value(first_value(env, env_file, "FEISHU_VERIFY_TOKEN"), scope),
        encrypt_key=resolve_value(first_value(env, env_file, "FEISHU_ENCRYPT_KEY"), scope),
        enable_real_send=enable_real_send,
        enable_signature_verify=parse_bool(resolve_value(first_value(env, env_file, "FEISHU_ENABLE_SIGNATURE_VERIFY"), scope), default=False),
        base_url=resolve_value(first_value(env, env_file, "FEISHU_BASE_URL"), scope) or "https://open.feishu.cn/open-apis",
        webhook_host=resolve_value(first_value(env, env_file, "FEISHU_WEBHOOK_HOST"), scope) or "127.0.0.1",
        webhook_port=int(resolve_value(first_value(env, env_file, "FEISHU_WEBHOOK_PORT"), scope) or "8787"),
        webhook_path=resolve_value(first_value(env, env_file, "FEISHU_WEBHOOK_PATH"), scope) or "/feishu/webhook",
        public_base_url=resolve_value(first_value(env, env_file, "FEISHU_PUBLIC_BASE_URL"), scope),
        work_root=resolve_path(first_value(env, env_file, "FEISHU_WORK_ROOT"), scope) or str((PROJECT_ROOT / "out" / "feishu_real").resolve()),
        report_chunk_size=int(resolve_value(first_value(env, env_file, "FEISHU_REPORT_CHUNK_SIZE"), scope) or "3200"),
        require_group_mention=parse_bool(resolve_value(first_value(env, env_file, "FEISHU_REQUIRE_GROUP_MENTION"), scope), default=True),
        dry_run_sender=dry_run_sender,
        default_reply_mode=resolve_value(first_value(env, env_file, "FEISHU_DEFAULT_REPLY_MODE"), scope) or "file_then_chunked_full_report",
        bot_name=resolve_value(first_value(env, env_file, "FEISHU_BOT_NAME"), scope) or "astro-bot",
        reader_base_url=reader_base_url,
        reader_api_key=reader_api_key,
        reader_model=reader_model or "gemini-3.1-pro-preview",
        reader_mode=resolve_value(first_value(env, env_file, "FEISHU_READER_MODE"), scope) or "all",
        reader_max_tokens=int(resolve_value(first_value(env, env_file, "FEISHU_READER_MAX_TOKENS"), scope) or "12000"),
        agent_mode=resolve_value(first_value(env, env_file, "FEISHU_AGENT_MODE", "OPENCLAW_AGENT_MODE"), scope) or "openclaw",
        openclaw_agent_command=resolve_value(first_value(env, env_file, "OPENCLAW_AGENT_COMMAND"), scope),
        openclaw_timeout_seconds=int(resolve_value(first_value(env, env_file, "OPENCLAW_AGENT_TIMEOUT"), scope) or "300"),
        mock_report_path=resolve_path(first_value(env, env_file, "FEISHU_MOCK_REPORT_PATH"), scope),
    )


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
