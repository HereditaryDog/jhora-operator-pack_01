from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib import error, request

from language_utils import analyze_language_consistency, extract_language_targets
from report_assembler import modes_for_requested_run


DEFAULT_MODES = [
    "summary",
    "volume_1",
    "volume_2",
    "volume_3",
    "volume_4",
    "volume_5",
    "volume_6",
    "volume_7",
    "follow_up",
]
BASE_URL_POLICY = (
    "normalize base URL, collapse duplicated scheme prefixes, then probe /v1/responses, /v1/chat/completions, /chat/completions, "
    "/v1/messages, /messages, and finally curl /v1/chat/completions"
)
DEFAULT_MODEL_FALLBACKS = ["gpt-5", "gpt-5.1"]
DEFAULT_GEMINI_FALLBACKS = ["gemini-2.5-flash", "gemini-2.0-flash"]
DEFAULT_GEMINI_31_FALLBACKS = ["gemini-3.1-flash-lite-preview"]
DEFAULT_TOKEN_JSON_PATHS = [
    "access_token",
    "token",
    "tokens.access_token",
    "tokens.operator.access_token",
    "tokens.operator.token",
]
DEBUG_DIR = Path(__file__).resolve().parent / "out" / "reader_debug"

ZH_TRANSLATIONS = {
    "Sun": "太阳",
    "Moon": "月亮",
    "Mars": "火星",
    "Mercury": "水星",
    "Jupiter": "木星",
    "Venus": "金星",
    "Saturn": "土星",
}


def env_or(names: list[str]) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def env_list(names: list[str]) -> list[str]:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return [item.strip() for item in value.split(",") if item.strip()]
    return []


@dataclass
class AttemptResult:
    ok: bool
    text: str
    endpoint: str
    api_kind: str
    model: str
    status: int | None = None
    error: str | None = None


def read_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def write_text(path: str, content: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")


def read_json_file(path: str) -> dict[str, Any]:
    payload = json.loads(read_text(path))
    return payload if isinstance(payload, dict) else {}


def write_json_file(path: str, payload: dict[str, Any]) -> None:
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def normalize_base_url(base_url: str) -> str:
    normalized = base_url.strip().rstrip("/")
    normalized = re.sub(r"^(https?://)(https?://)+", r"\1", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"/v1$", "", normalized, flags=re.IGNORECASE)
    return normalized


def is_gemini_openai_compat_base(base_url: str) -> bool:
    return "generativelanguage.googleapis.com" in normalize_base_url(base_url)


def update_payload_mode(payload: str, mode: str) -> str:
    if re.search(r"^MODE:\s*.+$", payload, flags=re.MULTILINE):
        return re.sub(r"^MODE:\s*.+$", f"MODE: {mode}", payload, flags=re.MULTILINE)
    return f"MODE: {mode}\n\n{payload}"


def _translate_planet_list_to_zh(raw: str) -> str:
    names = [item.strip() for item in raw.split(",") if item.strip()]
    return "、".join(ZH_TRANSLATIONS.get(name, name) for name in names)


def normalize_report_language_text(text: str, expected_report_language: str) -> str:
    if expected_report_language != "zh-CN":
        return text

    normalized = text
    normalized = normalized.replace(
        "No strong named Yoga is available in the current compute facts.",
        "当前计算事实中没有足够强的已命名 Yoga 格局。",
    )

    def replace_shadbala(match: re.Match[str]) -> str:
        prefix = match.group(1) or ""
        strongest = _translate_planet_list_to_zh(match.group(2))
        weakest = _translate_planet_list_to_zh(match.group(3))
        suffix = match.group(4) or ""
        translated = (
            f"{prefix}Shadbala 显示，本命盘中最强的行星是 {strongest}，"
            f"最弱的行星是 {weakest}。{suffix}"
        )
        return translated

    normalized = re.sub(
        r"(\*\*)?Shadbala ranks ([A-Za-z,\s]+?) as the strongest planets and ([A-Za-z,\s]+?) as the weakest planets in this chart\.(\*\*)?",
        replace_shadbala,
        normalized,
    )
    normalized = normalized.replace(
        "Use these strength scores to weight interpretation: stronger planets deserve more interpretive emphasis, while weaker planets need more caution, support, or remediation in the final reading.",
        "这些力量分数会直接改变解读权重：更强的行星应当被赋予更高的解释优先级，而较弱的行星则需要更多谨慎、支持与调理建议。",
    )
    return normalized


def build_user_content(
    prompt_text: str,
    payload_text: str,
    mode: str,
    *,
    automated_multi_volume: bool,
) -> str:
    return (
        "You must follow the system prompt and requested mode exactly.\n"
        f"Requested mode: {mode}\n\n"
        f"AUTOMATED_MULTI_VOLUME: {'true' if automated_multi_volume else 'false'}\n\n"
        "--- BEGIN PAYLOAD ---\n"
        f"{payload_text.strip()}\n"
        "--- END PAYLOAD ---\n"
        "If payload MODE conflicts with requested mode, requested mode wins."
    )


def extract_ephemeris_visual_refs(payload_text: str) -> list[dict[str, str]]:
    references: list[dict[str, str]] = []
    for raw_line in payload_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("EPHEMERIS_VISUAL_REF:"):
            continue
        raw_fields = line.split(":", 1)[1].strip()
        parsed: dict[str, str] = {}
        for chunk in raw_fields.split("|"):
            if "=" not in chunk:
                continue
            key, value = chunk.split("=", 1)
            parsed[key.strip()] = value.strip()
        if parsed.get("image"):
            references.append(parsed)
    return references


def image_path_to_data_url(path: str) -> str:
    file_path = Path(path)
    mime_type = mimetypes.guess_type(file_path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(file_path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def build_gemini_user_message_content(user_content: str, payload_text: str) -> str | list[dict[str, Any]]:
    references = extract_ephemeris_visual_refs(payload_text)
    if not references:
        return user_content

    content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                f"{user_content}\n\n"
                "The attached ephemeris page images are the only authoritative source for transit astronomy. "
                "Use them for specific transit positions and do not infer or calculate missing transit placements yourself."
            ),
        }
    ]
    for index, reference in enumerate(references, start=1):
        date_label = reference.get("date", "")
        pdf_name = Path(reference.get("pdf", "")).name
        page_label = reference.get("page", "")
        content.append(
            {
                "type": "text",
                "text": (
                    f"Ephemeris reference {index}: target date {date_label}; "
                    f"source {pdf_name}; page {page_label}."
                ),
            }
        )
        try:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_path_to_data_url(reference["image"]),
                    },
                }
            )
        except Exception as exc:  # noqa: BLE001
            content.append(
                {
                    "type": "text",
                    "text": f"Warning: failed to attach ephemeris image {reference['image']}: {exc}",
                }
            )
    return content


def parse_bool_env(name: str) -> bool:
    value = os.getenv(name, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def parse_fallback_models(args_models: list[str], env_value: str | None, *, strict_model: bool = False) -> list[str]:
    out: list[str] = []
    for m in args_models:
        if m and m not in out:
            out.append(m)
    if env_value:
        for m in [x.strip() for x in env_value.split(",") if x.strip()]:
            if m not in out:
                out.append(m)
    if strict_model:
        return out[:1]
    primary = out[0] if out else ""
    if primary.startswith("gpt-5"):
        for m in DEFAULT_MODEL_FALLBACKS:
            if m not in out:
                out.append(m)
    if primary.startswith("gemini-3.1"):
        for m in DEFAULT_GEMINI_31_FALLBACKS:
            if m not in out:
                out.append(m)
    elif primary.startswith("gemini-"):
        for m in DEFAULT_GEMINI_FALLBACKS:
            if m not in out:
                out.append(m)
    return out


def walk_json_path(payload: Any, path_expr: str) -> str:
    current = payload
    for part in path_expr.split("."):
        if not isinstance(current, dict) or part not in current:
            return ""
        current = current[part]
    if isinstance(current, str):
        return current.strip()
    return ""


def parse_token_payload(raw: str, json_paths: list[str]) -> str:
    text = raw.strip()
    if not text:
        return ""

    if text.startswith("{") or text.startswith("["):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return text
        for path_expr in json_paths:
            token = walk_json_path(payload, path_expr)
            if token:
                return token
        return ""

    return text


def resolve_bearer_token(
    *,
    inline_token: str,
    token_file: str,
    token_command: str,
    token_json_paths: list[str],
) -> str:
    if inline_token.strip():
        return inline_token.strip()

    if token_file.strip():
        raw = Path(token_file).expanduser().read_text(encoding="utf-8")
        token = parse_token_payload(raw, token_json_paths)
        if token:
            return token

    if token_command.strip():
        proc = subprocess.run(  # noqa: S603
            token_command,
            shell=True,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"token_command_failed: {proc.stderr.strip()[:400]}")
        token = parse_token_payload(proc.stdout, token_json_paths)
        if token:
            return token

    return ""


def update_state_file(
    state_path: str,
    *,
    status: str,
    current_mode: str,
    completed_modes: list[str],
    output_file: Path | None = None,
    meta_file: Path | None = None,
    warning: str | None = None,
) -> None:
    if not state_path:
        return

    path = Path(state_path)
    if not path.exists():
        return

    state = read_json_file(str(path))
    state["status"] = status
    state["current_mode"] = current_mode
    state["completed_modes"] = completed_modes

    notes = state.setdefault("notes", {})
    warnings = notes.setdefault("warnings", [])
    if warning and warning not in warnings:
        warnings.append(warning)

    artifacts = state.setdefault("artifacts", {})
    if output_file is not None:
        artifacts[f"reading_{current_mode}"] = str(output_file)
    if meta_file is not None:
        artifacts[f"reading_{current_mode}_meta"] = str(meta_file)

    write_json_file(str(path), state)


def candidate_calls(base_url: str, model: str, system_prompt: str, user_content: str, max_tokens: int, temperature: float) -> list[dict[str, Any]]:
    b = normalize_base_url(base_url)
    return [
        {
            "name": "openai-responses",
            "url": f"{b}/v1/responses",
            "headers": {"Content-Type": "application/json"},
            "body": {
                "model": model,
                "input": [
                    {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                    {"role": "user", "content": [{"type": "input_text", "text": user_content}]},
                ],
                "max_output_tokens": max_tokens,
                "temperature": temperature,
            },
        },
        {
            "name": "openai-chat-completions",
            "url": f"{b}/v1/chat/completions",
            "headers": {"Content-Type": "application/json"},
            "body": {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        },
        {
            "name": "openai-chat-completions-alt",
            "url": f"{b}/chat/completions",
            "headers": {"Content-Type": "application/json"},
            "body": {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        },
        {
            "name": "anthropic-messages",
            "url": f"{b}/v1/messages",
            "headers": {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            },
            "body": {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_content}],
            },
        },
        {
            "name": "anthropic-messages-alt",
            "url": f"{b}/messages",
            "headers": {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            },
            "body": {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_content}],
            },
        },
    ]


def extract_text(api_kind: str, payload: dict[str, Any]) -> str:
    if api_kind == "openai-responses":
        out = payload.get("output") or []
        chunks: list[str] = []
        for item in out:
            for c in item.get("content", []) or []:
                t = c.get("text")
                if t:
                    chunks.append(str(t))
        if chunks:
            return "\n".join(chunks).strip()
        # compatibility fallback
        text = payload.get("output_text")
        if text:
            return str(text).strip()
    elif "openai-chat-completions" in api_kind:
        choices = payload.get("choices") or []
        if choices:
            msg = (choices[0] or {}).get("message") or {}
            content = msg.get("content")
            if isinstance(content, str):
                return content.strip()
    elif "anthropic-messages" in api_kind:
        content = payload.get("content") or []
        chunks: list[str] = []
        for c in content:
            if c.get("type") == "text" and c.get("text"):
                chunks.append(str(c.get("text")))
        if chunks:
            return "\n".join(chunks).strip()
    return ""


def post_json(url: str, headers: dict[str, str], body: dict[str, Any], timeout: int) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8")
    req = request.Request(url=url, data=data, method="POST")
    for k, v in headers.items():
        req.add_header(k, v)
    with request.urlopen(req, timeout=timeout) as resp:  # nosec B310
        raw = resp.read().decode("utf-8", errors="replace")
        if not raw.strip():
            return resp.status, {}
        return resp.status, parse_json_loose(raw)


def safe_http_error_body(exc: error.HTTPError) -> str:
    if not hasattr(exc, "read"):
        return ""
    try:
        return exc.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return ""


def parse_json_loose(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if not text:
        return {}

    try:
        payload = json.loads(text)
        return payload if isinstance(payload, dict) else {"value": payload}
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        idx = 0
        parsed: list[Any] = []

        while idx < len(text):
            while idx < len(text) and text[idx].isspace():
                idx += 1
            if idx >= len(text):
                break
            try:
                obj, idx = decoder.raw_decode(text, idx)
                parsed.append(obj)
            except json.JSONDecodeError:
                next_object = [pos for pos in (text.find("{", idx + 1), text.find("[", idx + 1)) if pos != -1]
                if not next_object:
                    break
                idx = min(next_object)

        if not parsed:
            for start in [pos for pos, ch in enumerate(text) if ch in "{["]:
                try:
                    obj, _ = decoder.raw_decode(text, start)
                except json.JSONDecodeError:
                    continue
                parsed.append(obj)

        def pick_dict(candidate: Any) -> dict[str, Any] | None:
            if isinstance(candidate, dict):
                return candidate
            if isinstance(candidate, list):
                for item in reversed(candidate):
                    if isinstance(item, dict):
                        return item
            return None

        for obj in reversed(parsed):
            picked = pick_dict(obj)
            if picked and any(key in picked for key in ("choices", "output", "content")):
                return picked
        for obj in reversed(parsed):
            picked = pick_dict(obj)
            if picked:
                return picked
        raise


def run_attempt(
    call: dict[str, Any],
    auth_secret: str,
    use_x_api_key: bool,
    timeout: int,
    retries: int,
    backoff: float,
) -> AttemptResult:
    headers = dict(call["headers"])
    headers["Authorization"] = f"Bearer {auth_secret}"
    if use_x_api_key:
        headers["x-api-key"] = auth_secret

    last_err = "unknown error"
    last_status: int | None = None

    for i in range(retries + 1):
        try:
            status, payload = post_json(call["url"], headers, call["body"], timeout)
            text = extract_text(call["name"], payload)
            if text:
                return AttemptResult(
                    ok=True,
                    text=text,
                    endpoint=call["url"],
                    api_kind=call["name"],
                    model=call["body"]["model"],
                    status=status,
                )
            last_status = status
            last_err = f"empty_text_response: {json.dumps(payload)[:500]}"
        except error.HTTPError as e:
            last_status = e.code
            body = safe_http_error_body(e)
            # Endpoint mismatch usually 404/405/415/422. Keep probing.
            if e.code in {404, 405, 415, 422}:
                return AttemptResult(
                    ok=False,
                    text="",
                    endpoint=call["url"],
                    api_kind=call["name"],
                    model=call["body"]["model"],
                    status=e.code,
                    error=f"endpoint_mismatch: {body[:300]}",
                )
            # retry transient
            if e.code in {408, 409, 425, 429, 500, 502, 503, 504} and i < retries:
                time.sleep(backoff * (2**i))
                continue
            last_err = f"http_{e.code}: {body[:400]}"
            break
        except Exception as e:  # noqa: BLE001
            if i < retries:
                time.sleep(backoff * (2**i))
                continue
            last_err = str(e)
            break

    return AttemptResult(
        ok=False,
        text="",
        endpoint=call["url"],
        api_kind=call["name"],
        model=call["body"]["model"],
        status=last_status,
        error=last_err,
    )


def _curl_chat_fallback(
    base_url: str,
    auth_secret: str,
    *,
    use_x_api_key: bool,
    model: str,
    messages: list[dict[str, Any]],
    temperature: float,
    timeout: int = 60,
) -> tuple[str, dict[str, Any]]:
    normalized_base = normalize_base_url(base_url)
    if is_gemini_openai_compat_base(normalized_base):
        url = normalized_base + "/chat/completions"
    else:
        url = normalized_base + "/v1/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        },
        ensure_ascii=False,
    )

    cmd = [
        "curl",
        "--http1.1",
        "-sS",
        url,
        "-H",
        f"Authorization: Bearer {auth_secret}",
        "-H",
        "Content-Type: application/json",
        "-H",
        "Connection: close",
        "-A",
        "curl/8.7.1",
        "--max-time",
        str(timeout),
        "--retry",
        "2",
        "--retry-delay",
        "1",
        "--retry-all-errors",
        "--data-binary",
        "@-",
    ]
    if use_x_api_key:
        cmd.extend(["-H", f"x-api-key: {auth_secret}"])

    proc = subprocess.run(cmd, input=body, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"curl_exit_{proc.returncode}: {proc.stderr.strip()[:400]}")

    try:
        payload = parse_json_loose(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        raw_path = DEBUG_DIR / f"curl_parse_failure_{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        raw_path.write_text(proc.stdout, encoding="utf-8", errors="ignore")
        raise RuntimeError(f"{exc} [raw_saved={raw_path}]") from exc
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError(f"curl_empty_choices: {json.dumps(payload)[:500]}")
    msg = (choices[0] or {}).get("message") or {}
    content = msg.get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(f"curl_empty_content: {json.dumps(payload)[:500]}")

    meta = {
        "api_kind": "curl-chat-fallback",
        "endpoint": url,
        "http_status": 200,
    }
    return content.strip(), meta


def run_mode(
    *,
    mode: str,
    payload_text: str,
    prompt_text: str,
    base_url: str,
    auth_secret: str,
    use_x_api_key: bool,
    models: list[str],
    max_tokens: int,
    temperature: float,
    timeout: int,
    retries: int,
    backoff: float,
    verbose: bool,
    automated_multi_volume: bool,
) -> tuple[str, dict[str, Any]]:
    user_payload = update_payload_mode(payload_text, mode)
    user_content = build_user_content(
        prompt_text,
        user_payload,
        mode,
        automated_multi_volume=automated_multi_volume,
    )
    gemini_user_content = build_gemini_user_message_content(user_content, user_payload)

    errors: list[dict[str, Any]] = []
    fallback_messages = [
        {"role": "system", "content": prompt_text},
        {"role": "user", "content": gemini_user_content},
    ]

    for model in models:
        if is_gemini_openai_compat_base(base_url):
            last_error: str | None = None
            attempts = max(1, retries + 1)
            for attempt in range(attempts):
                try:
                    text, fb_meta = _curl_chat_fallback(
                        base_url=base_url,
                        auth_secret=auth_secret,
                        use_x_api_key=use_x_api_key,
                        model=model,
                        messages=fallback_messages,
                        temperature=temperature,
                        timeout=timeout,
                    )
                    meta = {
                        "mode": mode,
                        "model": model,
                        "endpoint": fb_meta["endpoint"],
                        "api_kind": fb_meta["api_kind"],
                        "status": fb_meta["http_status"],
                        "generated_at": int(time.time()),
                    }
                    return text, meta
                except Exception as e:  # noqa: BLE001
                    last_error = str(e)
                    if attempt < attempts - 1:
                        time.sleep(backoff * (2**attempt))
            errors.append(
                {
                    "model": model,
                    "endpoint": normalize_base_url(base_url) + "/chat/completions",
                    "api_kind": "curl-chat-fallback",
                    "status": None,
                    "error": last_error or "unknown error",
                }
            )
            continue
        for call in candidate_calls(base_url, model, prompt_text, user_content, max_tokens, temperature):
            result = run_attempt(call, auth_secret, use_x_api_key, timeout, retries, backoff)
            if verbose:
                status_part = f" status={result.status}" if result.status is not None else ""
                print(f"[attempt] model={model} api={call['name']}{status_part} ok={result.ok}", file=sys.stderr)
            if result.ok:
                meta = {
                    "mode": mode,
                    "model": result.model,
                    "endpoint": result.endpoint,
                    "api_kind": result.api_kind,
                    "status": result.status,
                    "generated_at": int(time.time()),
                }
                return result.text, meta
            errors.append(
                {
                    "model": model,
                    "endpoint": call["url"],
                    "api_kind": call["name"],
                    "status": result.status,
                    "error": result.error,
                }
            )
        try:
            text, fb_meta = _curl_chat_fallback(
                base_url=base_url,
                auth_secret=auth_secret,
                use_x_api_key=use_x_api_key,
                model=model,
                messages=fallback_messages,
                temperature=temperature,
                timeout=timeout,
            )
            meta = {
                "mode": mode,
                "model": model,
                "endpoint": fb_meta["endpoint"],
                "api_kind": fb_meta["api_kind"],
                "status": fb_meta["http_status"],
                "generated_at": int(time.time()),
            }
            return text, meta
        except Exception as e:  # noqa: BLE001
            errors.append(
                {
                    "model": model,
                    "endpoint": normalize_base_url(base_url) + "/v1/chat/completions",
                    "api_kind": "curl-chat-fallback",
                    "status": None,
                    "error": str(e),
                }
            )

    raise RuntimeError(json.dumps({"message": "all attempts failed", "attempts": errors}, ensure_ascii=False))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Reader call-chain runner with endpoint autodetect + model fallback")
    p.add_argument("--payload", default="out/e2e-smoke/reader_payload.md", help="Path to reader_payload.md")
    p.add_argument("--prompt", default="prompts/reader_prompt.md", help="Path to reader_prompt.md")
    p.add_argument("--mode", default="summary", choices=DEFAULT_MODES + ["all"], help="Reading mode")
    p.add_argument("--out", default="out/e2e-smoke", help="Output directory")
    p.add_argument("--state", default="", help="Optional reading_state.json path to update while reader modes run")
    p.add_argument("--base-url", default=env_or(["READER_BASE_URL", "OPENAI_BASE_URL"]), help="LLM base URL")
    p.add_argument("--api-key", default=env_or(["READER_API_KEY", "OPENAI_API_KEY"]), help="LLM API key")
    p.add_argument("--bearer-token", default=env_or(["READER_BEARER_TOKEN", "OPENAI_BEARER_TOKEN"]), help="Explicit OAuth bearer token")
    p.add_argument("--token-file", default=env_or(["READER_TOKEN_FILE", "OPENAI_TOKEN_FILE"]), help="Path to file that contains a bearer token or token JSON")
    p.add_argument("--token-command", default=env_or(["READER_TOKEN_COMMAND", "OPENAI_TOKEN_COMMAND"]), help="Shell command that prints a bearer token or token JSON")
    p.add_argument("--token-json-path", action="append", default=[], help="JSON path to extract a token from token-file/token-command output (repeatable)")
    p.add_argument("--model", default=env_or(["READER_MODEL", "OPENAI_MODEL"]), help="Primary model")
    p.add_argument("--fallback-model", action="append", default=[], help="Fallback model (repeatable)")
    p.add_argument("--max-tokens", type=int, default=int(os.getenv("READER_MAX_TOKENS", "12000")))
    p.add_argument("--temperature", type=float, default=float(os.getenv("READER_TEMPERATURE", "0.6")))
    p.add_argument("--timeout", type=int, default=int(os.getenv("READER_TIMEOUT", "90")))
    p.add_argument("--retries", type=int, default=int(os.getenv("READER_RETRIES", "1")))
    p.add_argument("--backoff", type=float, default=float(os.getenv("READER_BACKOFF", "1.3")))
    p.add_argument("--strict-model", action="store_true", help="Disable default model fallback and use only the explicitly requested model")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs and print plan without API call")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if not args.base_url:
        print("ERROR: missing --base-url or READER_BASE_URL", file=sys.stderr)
        sys.exit(2)
    if not args.model:
        print("ERROR: missing --model or READER_MODEL", file=sys.stderr)
        sys.exit(2)

    token_json_paths = args.token_json_path or env_list(["READER_TOKEN_JSON_PATH", "OPENAI_TOKEN_JSON_PATH"])
    merged_json_paths = token_json_paths + [p for p in DEFAULT_TOKEN_JSON_PATHS if p not in token_json_paths]
    bearer_token = resolve_bearer_token(
        inline_token=args.bearer_token,
        token_file=args.token_file,
        token_command=args.token_command,
        token_json_paths=merged_json_paths,
    )
    auth_secret = bearer_token or args.api_key
    use_x_api_key = not bool(bearer_token)

    if not auth_secret and not args.dry_run:
        print("ERROR: missing API auth. Provide --api-key, --bearer-token, --token-file, or --token-command.", file=sys.stderr)
        sys.exit(2)

    payload_text = read_text(args.payload)
    prompt_text = read_text(args.prompt)
    _, expected_report_language = extract_language_targets(payload_text)
    strict_model = args.strict_model or parse_bool_env("READER_STRICT_MODEL")
    models = parse_fallback_models(
        [args.model] + (args.fallback_model or []),
        os.getenv("READER_FALLBACK_MODELS"),
        strict_model=strict_model,
    )

    modes = modes_for_requested_run(requested_mode=args.mode, payload_text=payload_text)

    plan = {
        "payload": str(Path(args.payload)),
        "prompt": str(Path(args.prompt)),
        "out": str(Path(args.out)),
        "state": str(Path(args.state)) if args.state else "",
        "modes": modes,
        "models": models,
        "base_url": normalize_base_url(args.base_url),
        "base_url_policy": BASE_URL_POLICY,
        "auth_mode": "bearer_token" if bearer_token else "api_key",
        "strict_model": strict_model,
    }

    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "plan": plan}, ensure_ascii=False, indent=2))
        return

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {
        "ok": True,
        "plan": plan,
        "outputs": {},
    }

    completed_modes: list[str] = []

    try:
        for mode in modes:
            update_state_file(
                args.state,
                status="reading",
                current_mode=mode,
                completed_modes=completed_modes,
            )

            text, meta = run_mode(
                mode=mode,
                payload_text=payload_text,
                prompt_text=prompt_text,
                base_url=args.base_url,
                auth_secret=auth_secret,
                use_x_api_key=use_x_api_key,
                models=models,
                max_tokens=args.max_tokens,
                temperature=args.temperature,
                timeout=args.timeout,
                retries=args.retries,
                backoff=args.backoff,
                verbose=args.verbose,
                automated_multi_volume=args.mode == "all",
            )
            text = normalize_report_language_text(text, expected_report_language)
            language_check = analyze_language_consistency(text, expected_report_language)
            if not language_check["ok"]:
                raise RuntimeError(
                    json.dumps(
                        {
                            "message": "reader_output_language_mismatch",
                            "expected_language": expected_report_language,
                            "language_check": language_check,
                        },
                        ensure_ascii=False,
                    )
                )
            output_file = outdir / f"reading_{mode}.md"
            meta_file = outdir / f"reading_{mode}.meta.json"
            meta["expected_report_language"] = expected_report_language
            meta["language_check"] = language_check

            write_text(str(output_file), text.strip() + "\n")
            write_text(str(meta_file), json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

            summary["outputs"][mode] = {
                "text": str(output_file),
                "meta": str(meta_file),
                "model": meta["model"],
                "endpoint": meta["endpoint"],
                "api_kind": meta["api_kind"],
            }
            completed_modes.append(mode)
            update_state_file(
                args.state,
                status="completed" if len(completed_modes) == len(modes) else "reading",
                current_mode=mode,
                completed_modes=completed_modes,
                output_file=output_file,
                meta_file=meta_file,
            )
    except Exception as exc:  # noqa: BLE001
        update_state_file(
            args.state,
            status="error",
            current_mode=mode if "mode" in locals() else "summary",
            completed_modes=completed_modes,
            warning=str(exc),
        )
        raise

    summary["base_url_policy"] = BASE_URL_POLICY
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
