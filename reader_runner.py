from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request


DEFAULT_MODES = ["summary", "volume_1", "volume_2", "volume_3", "follow_up"]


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


def normalize_base_url(base_url: str) -> str:
    return base_url.rstrip("/")


def update_payload_mode(payload: str, mode: str) -> str:
    if re.search(r"^MODE:\s*.+$", payload, flags=re.MULTILINE):
        return re.sub(r"^MODE:\s*.+$", f"MODE: {mode}", payload, flags=re.MULTILINE)
    return f"MODE: {mode}\n\n{payload}"


def build_user_content(prompt_text: str, payload_text: str, mode: str) -> str:
    return (
        "You must follow the system prompt and requested mode exactly.\n"
        f"Requested mode: {mode}\n\n"
        "--- BEGIN PAYLOAD ---\n"
        f"{payload_text.strip()}\n"
        "--- END PAYLOAD ---\n"
        "If payload MODE conflicts with requested mode, requested mode wins."
    )


def parse_fallback_models(args_models: list[str], env_value: str | None) -> list[str]:
    out: list[str] = []
    for m in args_models:
        if m and m not in out:
            out.append(m)
    if env_value:
        for m in [x.strip() for x in env_value.split(",") if x.strip()]:
            if m not in out:
                out.append(m)
    return out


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
                    {"role": "system", "content": [{"type": "text", "text": system_prompt}]},
                    {"role": "user", "content": [{"type": "text", "text": user_content}]},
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
        return resp.status, json.loads(raw)


def run_attempt(
    call: dict[str, Any],
    api_key: str,
    timeout: int,
    retries: int,
    backoff: float,
) -> AttemptResult:
    headers = dict(call["headers"])
    # Set both auth styles for compatibility across proxy gateways.
    headers["Authorization"] = f"Bearer {api_key}"
    headers["x-api-key"] = api_key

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
            body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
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


def run_mode(
    *,
    mode: str,
    payload_text: str,
    prompt_text: str,
    base_url: str,
    api_key: str,
    models: list[str],
    max_tokens: int,
    temperature: float,
    timeout: int,
    retries: int,
    backoff: float,
    verbose: bool,
) -> tuple[str, dict[str, Any]]:
    user_payload = update_payload_mode(payload_text, mode)
    user_content = build_user_content(prompt_text, user_payload, mode)

    errors: list[dict[str, Any]] = []

    for model in models:
        for call in candidate_calls(base_url, model, prompt_text, user_content, max_tokens, temperature):
            result = run_attempt(call, api_key, timeout, retries, backoff)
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

    raise RuntimeError(json.dumps({"message": "all attempts failed", "attempts": errors}, ensure_ascii=False))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Reader call-chain runner with endpoint autodetect + model fallback")
    p.add_argument("--payload", default="out/e2e-smoke/reader_payload.md", help="Path to reader_payload.md")
    p.add_argument("--prompt", default="prompts/reader_prompt.md", help="Path to reader_prompt.md")
    p.add_argument("--mode", default="summary", choices=DEFAULT_MODES + ["all"], help="Reading mode")
    p.add_argument("--out", default="out/e2e-smoke", help="Output directory")
    p.add_argument("--base-url", default=os.getenv("READER_BASE_URL", ""), help="LLM base URL")
    p.add_argument("--api-key", default=os.getenv("READER_API_KEY", ""), help="LLM API key")
    p.add_argument("--model", default=os.getenv("READER_MODEL", ""), help="Primary model")
    p.add_argument("--fallback-model", action="append", default=[], help="Fallback model (repeatable)")
    p.add_argument("--max-tokens", type=int, default=int(os.getenv("READER_MAX_TOKENS", "2800")))
    p.add_argument("--temperature", type=float, default=float(os.getenv("READER_TEMPERATURE", "0.6")))
    p.add_argument("--timeout", type=int, default=int(os.getenv("READER_TIMEOUT", "90")))
    p.add_argument("--retries", type=int, default=int(os.getenv("READER_RETRIES", "1")))
    p.add_argument("--backoff", type=float, default=float(os.getenv("READER_BACKOFF", "1.3")))
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs and print plan without API call")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if not args.base_url:
        print("ERROR: missing --base-url or READER_BASE_URL", file=sys.stderr)
        sys.exit(2)
    if not args.api_key and not args.dry_run:
        print("ERROR: missing --api-key or READER_API_KEY", file=sys.stderr)
        sys.exit(2)
    if not args.model:
        print("ERROR: missing --model or READER_MODEL", file=sys.stderr)
        sys.exit(2)

    payload_text = read_text(args.payload)
    prompt_text = read_text(args.prompt)
    models = parse_fallback_models([args.model] + (args.fallback_model or []), os.getenv("READER_FALLBACK_MODELS"))

    modes = DEFAULT_MODES if args.mode == "all" else [args.mode]

    plan = {
        "payload": str(Path(args.payload)),
        "prompt": str(Path(args.prompt)),
        "out": str(Path(args.out)),
        "modes": modes,
        "models": models,
        "base_url": normalize_base_url(args.base_url),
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

    for mode in modes:
        text, meta = run_mode(
            mode=mode,
            payload_text=payload_text,
            prompt_text=prompt_text,
            base_url=args.base_url,
            api_key=args.api_key,
            models=models,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
            timeout=args.timeout,
            retries=args.retries,
            backoff=args.backoff,
            verbose=args.verbose,
        )
        output_file = outdir / f"reading_{mode}.md"
        meta_file = outdir / f"reading_{mode}.meta.json"

        write_text(str(output_file), text.strip() + "\n")
        write_text(str(meta_file), json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

        summary["outputs"][mode] = {
            "text": str(output_file),
            "meta": str(meta_file),
            "model": meta["model"],
            "endpoint": meta["endpoint"],
            "api_kind": meta["api_kind"],
        }

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
