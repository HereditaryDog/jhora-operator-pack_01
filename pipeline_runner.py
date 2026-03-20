from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from reader_runner import BASE_URL_POLICY, DEFAULT_MODES


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env.local"
ROOT_READER_OUTPUT_FILES = ("reader_output.md", "report_user_visible.md", "final_report.md")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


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
        value = raw_value.strip().strip("'").strip('"')
        values[key.strip()] = value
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


def first_list(env: dict[str, str], env_file: dict[str, str], *names: str) -> list[str]:
    raw = first_value(env, env_file, *names)
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_command(cmd: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def summarize_process(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    return {
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-2000:],
        "stderr_tail": proc.stderr[-2000:],
    }


def maybe_extract_reader_summary(stdout: str) -> dict[str, Any]:
    text = stdout.strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def has_nonempty_reader_output(output_dir: Path) -> bool:
    candidates = [output_dir / name for name in ROOT_READER_OUTPUT_FILES]
    reading_dir = output_dir / "reading"
    if reading_dir.exists():
        candidates.extend(sorted(reading_dir.glob("reading_*.md")))
    return any(path.is_file() and path.stat().st_size > 0 for path in candidates)


def build_machine_facts(output_dir: Path) -> dict[str, bool]:
    return {
        "READER_OUTPUT_NONEMPTY": has_nonempty_reader_output(output_dir),
    }


def build_receipt(input_path: Path, output_dir: Path) -> dict[str, Any]:
    return {
        "started_at": now_iso(),
        "finished_at": "",
        "active_workdir": os.getcwd(),
        "input_path": str(input_path.resolve()),
        "output_dir": str(output_dir.resolve()),
        "compute_ok": False,
        "reader_ok": False,
        "quality_gate_ok": False,
        "quality_gate_score": 0,
        "quality_gate_passed": 0,
        "quality_gate_total": 0,
        "quality_gate_report": "",
        "model": "",
        "base_url_policy": BASE_URL_POLICY,
        "errors": [],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="One-command compute + reader pipeline runner")
    parser.add_argument("--input", required=True, help="Path to structured input JSON")
    parser.add_argument("--out", required=True, help="Output directory for artifacts")
    parser.add_argument(
        "--compute-mode",
        default="summary",
        choices=DEFAULT_MODES,
        help="Mode used when generating the initial reader payload",
    )
    parser.add_argument(
        "--reader-mode",
        default="all",
        choices=DEFAULT_MODES + ["all"],
        help="Reader mode to generate",
    )
    parser.add_argument("--prompt", default="prompts/reader_prompt.md", help="Reader prompt path")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE), help="Optional dotenv file")
    parser.add_argument("--base-url", default="", help="Reader base URL override")
    parser.add_argument("--api-key", default="", help="Reader API key override")
    parser.add_argument("--bearer-token", default="", help="Explicit bearer token override")
    parser.add_argument("--token-file", default="", help="Path to bearer token file override")
    parser.add_argument("--token-command", default="", help="Shell command that prints a bearer token")
    parser.add_argument("--token-json-path", action="append", default=[], help="JSON path for token-file/token-command output")
    parser.add_argument("--model", default="", help="Reader model override")
    parser.add_argument("--max-tokens", type=int, default=int(os.getenv("READER_MAX_TOKENS", "12000")))
    parser.add_argument("--temperature", type=float, default=float(os.getenv("READER_TEMPERATURE", "0.6")))
    parser.add_argument("--timeout", type=int, default=int(os.getenv("READER_TIMEOUT", "90")))
    parser.add_argument("--retries", type=int, default=int(os.getenv("READER_RETRIES", "1")))
    parser.add_argument("--backoff", type=float, default=float(os.getenv("READER_BACKOFF", "1.3")))
    parser.add_argument("--skip-reader", action="store_true", help="Only run compute stage")
    parser.add_argument("--skip-quality-gate", action="store_true", help="Skip acceptance report generation")
    parser.add_argument("--verbose", action="store_true", help="Pass verbose mode to reader runner")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_dir = Path(args.out).expanduser().resolve()
    reading_dir = output_dir / "reading"
    receipt_path = output_dir / "pipeline_receipt.json"

    env_file_values = parse_env_file(Path(args.env_file).expanduser())
    child_env = os.environ.copy()
    child_env.setdefault("PROJECT_ROOT", str(PROJECT_ROOT))
    child_env.setdefault("OPENCLAW_WORKSPACE", str(PROJECT_ROOT))

    receipt = build_receipt(input_path=input_path, output_dir=output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(receipt_path, receipt)

    compute_cmd = [
        sys.executable,
        str(PROJECT_ROOT / "run_operator.py"),
        "--input",
        str(input_path),
        "--out",
        str(output_dir),
        "--mode",
        args.compute_mode,
    ]
    compute_proc = run_command(compute_cmd, child_env)
    if compute_proc.returncode != 0:
        receipt["errors"].append({"stage": "compute", **summarize_process(compute_proc)})
        receipt["finished_at"] = now_iso()
        write_json(receipt_path, receipt)
        print("PIPELINE_FAILED")
        print(f"OUT_DIR={output_dir}")
        print(f"RECEIPT={receipt_path}")
        sys.exit(1)

    receipt["compute_ok"] = True

    if not args.skip_reader:
        base_url = args.base_url or first_value(child_env, env_file_values, "READER_BASE_URL", "OPENAI_BASE_URL")
        api_key = args.api_key or first_value(child_env, env_file_values, "READER_API_KEY", "OPENAI_API_KEY")
        bearer_token = args.bearer_token or first_value(child_env, env_file_values, "READER_BEARER_TOKEN", "OPENAI_BEARER_TOKEN")
        token_file = args.token_file or first_value(child_env, env_file_values, "READER_TOKEN_FILE", "OPENAI_TOKEN_FILE")
        token_command = args.token_command or first_value(child_env, env_file_values, "READER_TOKEN_COMMAND", "OPENAI_TOKEN_COMMAND")
        model = args.model or first_value(child_env, env_file_values, "READER_MODEL", "OPENAI_MODEL")
        receipt["model"] = model

        if not base_url or not model or not any([api_key, bearer_token, token_file, token_command]):
            receipt["errors"].append(
                {
                    "stage": "reader_config",
                    "message": "Missing reader configuration. Set base URL, model, and one auth source: api-key, bearer-token, token-file, or token-command.",
                }
            )
        else:
            reader_cmd = [
                sys.executable,
                str(PROJECT_ROOT / "reader_runner.py"),
                "--payload",
                str(output_dir / "reader_payload.md"),
                "--prompt",
                args.prompt,
                "--mode",
                args.reader_mode,
                "--out",
                str(reading_dir),
                "--state",
                str(output_dir / "reading_state.json"),
                "--base-url",
                base_url,
                "--model",
                model,
                "--max-tokens",
                str(args.max_tokens),
                "--temperature",
                str(args.temperature),
                "--timeout",
                str(args.timeout),
                "--retries",
                str(args.retries),
                "--backoff",
                str(args.backoff),
            ]
            if api_key:
                reader_cmd.extend(["--api-key", api_key])
            if bearer_token:
                reader_cmd.extend(["--bearer-token", bearer_token])
            if token_file:
                reader_cmd.extend(["--token-file", token_file])
            if token_command:
                reader_cmd.extend(["--token-command", token_command])
            token_json_paths = args.token_json_path or first_list(child_env, env_file_values, "READER_TOKEN_JSON_PATH", "OPENAI_TOKEN_JSON_PATH")
            for json_path in token_json_paths:
                reader_cmd.extend(["--token-json-path", json_path])
            if args.verbose:
                reader_cmd.append("--verbose")

            reader_proc = run_command(reader_cmd, child_env)
            if reader_proc.returncode != 0:
                receipt["errors"].append({"stage": "reader", **summarize_process(reader_proc)})
            else:
                reader_summary = maybe_extract_reader_summary(reader_proc.stdout)
                outputs = reader_summary.get("outputs") or {}
                if outputs:
                    first_output = next(iter(outputs.values()))
                    receipt["model"] = first_output.get("model") or receipt["model"]
                receipt["reader_ok"] = True

    if receipt["reader_ok"] and not args.skip_quality_gate and args.reader_mode == "all":
        quality_cmd = [
            sys.executable,
            str(PROJECT_ROOT / "quality_gate.py"),
            "--out",
            str(output_dir),
            "--readings",
            str(reading_dir),
            "--write-report",
            str(output_dir / "e2e_acceptance_report.md"),
        ]
        quality_proc = run_command(quality_cmd, child_env)
        quality_summary = maybe_extract_reader_summary(quality_proc.stdout)
        receipt["quality_gate_ok"] = bool(quality_summary.get("ok"))
        receipt["quality_gate_score"] = int(quality_summary.get("score") or 0)
        receipt["quality_gate_passed"] = int(quality_summary.get("passed") or 0)
        receipt["quality_gate_total"] = int(quality_summary.get("total") or 0)
        receipt["quality_gate_report"] = str(quality_summary.get("report") or (output_dir / "e2e_acceptance_report.md"))
        if quality_proc.returncode != 0:
            receipt["errors"].append({"stage": "quality_gate", **summarize_process(quality_proc)})

    receipt["finished_at"] = now_iso()
    write_json(receipt_path, receipt)

    pipeline_ok = receipt["compute_ok"] and (receipt["reader_ok"] or args.skip_reader) and not receipt["errors"]

    if pipeline_ok:
        print("PIPELINE_OK")
    else:
        print("PIPELINE_PARTIAL")
    print(f"OUT_DIR={output_dir}")
    print(f"RECEIPT={receipt_path}")
    if receipt["reader_ok"]:
        print(f"READING_DIR={reading_dir}")
        if args.reader_mode == "all":
            print(f"REPORT={output_dir / 'e2e_acceptance_report.md'}")
    for key, value in build_machine_facts(output_dir).items():
        print(f"{key}={str(value).lower()}")

    if not pipeline_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
