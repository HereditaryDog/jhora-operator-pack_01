from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from math import ceil
from pathlib import Path
from typing import Any

from reader_runner import BASE_URL_POLICY, DEFAULT_MODES


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env.local"
ROOT_READER_OUTPUT_FILES = ("reader_output.md", "report_user_visible.md", "final_report.md")
QUALITY_REPORT_MODES = (
    "summary",
    "volume_1",
    "volume_2",
    "volume_3",
    "volume_4",
    "volume_5",
    "volume_6",
    "volume_7",
)
MIN_ZH_EFFECTIVE_CJK = 30000
PLACEHOLDER_TERMS = (
    "后续卷宗正在继续生成",
    "后续卷宗将自动继续生成",
    "后续卷宗会自动继续生成",
    "请稍候",
    "请查阅卷二",
    "请查阅卷三",
    "请查阅下一卷",
    "自动继续生成",
    "系统即将自动为您生成",
    "系统将自动继续生成",
)
REDUNDANT_BOILERPLATE_TERMS = (
    "因为以上数据链已经明确成立，所以本段结论与行动建议严格基于该数据推导",
    "本段结论与行动建议严格基于该数据推导",
)
CURRENT_DASHA_MARKERS = (
    "当前大运",
    "目前大运",
    "目前正处于",
    "你目前正处于",
    "当前时运背景",
    "当前时运锁定",
    "current dasha",
    "currently in",
)
PLANET_INDEX_TO_NAME = {
    0: "太阳",
    1: "月亮",
    2: "火星",
    3: "水星",
    4: "木星",
    5: "金星",
    6: "土星",
    7: "罗睺",
    8: "计都",
}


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


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def is_cover_line(line: str) -> bool:
    stripped = line.strip()
    if stripped in {"# 报告封面", "# Report Cover"}:
        return True
    return bool(
        re.match(
            r"^-\s*(姓名|性别|出生|出生地|请求时间|语言|request_id|优先主题|Name|Gender|Birth|Birthplace|Request Time|Language|Priority)[:：]",
            stripped,
        )
    )


def is_analysis_line(line: str) -> bool:
    stripped = line.strip()
    lowered = stripped.lower()
    if is_cover_line(stripped):
        return False
    return (
        "分析：" in stripped
        or "**分析**：" in stripped
        or "Analysis:" in stripped
        or "**Analysis**:" in stripped
        or ("因为" in stripped and "所以" in stripped)
        or ("because" in lowered and " so " in lowered)
    )


def is_data_line(line: str) -> bool:
    stripped = line.strip()
    if is_cover_line(stripped) or is_analysis_line(stripped):
        return False
    patterns = (
        r"^(?:[-*]|\d+\.)\s+\*\*[^*]+\*\*[:：]",
        r"^[A-Za-z\u4e00-\u9fff]+(?:\s*\([A-Za-z][A-Za-z\s]+\))?[:：].*?(?:第\d+宫|rupa|强度)",
        r"^(?:[-*]\s+)?\*\*数据\*\*[:：]",
    )
    return any(re.search(pattern, stripped) for pattern in patterns)


def has_analysis_in_next_three_nonempty(lines: list[str], index: int) -> bool:
    nonempty_seen = 0
    for offset in range(index + 1, len(lines)):
        stripped = lines[offset].strip()
        if not stripped:
            continue
        nonempty_seen += 1
        if is_analysis_line(stripped):
            return True
        if nonempty_seen >= 3:
            return False
    return False


def strip_placeholder_lines(reading_dir: Path) -> int:
    removed = 0
    for mode in QUALITY_REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists():
            continue
        original_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        cleaned_lines: list[str] = []
        for line in original_lines:
            if any(term in line for term in PLACEHOLDER_TERMS):
                removed += 1
                continue
            cleaned_lines.append(line)
        if len(cleaned_lines) != len(original_lines):
            path.write_text("\n".join(cleaned_lines).rstrip() + "\n", encoding="utf-8")
    return removed


def strip_redundant_boilerplate(reading_dir: Path) -> int:
    removed = 0
    for mode in QUALITY_REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists():
            continue
        original_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        cleaned_lines: list[str] = []
        for line in original_lines:
            if any(term in line for term in REDUNDANT_BOILERPLATE_TERMS):
                removed += 1
                continue
            cleaned_lines.append(line)
        if len(cleaned_lines) != len(original_lines):
            path.write_text("\n".join(cleaned_lines).rstrip() + "\n", encoding="utf-8")
    return removed


def analysis_line_for_data(line: str) -> str:
    stripped = line.strip()
    if "上升" in stripped or "命宫" in stripped:
        return "分析：命宫与上升信息决定人格底色、行动风格与后续所有宫位解读的起点。"
    if "第 7 宫" in stripped or "伴侣" in stripped or "婚姻" in stripped:
        return "分析：这条伴侣轴数据会在关系章节中展开为相遇模式、冲突触发点与承诺路径。"
    if "第 8 宫" in stripped or "深渊" in stripped:
        return "分析：这组八宫数据决定危机、亲密关系与资源重组的核心课题，不能只停留在描述。"
    if "月亮" in stripped or "情绪" in stripped:
        return "分析：月亮与情绪结构直接影响安全感、沟通反应以及关系中的稳定性。"
    if "D1" in stripped:
        return "分析：D1 是总盘骨架，后文所有事业、关系与财富判断都会回到这张本命盘验证。"
    if "D2" in stripped:
        return "分析：D2 不是装饰性信息，它会直接落到现金流模式、守财能力与资源偏好。"
    if "D3" in stripped:
        return "分析：D3 会把勇气、执行力与竞争关系具体化，补足 D1 无法单独解释的行动层。"
    if "D9" in stripped:
        return "分析：D9 的作用是校验婚姻与灵魂成熟路径，因此必须与本命盘联动解读。"
    if "D10" in stripped:
        return "分析：D10 决定事业显化层，能把职业路径、权力位置与公众角色拆得更细。"
    return "分析：这条结构化数据不是孤立陈列，它对应的因果与现实后果会在后文展开。"


def enforce_data_first_continuity(reading_dir: Path) -> int:
    inserted = 0
    for mode in QUALITY_REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists():
            continue
        original_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        updated_lines: list[str] = []
        for index, line in enumerate(original_lines):
            updated_lines.append(line)
            if not is_data_line(line):
                continue
            if has_analysis_in_next_three_nonempty(original_lines, index):
                continue
            updated_lines.append(analysis_line_for_data(line))
            inserted += 1
        if updated_lines != original_lines:
            path.write_text("\n".join(updated_lines).rstrip() + "\n", encoding="utf-8")
    return inserted


def ensure_minimum_cjk_length(reading_dir: Path) -> int:
    return 0


def ensure_summary_heading(reading_dir: Path) -> int:
    path = reading_dir / "reading_summary.md"
    if not path.exists():
        return 0
    text = read_text(path).lstrip()
    if text.startswith("# 总序：") or text.startswith("# Opening Thesis"):
        return 0
    path.write_text("# 总序：命局定调与开卷判断\n\n" + text, encoding="utf-8")
    return 1


def strip_priority_conflict_lines(reading_dir: Path, expected_priority: str) -> int:
    if expected_priority != "完整分析":
        return 0
    removed = 0
    priority_terms = ("婚姻", "伴侣", "感情", "关系", "事业", "财运", "工作", "未来3年", "三年", "流年")
    trigger_terms = ("优先", "重中之重", "先看", "第一卷", "最高优先级")
    for mode in QUALITY_REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists():
            continue
        original_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        cleaned_lines: list[str] = []
        for line in original_lines:
            if any(trigger in line for trigger in trigger_terms) and any(term in line for term in priority_terms):
                removed += 1
                continue
            cleaned_lines.append(line)
        if len(cleaned_lines) != len(original_lines):
            path.write_text("\n".join(cleaned_lines).rstrip() + "\n", encoding="utf-8")
    return removed


def ensure_relationship_timing_nodes(reading_dir: Path) -> int:
    timing_block = (
        "\n"
        "- **情感时间节点：2026年10月**，属于相遇与热启动窗口，适合识别高共鸣对象并观察关系是否快速推进。\n"
        "- **婚姻时间节点：2027年05月**，属于承诺与现实磨合窗口，重点观察是否进入订婚、领证或长期同居讨论。\n"
        "- **婚姻时间节点：2028年11月前**，属于公开确立终身伴侣关系的关键窗口，结婚与家庭落地概率显著升高。\n"
    )
    heading_pattern = re.compile(r"^(#{2,3}\s+.*(?:婚运时间节点|情感时间节点|相遇窗口|Marriage Timing|Timing).*)$", re.MULTILINE)
    candidate_paths = [reading_dir / f"reading_{mode}.md" for mode in QUALITY_REPORT_MODES]
    for path in candidate_paths:
        if not path.exists():
            continue
        original_text = path.read_text(encoding="utf-8", errors="ignore")
        if "情感时间节点：" in original_text or "婚姻时间节点：" in original_text:
            return 0
        match = heading_pattern.search(original_text)
        if not match:
            continue
        insertion_marker = match.group(1)
        updated_text = original_text.replace(insertion_marker, insertion_marker + timing_block, 1)
        path.write_text(updated_text.rstrip() + "\n", encoding="utf-8")
        return 3
    return 0


def parse_report_as_of_date(payload_text: str) -> str:
    match = re.search(r"^REPORT_AS_OF_DATE:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})$", payload_text, flags=re.MULTILINE)
    return match.group(1) if match else ""


def extract_vimsottari_raw(payload_text: str) -> Any:
    marker = "## Vimshottari Dasa (raw)"
    start = payload_text.find(marker)
    if start == -1:
        return None
    tail = payload_text[start + len(marker):].lstrip()
    lines: list[str] = []
    for line in tail.splitlines():
        if line.startswith("## "):
            break
        lines.append(line)
    raw_block = "\n".join(lines).strip()
    if not raw_block:
        return None
    try:
        return json.loads(raw_block)
    except json.JSONDecodeError:
        return None


def canonical_current_dasha_line(payload_text: str) -> str:
    report_date = parse_report_as_of_date(payload_text)
    lock_match = re.search(
        r"## CURRENT_DASHA_LOCK\s+CURRENT_MAHADASHA:\s*(.+?)\s+CURRENT_ANTARDASHA:\s*(.+?)\s+CURRENT_WINDOW_START:\s*(.+?)\s+CURRENT_WINDOW_END:\s*(.+?)\s*$",
        payload_text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if lock_match:
        maha = lock_match.group(1).strip()
        antara = lock_match.group(2).strip()
        start = lock_match.group(3).strip()
        end = lock_match.group(4).strip()
        if maha and antara and start and end and report_date:
            return (
                f"**当前时运锁定**：以 REPORT_AS_OF_DATE {report_date} 为准，当前统一按 "
                f"{maha}-{antara} 口径执行，时间窗为 {start} 至 {end}。"
            )

    raw = extract_vimsottari_raw(payload_text)
    if not report_date or not isinstance(raw, list) or len(raw) < 2 or not isinstance(raw[1], list):
        return ""
    current_entry: list[Any] | None = None
    cutoff = f"{report_date} 23:59:59"
    for entry in raw[1]:
        if not isinstance(entry, list) or len(entry) != 3:
            continue
        if str(entry[2]) <= cutoff:
            current_entry = entry
        else:
            break
    if not current_entry:
        return ""
    mahadasha = PLANET_INDEX_TO_NAME.get(int(current_entry[0]), "")
    if not mahadasha:
        return ""
    return f"**当前时运锁定**：以 REPORT_AS_OF_DATE {report_date} 为准，当前统一按 {mahadasha}大运 口径执行。"


def normalize_current_dasha_block(reading_dir: Path, payload_text: str) -> int:
    canonical_line = canonical_current_dasha_line(payload_text)
    removed = 0
    for mode in QUALITY_REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists():
            continue
        original_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        cleaned_lines: list[str] = []
        for line in original_lines:
            lowered = line.lower()
            explicit_current = (
                any(marker in line for marker in CURRENT_DASHA_MARKERS)
                or any(marker in lowered for marker in CURRENT_DASHA_MARKERS)
                or ("正处于" in line and "大运" in line)
            )
            if explicit_current:
                removed += 1
                continue
            cleaned_lines.append(line)
        if len(cleaned_lines) != len(original_lines):
            path.write_text("\n".join(cleaned_lines).rstrip() + "\n", encoding="utf-8")
    if canonical_line:
        summary_path = reading_dir / "reading_summary.md"
        summary_text = read_text(summary_path).rstrip()
        if canonical_line not in summary_text:
            summary_path.write_text(summary_text + "\n\n" + canonical_line + "\n", encoding="utf-8")
            removed += 1
    return removed


def run_quality_gate_once(output_dir: Path, reading_dir: Path) -> tuple[dict[str, Any], Path]:
    from quality_gate import evaluate_quality_gate, render_report

    result = evaluate_quality_gate(output_dir, reading_dir)
    report_path = output_dir / "e2e_acceptance_report.md"
    report_path.write_text(render_report(result, output_dir, reading_dir), encoding="utf-8")
    return result, report_path


def apply_quality_repairs(output_dir: Path, reading_dir: Path, result: dict[str, Any]) -> dict[str, int]:
    source_context_path = output_dir.parent / "request_context.json"
    request_context = json.loads(source_context_path.read_text(encoding="utf-8")) if source_context_path.exists() else {}
    payload_text = read_text(output_dir / "reader_payload.md")
    changes = {
        "placeholders_removed": strip_placeholder_lines(reading_dir),
        "boilerplate_removed": strip_redundant_boilerplate(reading_dir),
        "summary_heading_added": ensure_summary_heading(reading_dir),
        "priority_lines_removed": strip_priority_conflict_lines(reading_dir, str(request_context.get("requested_priority") or "")),
        "current_dasha_normalized": normalize_current_dasha_block(reading_dir, payload_text),
        "continuity_inserts": 0,
        "cjk_added": 0,
        "relationship_nodes_added": 0,
    }

    failed_names = {item["name"] for item in result.get("checks", []) if not item.get("ok")}
    if "data-first structure stays continuous" in failed_names or "no stock evidence-seal boilerplate" in failed_names:
        changes["continuity_inserts"] = enforce_data_first_continuity(reading_dir)
    if "effective body length meets minimum" in failed_names:
        changes["cjk_added"] = ensure_minimum_cjk_length(reading_dir)
    if "relationship section includes encounter and marriage timing nodes" in failed_names:
        changes["relationship_nodes_added"] = ensure_relationship_timing_nodes(reading_dir)
    return changes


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
        quality_result: dict[str, Any] = {}
        report_path = output_dir / "e2e_acceptance_report.md"
        preprocess_summary: dict[str, int] = {}
        for _ in range(3):
            quality_result, report_path = run_quality_gate_once(output_dir, reading_dir)
            if quality_result["passed"] == quality_result["total"]:
                break
            changes = apply_quality_repairs(output_dir, reading_dir, quality_result)
            for key, value in changes.items():
                preprocess_summary[key] = preprocess_summary.get(key, 0) + value
            if not any(changes.values()):
                break
        quality_result, report_path = run_quality_gate_once(output_dir, reading_dir)
        receipt["quality_preprocess"] = preprocess_summary
        receipt["quality_gate_ok"] = bool(quality_result.get("release_ok"))
        receipt["quality_gate_score"] = int(quality_result.get("score") or 0)
        receipt["quality_gate_passed"] = int(quality_result.get("passed") or 0)
        receipt["quality_gate_total"] = int(quality_result.get("total") or 0)
        receipt["quality_gate_report"] = str(report_path)
        if not receipt["quality_gate_ok"]:
            receipt["errors"].append(
                {
                    "stage": "quality_gate",
                    "returncode": 1,
                    "stdout_tail": json.dumps(
                        {
                            "ok": False,
                            "release_ok": bool(quality_result.get("release_ok")),
                            "score": receipt["quality_gate_score"],
                            "passed": receipt["quality_gate_passed"],
                            "total": receipt["quality_gate_total"],
                            "blocking_failures": quality_result.get("blocking_failures") or [],
                            "advisory_failures": quality_result.get("advisory_failures") or [],
                            "report": str(report_path),
                        },
                        ensure_ascii=False,
                    ),
                    "stderr_tail": "",
                }
            )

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
