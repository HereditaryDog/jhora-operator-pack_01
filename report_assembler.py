from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


REPORT_SEQUENCE = ["summary", "volume_1", "volume_2", "volume_3", "volume_4", "volume_5", "volume_6", "volume_7"]
FOLLOW_UP_MODE = "follow_up"
APPENDIX_MODE = "appendix"

HEADING_PATTERNS = {
    "summary": re.compile(r"^#\s+(总序：|Opening Thesis|Opening)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_1": re.compile(r"^#{1,2}\s+(卷一：|Volume One|Volume 1)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_2": re.compile(r"^#{1,2}\s+(卷二：|Volume Two|Volume 2)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_3": re.compile(r"^#{1,2}\s+(卷三：|Volume Three|Volume 3)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_4": re.compile(r"^#{1,2}\s+(卷四：|Volume Four|Volume 4)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_5": re.compile(r"^#{1,2}\s+(卷五：|Volume Five|Volume 5)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_6": re.compile(r"^#{1,2}\s+(卷六：|Volume Six|Volume 6)", flags=re.MULTILINE | re.IGNORECASE),
    "volume_7": re.compile(r"^#{1,2}\s+(卷七：|Volume Seven|Volume 7)", flags=re.MULTILINE | re.IGNORECASE),
    "follow_up": re.compile(r"^#{1,2}\s+(补充卷|针对性追问答复|Follow[- ]?Up)", flags=re.MULTILINE),
}

TRANSITION_SNIPPETS = [
    "系统执行提示",
    "后续卷宗正在继续生成",
    "后续卷宗将自动继续生成",
    "后续卷宗会自动继续生成",
    "请稍候，后续卷宗正在继续生成",
    "系统将以卷宗为单位为你自动生成",
    "系统将自动继续生成",
    "自动继续生成",
    "系统已接收到多卷自动生成的指令",
    "系统已锁定你的核心命理特征",
    "在即将自动生成的《卷一",
    "后续的卷宗中，我们将",
    "在后续的卷宗中，我们将",
    "下一卷再谈",
    "请查阅卷二",
    "请查阅卷三",
    "本报告为完整分析的第一卷",
    "本回复为总序与第一卷的开篇",
    "你不需要进行任何确认操作",
    "若你已准备好",
    "是否继续",
    "我们将翻开卷二",
    "我们将正式开启",
]

REDUNDANT_STOCK_LINE_PATTERNS = [
    re.compile(r"因为以上数据链已经明确成立，所以本段结论与行动建议严格基于该数据推导。?"),
    re.compile(r"本段结论与行动建议严格基于该数据推导。?"),
]

DROP_APPENDIX_LINE_SNIPPETS = [
    "## 附录五：如何使用这份完整卷宗",
    "使用建议一：",
    "使用建议二：",
    "使用建议三：",
    "使用建议四：",
]

UNAVAILABLE_DIVISIONAL_NOTE_PATTERNS = [
    re.compile(
        r"^\*?\(?注[:：]\s*D20\s+Vimsamsa,\s*D24\s+Chaturvimsamsa,\s*D27\s+Bhamsa\s+在本次计算中不可用[。.)）\*]*$"
    ),
    re.compile(
        r"^\*?\(?Note:\s*D20\s+Vimsamsa,\s*D24\s+Chaturvimsamsa,\s*D27\s+Bhamsa\s+are unavailable in this compute run[. )）\*]*$",
        flags=re.IGNORECASE,
    ),
]


def payload_has_user_questions(payload_text: str) -> bool:
    if not re.search(r"^USER_QUESTIONS:\s*$", payload_text, flags=re.MULTILINE):
        return False
    return bool(re.search(r"^-\s+.+$", payload_text, flags=re.MULTILINE))


def modes_for_requested_run(*, requested_mode: str, payload_text: str) -> list[str]:
    if requested_mode != "all":
        return [requested_mode]
    modes = list(REPORT_SEQUENCE)
    if payload_has_user_questions(payload_text):
        modes.append(FOLLOW_UP_MODE)
    return modes


def _trim_to_heading(text: str, mode: str) -> str:
    content = text.strip()
    if not content:
        return ""
    pattern = HEADING_PATTERNS.get(mode)
    if not pattern:
        return content
    match = pattern.search(content)
    if not match:
        return content
    return content[match.start() :].strip()


def _cut_summary_before_volume_heading(text: str) -> str:
    volume_match = re.search(
        r"^#{1,2}\s+(卷[一二三四五六七八九十]：|Volume\s+(One|Two|Three|Four|Five|Six|Seven|[1-7]))",
        text,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    if volume_match:
        return text[: volume_match.start()].rstrip()
    return text


def _strip_transition_paragraphs(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    cleaned: list[str] = []
    for line in lines:
        stripped = line.strip()
        if any(pattern.match(stripped) for pattern in UNAVAILABLE_DIVISIONAL_NOTE_PATTERNS):
            continue
        if any(pattern.search(stripped) for pattern in REDUNDANT_STOCK_LINE_PATTERNS):
            continue
        if any(snippet in stripped for snippet in TRANSITION_SNIPPETS):
            continue
        if any(snippet in stripped for snippet in DROP_APPENDIX_LINE_SNIPPETS):
            continue
        if stripped in {"---", "*后续卷宗正在继续生成中……*", "*后续卷宗将自动继续生成。*"}:
            continue
        cleaned.append(line)

    compacted: list[str] = []
    blank_run = 0
    for line in cleaned:
        if not line.strip():
            blank_run += 1
            if blank_run > 1:
                continue
        else:
            blank_run = 0
        compacted.append(line.rstrip())
    return "\n".join(compacted).strip()


def _normalize_for_dedupe(line: str) -> str:
    normalized = re.sub(r"[`*_>#-]", "", line)
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    return normalized


def _dedupe_repeated_long_lines(text: str) -> str:
    output: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("# ") or stripped.startswith("## ") or stripped.startswith("### "):
            output.append(line)
            continue
        key = _normalize_for_dedupe(stripped)
        if len(key) >= 48 and key in seen:
            continue
        seen.add(key)
        output.append(line)
    return "\n".join(output).strip()


def normalize_mode_output(text: str, *, mode: str) -> str:
    normalized = _trim_to_heading(text, mode)
    if mode == "summary":
        normalized = _cut_summary_before_volume_heading(normalized)
    normalized = _strip_transition_paragraphs(normalized)
    normalized = _dedupe_repeated_long_lines(normalized)
    return normalized.strip()


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _find_sidecar_path(reading_dir: Path, filename: str) -> Path | None:
    candidates = [
        reading_dir.parent / filename,
        reading_dir.parent.parent / filename,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def load_report_source_context(reading_dir: Path) -> dict[str, dict[str, Any]]:
    request_context_path = _find_sidecar_path(reading_dir, "request_context.json")
    pipeline_input_path = _find_sidecar_path(reading_dir, "pipeline_input.json")
    return {
        "request_context": _read_json(request_context_path) if request_context_path else {},
        "pipeline_input": _read_json(pipeline_input_path) if pipeline_input_path else {},
    }


def _format_timezone_label(raw_value: Any) -> str:
    if raw_value in (None, ""):
        return ""
    try:
        numeric = float(raw_value)
    except (TypeError, ValueError):
        return str(raw_value)
    sign = "+" if numeric >= 0 else "-"
    absolute = abs(numeric)
    hours = int(absolute)
    minutes = int(round((absolute - hours) * 60))
    return f"UTC{sign}{hours:02d}:{minutes:02d}"


def _infer_requested_priority(request_context: dict[str, Any]) -> str:
    explicit = str(request_context.get("requested_priority") or "").strip()
    if explicit:
        return explicit
    question = str(request_context.get("question") or "").strip()
    if not question:
        return ""
    compact = re.sub(r"\s+", "", question)
    if "事业" in compact or "财运" in compact or "工作" in compact or "赚钱" in compact:
        return "事业财运"
    if "感情" in compact or "关系" in compact or "婚姻" in compact or "伴侣" in compact:
        return "感情关系"
    if "未来3年" in compact or "三年" in compact or "趋势" in compact or "流年" in compact:
        return "未来3年趋势"
    if "完整分析" in compact or "全部卷宗" in compact or "覆盖事业、关系、财富、阶段运势" in compact:
        return "完整分析"
    return ""


def build_cover_block(reading_dir: Path) -> str:
    source = load_report_source_context(reading_dir)
    request_context = source["request_context"]
    pipeline_input = source["pipeline_input"]
    birth = pipeline_input.get("birth") or {}
    birth_location = birth.get("location") or {}
    meta = pipeline_input.get("meta") or {}

    name = str(request_context.get("name") or pipeline_input.get("name") or "未提供").strip() or "未提供"
    gender = str(request_context.get("gender") or pipeline_input.get("gender") or "未提供").strip() or "未提供"
    birth_date = str(request_context.get("birth_date") or birth.get("date") or "未提供").strip() or "未提供"
    birth_time = str(request_context.get("birth_time") or birth.get("time") or "未提供").strip() or "未提供"
    timezone_label = _format_timezone_label(request_context.get("timezone") or birth.get("timezone"))
    location_name = (
        str(request_context.get("location_name") or birth_location.get("name") or "未提供").strip() or "未提供"
    )
    request_time = str(request_context.get("created_at") or "未提供").strip() or "未提供"
    language = (
        str(request_context.get("report_language") or meta.get("report_language") or "未提供").strip() or "未提供"
    )
    request_id = str(request_context.get("request_id") or reading_dir.parent.name or "未提供").strip() or "未提供"
    requested_priority = _infer_requested_priority(request_context)
    english_cover = language.lower().startswith("en")

    birth_line = f"{birth_date} {birth_time}".strip()
    if timezone_label:
        birth_line = f"{birth_line} ({timezone_label})"

    if english_cover:
        lines = [
            "# Report Cover",
            "",
            f"- Name: {name}",
            f"- Gender: {gender}",
            f"- Birth: {birth_line}",
            f"- Birthplace: {location_name}",
            f"- Request Time: {request_time}",
            f"- Language: {language}",
            f"- request_id: {request_id}",
        ]
    else:
        lines = [
            "# 报告封面",
            "",
            f"- 姓名：{name}",
            f"- 性别：{gender}",
            f"- 出生：{birth_line}",
            f"- 出生地：{location_name}",
            f"- 请求时间：{request_time}",
            f"- 语言：{language}",
            f"- request_id：{request_id}",
        ]
    if requested_priority:
        lines.append(f"- {'Priority' if english_cover else '优先主题'}: {requested_priority}")
    return "\n".join(lines).strip()


def build_final_report_from_reading_dir(
    *,
    reading_dir: Path,
    destination_path: Path,
    include_follow_up: bool = False,
) -> Path:
    combined = assemble_report_text_from_reading_dir(reading_dir=reading_dir, include_follow_up=include_follow_up)
    destination_path.write_text(combined + ("\n" if combined else ""), encoding="utf-8")
    return destination_path


def assemble_report_text_from_reading_dir(*, reading_dir: Path, include_follow_up: bool = False) -> str:
    sections: list[str] = []
    cover_block = build_cover_block(reading_dir)
    if cover_block:
        sections.append(cover_block)
    sequence = list(REPORT_SEQUENCE) + ([APPENDIX_MODE] if (reading_dir / f"reading_{APPENDIX_MODE}.md").exists() else []) + ([FOLLOW_UP_MODE] if include_follow_up else [])
    for mode in sequence:
        path = reading_dir / f"reading_{mode}.md"
        if not path.exists() or path.stat().st_size == 0:
            continue
        normalized = normalize_mode_output(path.read_text(encoding="utf-8"), mode=mode)
        if normalized:
            sections.append(normalized)
    return "\n\n---\n\n".join(sections).strip()
