#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from engine.facts_contract import build_divisional_chart_inventory, build_shadbala_summary
from language_utils import analyze_language_consistency, extract_language_targets, normalize_language_code
from report_assembler import assemble_report_text_from_reading_dir, load_report_source_context


REPORT_MODES = [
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
DIVISIONAL_SECTION_TERMS = ("divisional charts", "divisional chart", "varga", "分盘", "分盤")
SHADBALA_SECTION_TERMS = ("shadbala", "planetary strength", "sixfold strength", "六力", "行星强度", "行星力量")
STRENGTH_RANKING_TERMS = (
    "strongest",
    "weakest",
    "most supported",
    "least supported",
    "stronger planets",
    "weaker planets",
    "最强",
    "最弱",
)
STRENGTH_WEIGHT_TERMS = (
    "interpretation weight",
    "weight interpretation",
    "weight the reading",
    "weighting",
    "interpretive emphasis",
    "how we interpret",
    "alters how we interpret",
    "important in interpretation",
    "priority in the reading",
    "解读权重",
    "解读中非常重要",
    "权重",
    "优先级",
)
YOGA_TERMS = ["yoga", "raja yoga", "dhana yoga", "格局"]
DASHA_TERMS = ["dasha", "antardasha", "大运", "子运"]
REMEDY_TERMS = ["建议", "行动", "remedy", "remedies", "practice", "习惯"]
CHARA_KARAKA_TERMS = ["chara karaka", "变曜", "AK", "AmK", "DK"]
PLACEHOLDER_TERMS = [
    "后续卷宗正在继续生成",
    "后续卷宗将自动继续生成",
    "后续卷宗会自动继续生成",
    "请稍候",
    "请查阅卷二",
    "请查阅卷三",
    "自动继续生成",
]
REDUNDANT_BOILERPLATE_TERMS = [
    "因为以上数据链已经明确成立，所以本段结论与行动建议严格基于该数据推导",
    "本段结论与行动建议严格基于该数据推导",
]
APPENDIX_EXPLANATION_TERMS = [
    "推导：",
    "进一步说明：",
    "使用建议一：",
    "使用建议二：",
    "使用建议三：",
    "使用建议四：",
    "如何使用这份完整卷宗",
]
PLANET_KEYS = {
    "Sun": ("太阳", "sun"),
    "Moon": ("月亮", "moon"),
    "Mars": ("火星", "mars"),
    "Mercury": ("水星", "mercury"),
    "Jupiter": ("木星", "jupiter"),
    "Venus": ("金星", "venus"),
    "Saturn": ("土星", "saturn"),
    "Rahu": ("罗睺", "rahu"),
    "Ketu": ("计都", "ketu", "凯图"),
}
DIVISIONAL_MARKERS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11", "D12", "D16", "D20", "D24", "D27", "D30", "D60", "Navamsa", "Hora", "Drekkana", "Dasamsa", "Saptamsa")
MIN_ZH_EFFECTIVE_CJK = 5000
MIN_EFFECTIVE_NONSPACE = 8000
MIN_RELEASE_SCORE = 85
COVER_FIELD_ALIASES = {
    "name": ("姓名", "Name"),
    "gender": ("性别", "Gender"),
    "birth": ("出生", "Birth"),
    "location": ("出生地", "Birthplace"),
    "request_time": ("请求时间", "Request Time"),
    "language": ("语言", "Language"),
    "request_id": ("request_id",),
    "priority": ("优先主题", "Priority"),
}
COVER_REQUIRED_FIELDS = ("name", "gender", "birth", "location", "request_time", "language", "request_id")
PRIORITY_LABEL_ALIASES = {
    "事业财运": ("事业", "财运", "工作", "赚钱", "财富稳固", "事业转型"),
    "感情关系": ("感情", "关系", "婚姻", "伴侣"),
    "未来3年趋势": ("未来3年", "三年", "趋势", "流年"),
    "完整分析": ("完整分析", "全部卷宗", "都讲", "覆盖事业、关系、财富、阶段运势"),
}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def file_nonempty(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 80


def any_contains(text: str, keys: list[str]) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in keys)


def split_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def is_heading(line: str) -> bool:
    return bool(re.match(r"^#{1,6}\s+", line))


def contains_term(line: str, terms: tuple[str, ...]) -> bool:
    lowered = line.lower()
    return any(term.lower() in lowered for term in terms)


def count_effective_chars(text: str) -> dict[str, int]:
    nonspace = len(re.sub(r"\s+", "", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return {"nonspace": nonspace, "cjk": cjk}


def detect_placeholder_lines(text: str) -> list[str]:
    lines = split_lines(text)
    return [line for line in lines if any(term in line for term in PLACEHOLDER_TERMS)][:10]


def detect_repeated_major_headings(text: str) -> dict[str, int]:
    return {
        "summary": len(re.findall(r"^#\s+(总序：|Opening Thesis|Opening)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_1": len(re.findall(r"^#{1,2}\s+(卷一：|Volume One|Volume 1)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_2": len(re.findall(r"^#{1,2}\s+(卷二：|Volume Two|Volume 2)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_3": len(re.findall(r"^#{1,2}\s+(卷三：|Volume Three|Volume 3)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_4": len(re.findall(r"^#{1,2}\s+(卷四：|Volume Four|Volume 4)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_5": len(re.findall(r"^#{1,2}\s+(卷五：|Volume Five|Volume 5)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_6": len(re.findall(r"^#{1,2}\s+(卷六：|Volume Six|Volume 6)", text, flags=re.MULTILINE | re.IGNORECASE)),
        "volume_7": len(re.findall(r"^#{1,2}\s+(卷七：|Volume Seven|Volume 7)", text, flags=re.MULTILINE | re.IGNORECASE)),
    }


def detect_cover_block(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    heading_index = next(
        (index for index, line in enumerate(lines) if line.strip() in {"# 报告封面", "# Report Cover"}),
        -1,
    )
    fields: dict[str, str] = {}
    if heading_index >= 0:
        for line in lines[heading_index + 1 : heading_index + 16]:
            match = re.match(r"^-\s*([^：:]+)[:：]\s*(.+?)\s*$", line.strip())
            if not match:
                continue
            label = match.group(1).strip()
            value = match.group(2).strip()
            for key, aliases in COVER_FIELD_ALIASES.items():
                if label in aliases:
                    fields[key] = value
                    break
    missing = [label for label in COVER_REQUIRED_FIELDS if not fields.get(label)]
    placeholders = [
        label
        for label, value in fields.items()
        if not value or value in {"未提供", "unknown", "unknown_chat", "unknown_sender", "unknown_message"}
    ]
    return {
        "ok": heading_index >= 0 and not missing and not placeholders,
        "heading_present": heading_index >= 0,
        "fields": fields,
        "missing_fields": missing,
        "placeholder_fields": placeholders,
    }


def _classify_priority_labels(line: str) -> set[str]:
    compact = re.sub(r"\s+", "", line)
    labels = {label for label, aliases in PRIORITY_LABEL_ALIASES.items() if any(alias in compact for alias in aliases)}
    return labels


def infer_requested_priority(request_context: dict[str, Any]) -> str:
    explicit = str(request_context.get("requested_priority") or "").strip()
    if explicit:
        return explicit
    question = str(request_context.get("question") or "").strip()
    if not question:
        return ""
    labels = _classify_priority_labels(question)
    if "完整分析" in labels:
        return "完整分析"
    for label in ("事业财运", "感情关系", "未来3年趋势"):
        if label in labels:
            return label
    return ""


def detect_priority_mismatch(text: str, request_context: dict[str, Any], cover_fields: dict[str, str]) -> dict[str, Any]:
    expected = infer_requested_priority(request_context)
    if not expected:
        return {"ok": True, "expected": "", "cover_priority": "", "conflict_lines": []}
    cover_priority = str(cover_fields.get("priority") or "").strip()
    conflict_lines: list[str] = []
    if cover_priority and cover_priority != expected:
        conflict_lines.append(f"封面优先主题={cover_priority}")
    for line in split_lines(text)[:100]:
        if line.startswith("- 优先主题："):
            continue
        if not any(marker in line for marker in ("优先", "重中之重", "先看", "第一卷")):
            continue
        labels = _classify_priority_labels(line)
        if not labels:
            continue
        if expected == "完整分析":
            if any(label != "完整分析" for label in labels):
                conflict_lines.append(line)
            continue
        if expected not in labels:
            conflict_lines.append(line)
    return {
        "ok": not conflict_lines and (not cover_priority or cover_priority == expected),
        "expected": expected,
        "cover_priority": cover_priority,
        "conflict_lines": conflict_lines[:6],
    }


def _is_cover_line(line: str) -> bool:
    stripped = line.strip()
    if stripped in {"# 报告封面", "# Report Cover"}:
        return True
    return bool(re.match(r"^-\s*(姓名|性别|出生|出生地|请求时间|语言|request_id|优先主题|Name|Gender|Birth|Birthplace|Request Time|Language|Priority)[:：]", stripped))


def _is_data_line(line: str) -> bool:
    stripped = line.strip()
    if _is_cover_line(stripped):
        return False
    if _is_analysis_line(stripped):
        return False
    patterns = (
        r"^(?:[-*]|\d+\.)\s+\*\*[^*]+\*\*[:：]",
        r"^[A-Za-z\u4e00-\u9fff]+(?:\s*\([A-Za-z][A-Za-z\s]+\))?[:：].*?(?:第\d+宫|rupa|强度)",
        r"^(?:[-*]\s+)?\*\*数据\*\*[:：]",
    )
    return any(re.search(pattern, stripped) for pattern in patterns)


def _is_analysis_line(line: str) -> bool:
    stripped = line.strip()
    if _is_cover_line(stripped):
        return False
    return (
        "分析：" in stripped
        or "**分析**：" in stripped
        or "Analysis:" in stripped
        or "**Analysis**:" in stripped
        or ("因为" in stripped and "所以" in stripped)
        or ("because" in stripped.lower() and " so " in stripped.lower())
    )


def detect_data_first_continuity(text: str) -> dict[str, Any]:
    lines = [line for line in split_lines(text) if not _is_cover_line(line)]
    paired = 0
    because_so = 0
    orphan_data: list[str] = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        if ("因为" in line and "所以" in line) or ("because" in lowered and " so " in lowered):
            because_so += 1
        if not _is_data_line(line):
            continue
        window = lines[index + 1 : index + 4]
        if any(_is_analysis_line(candidate) for candidate in window):
            paired += 1
        else:
            orphan_data.append(line)
    ok = paired >= 6 and len(orphan_data) <= 2
    return {
        "ok": ok,
        "paired_data_blocks": paired,
        "because_so_lines": because_so,
        "orphan_data_lines": orphan_data[:8],
    }


def detect_dasha_window_detail(text: str) -> dict[str, Any]:
    evidence: list[str] = []
    for line in split_lines(text):
        if not any(term in line for term in DASHA_TERMS):
            continue
        if re.search(r"\d{4}[-年/.]\d{1,2}(?:[-月/.]\d{1,2})?", line):
            evidence.append(line)
    return {"ok": len(evidence) >= 5, "evidence_lines": evidence[:8], "count": len(evidence)}


def detect_relationship_timing(text: str) -> dict[str, Any]:
    relationship_terms = ("婚运", "结婚", "婚姻", "伴侣", "相遇", "相识", "恋爱")
    timing_terms = ("时间节点", "时间", "节点", "窗口", "年份", "月份", "阶段")
    evidence: list[str] = []
    for line in split_lines(text):
        if not any(term in line for term in relationship_terms):
            continue
        if not any(term in line for term in timing_terms):
            continue
        if re.search(r"\d{4}[-年/.]\d{1,2}", line):
            evidence.append(line)
    return {"ok": len(evidence) >= 2, "evidence_lines": evidence[:8], "count": len(evidence)}


def detect_redundant_boilerplate(text: str) -> dict[str, Any]:
    lines = split_lines(text)
    hits = [line for line in lines if any(term in line for term in REDUNDANT_BOILERPLATE_TERMS)]
    return {"ok": not hits, "count": len(hits), "evidence_lines": hits[:8]}


def _normalize_repeat_key(line: str) -> str:
    normalized = re.sub(r"[`*_>#-]", "", line)
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    return normalized


def detect_duplicate_long_lines(text: str) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    originals: dict[str, str] = {}
    for line in split_lines(text):
        if is_heading(line) or _is_cover_line(line):
            continue
        key = _normalize_repeat_key(line)
        if len(key) < 48:
            continue
        counts[key] += 1
        originals.setdefault(key, line)
    repeated = {originals[key]: count for key, count in counts.items() if count >= 6}
    return {"ok": not repeated, "repeated_lines": repeated}


def detect_appendix_index_discipline(text: str) -> dict[str, Any]:
    lines = split_lines(text)
    appendix_lines: list[str] = []
    in_appendix = False
    for line in lines:
        if re.match(r"^##\s+附录[一二三四五六七八九十]", line) or re.match(r"^##\s+Appendix", line, re.IGNORECASE):
            in_appendix = True
            continue
        if in_appendix and is_heading(line):
            in_appendix = False
        if in_appendix:
            appendix_lines.append(line)
    violations = [
        line
        for line in appendix_lines
        if any(term in line for term in APPENDIX_EXPLANATION_TERMS) or len(re.sub(r"\s+", "", line)) > 180
    ]
    return {"ok": not violations, "violations": violations[:8]}


def _normalize_planet_name(raw_line: str) -> str | None:
    lowered = raw_line.lower()
    for canonical, aliases in PLANET_KEYS.items():
        if any(alias.lower() in lowered for alias in aliases):
            return canonical
    return None


def detect_current_dasha_conflicts(text: str) -> dict[str, Any]:
    lines = split_lines(text)
    current_lines: list[str] = []
    for line in lines:
        lowered = line.lower()
        if "未来大运" in line or "future dasha" in lowered:
            continue
        if "过去" in line and "大运" in line:
            continue
        explicit_current = (
            "当前大运" in line
            or "目前大运" in line
            or "目前正处于" in line
            or "你目前正处于" in line
            or "当前时运锁定" in line
            or "current dasha" in lowered
            or "currently in" in lowered
            or ("正处于" in line and "大运" in line)
        )
        if explicit_current and ("大运" in line or "dasha" in lowered):
            current_lines.append(line)
    found: list[str] = []
    for line in current_lines:
        planet = _normalize_planet_name(line)
        if planet and planet not in found:
            found.append(planet)
    return {"ok": len(found) <= 1, "current_dasha_values": found, "evidence_lines": current_lines[:6]}


def detect_planet_house_conflicts(text: str) -> dict[str, Any]:
    lines = split_lines(text)
    evidence: dict[str, list[str]] = {}
    houses_by_planet: dict[str, set[str]] = {}
    alias_map = {
        canonical: sorted({alias for alias in aliases if alias}, key=len, reverse=True)
        for canonical, aliases in PLANET_KEYS.items()
    }
    for line in lines:
        if any(marker.lower() in line.lower() for marker in DIVISIONAL_MARKERS):
            continue
        if "流年" in line or "transit" in line.lower():
            continue
        if "落入第" not in line and "落在第" not in line and "位于第" not in line:
            continue
        for planet, aliases in alias_map.items():
            for alias in aliases:
                pattern = re.compile(
                    rf"{re.escape(alias)}[^:\n：]{{0,16}}[:：][^。\n；;]*?(?:落入第|落在第|位于第)(\d{{1,2}})宫",
                    re.IGNORECASE,
                )
                match = pattern.search(line)
                if not match:
                    continue
                houses_by_planet.setdefault(planet, set()).add(match.group(1))
                evidence.setdefault(planet, []).append(line)
                break
    conflicts = {planet: sorted(houses) for planet, houses in houses_by_planet.items() if len(houses) > 1}
    return {
        "ok": not conflicts,
        "conflicts": conflicts,
        "evidence": {planet: evidence[planet][:6] for planet in conflicts},
    }


def alias_patterns(alias: str) -> list[re.Pattern[str]]:
    if re.fullmatch(r"D\d+", alias, flags=re.IGNORECASE):
        number = alias[1:]
        return [re.compile(rf"\bD[\s\-_]?{number}\b", re.IGNORECASE)]
    return [re.compile(rf"\b{re.escape(alias)}\b", re.IGNORECASE)]


def line_matches_alias(line: str, aliases: list[str]) -> bool:
    return any(pattern.search(line) for alias in aliases for pattern in alias_patterns(alias))


def load_divisional_inventory(chart_json: dict[str, Any]) -> list[dict[str, Any]]:
    facts = chart_json.get("facts") or {}
    inventory = facts.get("divisional_chart_inventory")
    if isinstance(inventory, list) and inventory:
        return inventory
    natal_positions = ((chart_json.get("natal") or {}).get("rasi_positions") or [])
    divisional = chart_json.get("divisional") or {}
    return build_divisional_chart_inventory(natal_positions, divisional)


def load_shadbala_summary(chart_json: dict[str, Any]) -> dict[str, Any]:
    facts = chart_json.get("facts") or {}
    summary = facts.get("shadbala_summary")
    if isinstance(summary, dict) and summary:
        return summary
    strength = chart_json.get("strength") or {}
    return build_shadbala_summary(strength.get("shadbala"), ishtaphala=strength.get("ishtaphala"))


def load_expected_report_language(out_dir: Path) -> str:
    merged_input = read_json(out_dir / ".merged_input.json")
    meta = merged_input.get("meta") or {}
    report_language = normalize_language_code(str(meta.get("report_language") or ""), fallback="")
    if report_language:
        return report_language
    interaction_language = normalize_language_code(str(meta.get("interaction_language") or ""), fallback="")
    if interaction_language:
        return interaction_language

    payload_text = read_text(out_dir / "reader_payload.md")
    _, payload_report_language = extract_language_targets(payload_text)
    return payload_report_language or "zh-CN"


def extract_ephemeris_ref_lines(payload_text: str) -> list[str]:
    return [line.strip() for line in payload_text.splitlines() if line.strip().startswith("EPHEMERIS_VISUAL_REF:")]


def extract_divisional_hits(text: str, inventory: list[dict[str, Any]]) -> tuple[dict[str, list[str]], list[str], list[str]]:
    lines = split_lines(text)
    available = [item for item in inventory if item.get("source_present")]
    hits: dict[str, list[str]] = {}

    for item in available:
        evidence = [line for line in lines if line_matches_alias(line, item.get("aliases") or [])]
        if evidence:
            hits[item["canonical_id"]] = evidence[:3]

    hit_ids = sorted(hits)
    missing_ids = [item["canonical_id"] for item in available if item["canonical_id"] not in hits]
    return hits, hit_ids, missing_ids


def detect_shadbala_evidence(text: str) -> dict[str, Any]:
    lines = split_lines(text)
    section_lines = [line for line in lines if contains_term(line, SHADBALA_SECTION_TERMS)]
    ranking_lines = [line for line in lines if contains_term(line, STRENGTH_RANKING_TERMS)]
    weight_lines = [line for line in lines if contains_term(line, STRENGTH_WEIGHT_TERMS)]
    ok = bool(section_lines) and bool(ranking_lines) and bool(weight_lines)
    return {
        "ok": ok,
        "section_lines": section_lines[:3],
        "ranking_lines": ranking_lines[:3],
        "weight_lines": weight_lines[:3],
    }


def evaluate_quality_gate(out_dir: Path, reading_dir: Path) -> dict[str, Any]:
    source_context = load_report_source_context(reading_dir)
    request_context = source_context["request_context"]
    chart_json = read_json(out_dir / "chart.json")
    payload_text = read_text(out_dir / "reader_payload.md")
    inventory = load_divisional_inventory(chart_json)
    shadbala_summary = load_shadbala_summary(chart_json)

    readings = {mode: read_text(reading_dir / f"reading_{mode}.md") for mode in REPORT_MODES}
    raw_text = "\n\n".join(text for text in readings.values() if text)
    combined = assemble_report_text_from_reading_dir(reading_dir=reading_dir, include_follow_up=False)
    lines = split_lines(combined)
    cover_block = detect_cover_block(combined)
    expected_report_language = load_expected_report_language(out_dir)
    ephemeris_ref_lines = extract_ephemeris_ref_lines(payload_text)
    language_check = analyze_language_consistency(combined, expected_report_language)
    effective_chars = count_effective_chars(combined)
    placeholder_lines = detect_placeholder_lines(raw_text)
    redundant_boilerplate = detect_redundant_boilerplate(raw_text)
    duplicate_long_lines = detect_duplicate_long_lines(combined)
    repeated_headings = detect_repeated_major_headings(combined)
    appendix_index_discipline = detect_appendix_index_discipline(raw_text)
    dasha_conflicts = detect_current_dasha_conflicts(combined)
    dasha_window_detail = detect_dasha_window_detail(combined)
    relationship_timing = detect_relationship_timing(combined)
    planet_house_conflicts = detect_planet_house_conflicts(combined)
    priority_mismatch = detect_priority_mismatch(combined, request_context, cover_block["fields"])
    data_first_continuity = detect_data_first_continuity(combined)
    length_ok = (
        effective_chars["cjk"] >= MIN_ZH_EFFECTIVE_CJK
        if expected_report_language == "zh-CN"
        else effective_chars["nonspace"] >= MIN_EFFECTIVE_NONSPACE
    )

    divisional_hits, hit_ids, missing_ids = extract_divisional_hits(combined, inventory)
    available_ids = [item["canonical_id"] for item in inventory if item.get("source_present")]
    unavailable_ids = [item["canonical_id"] for item in inventory if not item.get("source_present")]
    divisional_heading_lines = [line for line in lines if is_heading(line) and contains_term(line, DIVISIONAL_SECTION_TERMS)]
    required_divisional_hits = min(8, len(available_ids)) if available_ids else 0
    divisional_ok = bool(divisional_heading_lines) and len(hit_ids) >= required_divisional_hits

    shadbala_evidence = detect_shadbala_evidence(combined)
    shadbala_heading_lines = [line for line in lines if is_heading(line) and contains_term(line, SHADBALA_SECTION_TERMS)]
    shadbala_ok = bool(shadbala_heading_lines) and shadbala_evidence["ok"]

    checks: list[dict[str, Any]] = [
        {"name": "chart.json exists", "ok": file_nonempty(out_dir / "chart.json"), "note": "核心结构化盘数据", "blocking": True},
        {"name": "reader_payload.md exists", "ok": file_nonempty(out_dir / "reader_payload.md"), "note": "Reader 输入载荷", "blocking": True},
        {
            "name": "final report cover block is present and complete",
            "ok": cover_block["ok"],
            "note": f"missing={cover_block['missing_fields'] or 'none'}, placeholders={cover_block['placeholder_fields'] or 'none'}",
            "blocking": True,
        },
        {
            "name": "reader_payload includes transit ephemeris references",
            "ok": bool(ephemeris_ref_lines),
            "note": f"命中 {len(ephemeris_ref_lines)} 条 EPHEMERIS_VISUAL_REF",
            "blocking": True,
        },
        {
            "name": f"matches report language {expected_report_language}",
            "ok": bool(language_check["ok"]),
            "note": f"foreign_lines={len(language_check['foreign_lines'])}",
            "blocking": True,
        },
        {
            "name": "no placeholder continuation text in final report",
            "ok": not placeholder_lines,
            "note": f"占位语命中 {len(placeholder_lines)}",
            "blocking": True,
        },
        {
            "name": "no stock evidence-seal boilerplate",
            "ok": redundant_boilerplate["ok"],
            "note": f"复读盖章句命中 {redundant_boilerplate['count']}",
            "blocking": False,
        },
        {
            "name": "no high-frequency duplicate long lines",
            "ok": duplicate_long_lines["ok"],
            "note": f"重复长句 {len(duplicate_long_lines['repeated_lines'])}",
            "blocking": False,
        },
        {
            "name": "major headings appear once and in final form",
            "ok": all(
                repeated_headings[key] == 1
                for key in ("summary", "volume_1", "volume_2", "volume_3", "volume_4", "volume_5", "volume_6", "volume_7")
            ),
            "note": f"counts={repeated_headings}",
            "blocking": True,
        },
        {
            "name": "effective body length meets minimum",
            "ok": length_ok,
            "note": f"cjk={effective_chars['cjk']}, nonspace={effective_chars['nonspace']}",
            "blocking": False,
        },
        {
            "name": "data-first structure stays continuous",
            "ok": data_first_continuity["ok"],
            "note": f"paired={data_first_continuity['paired_data_blocks']}, because_so={data_first_continuity['because_so_lines']}, orphan={len(data_first_continuity['orphan_data_lines'])}",
            "blocking": True,
        },
        {
            "name": "appendices stay index-like and do not rewrite正文",
            "ok": appendix_index_discipline["ok"],
            "note": f"附录解释性违规 {len(appendix_index_discipline['violations'])}",
            "blocking": False,
        },
        {
            "name": "priority matches request context",
            "ok": priority_mismatch["ok"],
            "note": f"expected={priority_mismatch['expected'] or 'none'}, cover={priority_mismatch['cover_priority'] or 'none'}",
            "blocking": True,
        },
        {
            "name": "current dasha wording is internally consistent",
            "ok": dasha_conflicts["ok"],
            "note": ",".join(dasha_conflicts["current_dasha_values"]) or "single-or-none",
            "blocking": True,
        },
        {
            "name": "dasha section includes detailed date windows",
            "ok": dasha_window_detail["ok"],
            "note": f"命中 {dasha_window_detail['count']} 条带日期的大运/子运节点",
            "blocking": False,
        },
        {
            "name": "relationship section includes encounter and marriage timing nodes",
            "ok": relationship_timing["ok"],
            "note": f"命中 {relationship_timing['count']} 条情感时间节点",
            "blocking": False,
        },
        {
            "name": "planet house statements are internally consistent",
            "ok": planet_house_conflicts["ok"],
            "note": ",".join(f"{planet}:{'/'.join(houses)}" for planet, houses in planet_house_conflicts["conflicts"].items()) or "single-house-per-planet",
            "blocking": True,
        },
        {
            "name": f"divisional charts coverage >= {required_divisional_hits}/{len(available_ids)}",
            "ok": divisional_ok,
            "note": f"命中 {len(hit_ids)}/{len(available_ids)}",
            "blocking": True,
        },
        {"name": "mentions Chara Karaka", "ok": any_contains(combined, CHARA_KARAKA_TERMS), "note": "七变曜/角色星", "blocking": False},
        {"name": "mentions Shadbala", "ok": shadbala_ok, "note": "行星力量分析", "blocking": True},
        {"name": "mentions Yoga", "ok": any_contains(combined, YOGA_TERMS), "note": "关键格局识别", "blocking": False},
        {"name": "mentions Dasha timing", "ok": any_contains(combined, DASHA_TERMS), "note": "时运推演", "blocking": True},
        {"name": "has practical remedies", "ok": any_contains(combined, REMEDY_TERMS), "note": "改运/行动建议", "blocking": True},
    ]

    passed = sum(1 for item in checks if item["ok"])
    total = len(checks)
    score = round(passed / total * 100) if total else 0
    blocking_checks = [item for item in checks if item.get("blocking")]
    blocking_passed = sum(1 for item in blocking_checks if item["ok"])
    blocking_total = len(blocking_checks)
    blocking_failures = [item["name"] for item in blocking_checks if not item["ok"]]
    advisory_failures = [item["name"] for item in checks if not item["ok"] and not item.get("blocking")]
    release_ok = not blocking_failures and score >= MIN_RELEASE_SCORE

    return {
        "checks": checks,
        "score": score,
        "passed": passed,
        "total": total,
        "release_ok": release_ok,
        "blocking_passed": blocking_passed,
        "blocking_total": blocking_total,
        "blocking_failures": blocking_failures,
        "advisory_failures": advisory_failures,
        "divisional": {
            "required_hits": required_divisional_hits,
            "available_ids": available_ids,
            "unavailable_ids": unavailable_ids,
            "heading_lines": divisional_heading_lines[:3],
            "hit_ids": hit_ids,
            "missing_ids": missing_ids,
            "evidence": divisional_hits,
        },
        "language": {
            "expected_report_language": expected_report_language,
            "cjk_count": language_check["cjk_count"],
            "latin_word_count": language_check["latin_word_count"],
            "foreign_lines": language_check["foreign_lines"],
            "ok": bool(language_check["ok"]),
        },
        "cover": cover_block,
        "final_report": {
            "effective_cjk_chars": effective_chars["cjk"],
            "effective_nonspace_chars": effective_chars["nonspace"],
            "placeholder_lines": placeholder_lines,
            "redundant_boilerplate": redundant_boilerplate,
            "duplicate_long_lines": duplicate_long_lines,
            "repeated_headings": repeated_headings,
            "data_first_continuity": data_first_continuity,
            "appendix_index_discipline": appendix_index_discipline,
            "priority_mismatch": priority_mismatch,
            "current_dasha": dasha_conflicts,
            "dasha_window_detail": dasha_window_detail,
            "relationship_timing": relationship_timing,
            "planet_house_conflicts": planet_house_conflicts,
            "length_ok": length_ok,
        },
        "shadbala": {
            "summary": shadbala_summary,
            "heading_lines": shadbala_heading_lines[:3],
            "section_lines": shadbala_evidence["section_lines"],
            "ranking_lines": shadbala_evidence["ranking_lines"],
            "weight_lines": shadbala_evidence["weight_lines"],
            "ok": shadbala_ok,
        },
        "artifacts": {
            mode: file_nonempty(reading_dir / f"reading_{mode}.md")
            for mode in REPORT_MODES
        },
    }


def render_report(result: dict[str, Any], out_dir: Path, reading_dir: Path) -> str:
    lines: list[str] = []
    lines.append("# E2E Acceptance Report")
    lines.append("")
    lines.append(f"- Score: **{result['score']}/100**")
    lines.append(f"- Passed: **{result['passed']}/{result['total']}**")
    lines.append(f"- Release Ready: **{'yes' if result.get('release_ok') else 'no'}**")
    lines.append(f"- Blocking Checks: **{result.get('blocking_passed', 0)}/{result.get('blocking_total', 0)}**")
    lines.append(f"- Out Dir: `{out_dir}`")
    lines.append(f"- Reading Dir: `{reading_dir}`")
    lines.append("")
    if result.get("blocking_failures") or result.get("advisory_failures"):
        lines.append("## Gate Summary")
        lines.append("")
        lines.append(f"- Blocking failures: {', '.join(result.get('blocking_failures') or ['none'])}")
        lines.append(f"- Advisory failures: {', '.join(result.get('advisory_failures') or ['none'])}")
        lines.append("")
    lines.append("## Checks")
    lines.append("")

    for item in result["checks"]:
        lines.append(f"- {'✅' if item['ok'] else '❌'} {item['name']} — {item['note']}")

    lines.append("")
    lines.append("## Language Consistency")
    lines.append("")
    lines.append(f"- Expected report language: {result['language']['expected_report_language']}")
    lines.append(f"- CJK character count: {result['language']['cjk_count']}")
    lines.append(f"- Latin word count: {result['language']['latin_word_count']}")
    lines.append("- Foreign-language evidence lines:")
    for line in result["language"]["foreign_lines"] or ["none"]:
        lines.append(f"  - {line}")

    lines.append("")
    lines.append("## Final Report Integrity")
    lines.append("")
    lines.append(f"- Cover fields: {result['cover']['fields']}")
    lines.append(f"- Cover missing fields: {result['cover']['missing_fields'] or 'none'}")
    lines.append(f"- Cover placeholder fields: {result['cover']['placeholder_fields'] or 'none'}")
    lines.append(f"- Effective CJK chars: {result['final_report']['effective_cjk_chars']}")
    lines.append(f"- Effective nonspace chars: {result['final_report']['effective_nonspace_chars']}")
    lines.append(f"- Repeated major headings: {result['final_report']['repeated_headings']}")
    lines.append(
        f"- Data-first continuity: paired={result['final_report']['data_first_continuity']['paired_data_blocks']}, "
        f"because_so={result['final_report']['data_first_continuity']['because_so_lines']}, "
        f"orphan={len(result['final_report']['data_first_continuity']['orphan_data_lines'])}"
    )
    lines.append("- Data-first orphan lines:")
    for line in result["final_report"]["data_first_continuity"]["orphan_data_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append(
        f"- Priority expectation: {result['final_report']['priority_mismatch']['expected'] or 'none'} "
        f"(cover={result['final_report']['priority_mismatch']['cover_priority'] or 'none'})"
    )
    lines.append("- Priority conflict lines:")
    for line in result["final_report"]["priority_mismatch"]["conflict_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Placeholder lines:")
    for line in result["final_report"]["placeholder_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Redundant boilerplate lines:")
    for line in result["final_report"]["redundant_boilerplate"]["evidence_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Duplicate long lines:")
    if result["final_report"]["duplicate_long_lines"]["repeated_lines"]:
        for line, count in result["final_report"]["duplicate_long_lines"]["repeated_lines"].items():
            lines.append(f"  - ({count}x) {line}")
    else:
        lines.append("  - none")
    lines.append("- Appendix index discipline violations:")
    for line in result["final_report"]["appendix_index_discipline"]["violations"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append(f"- Current dasha values: {', '.join(result['final_report']['current_dasha']['current_dasha_values']) or 'none'}")
    lines.append("- Current dasha evidence lines:")
    for line in result["final_report"]["current_dasha"]["evidence_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append(f"- Dasha window detail count: {result['final_report']['dasha_window_detail']['count']}")
    lines.append("- Dasha window detail evidence lines:")
    for line in result["final_report"]["dasha_window_detail"]["evidence_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append(f"- Relationship timing count: {result['final_report']['relationship_timing']['count']}")
    lines.append("- Relationship timing evidence lines:")
    for line in result["final_report"]["relationship_timing"]["evidence_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Planet house conflicts:")
    if result["final_report"]["planet_house_conflicts"]["conflicts"]:
        for planet, houses in result["final_report"]["planet_house_conflicts"]["conflicts"].items():
            lines.append(f"  - {planet}: {', '.join(houses)}")
            for evidence_line in result["final_report"]["planet_house_conflicts"]["evidence"].get(planet, []):
                lines.append(f"    - {evidence_line}")
    else:
        lines.append("  - none")

    lines.append("")
    lines.append("## Divisional Coverage Detail")
    lines.append("")
    lines.append(f"- Required hits: {result['divisional']['required_hits']}")
    lines.append(f"- Available canonical charts: {', '.join(result['divisional']['available_ids']) or 'none'}")
    lines.append(f"- Hit canonical charts: {', '.join(result['divisional']['hit_ids']) or 'none'}")
    lines.append(f"- Missing canonical charts: {', '.join(result['divisional']['missing_ids']) or 'none'}")
    lines.append(f"- Unavailable from compute: {', '.join(result['divisional']['unavailable_ids']) or 'none'}")
    if result["divisional"]["heading_lines"]:
        lines.append("- Divisional section headings:")
        for line in result["divisional"]["heading_lines"]:
            lines.append(f"  - {line}")
    if result["divisional"]["evidence"]:
        lines.append("- Divisional evidence lines:")
        for canonical_id, evidence_lines in result["divisional"]["evidence"].items():
            for line in evidence_lines:
                lines.append(f"  - {canonical_id}: {line}")

    lines.append("")
    lines.append("## Shadbala Evidence")
    lines.append("")
    if result["shadbala"]["heading_lines"]:
        lines.append("- Shadbala headings:")
        for line in result["shadbala"]["heading_lines"]:
            lines.append(f"  - {line}")
    lines.append("- Section evidence lines:")
    for line in result["shadbala"]["section_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Strongest/weakest evidence lines:")
    for line in result["shadbala"]["ranking_lines"] or ["none"]:
        lines.append(f"  - {line}")
    lines.append("- Interpretation weight evidence lines:")
    for line in result["shadbala"]["weight_lines"] or ["none"]:
        lines.append(f"  - {line}")
    if result["shadbala"]["summary"].get("one_paragraph_summary"):
        lines.append(f"- Compute summary: {result['shadbala']['summary']['one_paragraph_summary']}")

    lines.append("")
    lines.append("## Artifacts")
    for mode in REPORT_MODES:
        path = reading_dir / f"reading_{mode}.md"
        lines.append(f"- {mode}: {'OK' if result['artifacts'][mode] else 'MISSING'} ({path})")

    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Quality gate for astrology E2E")
    ap.add_argument("--out", required=True, help="run out dir (contains chart.txt/chart.json)")
    ap.add_argument("--readings", required=True, help="reader output dir")
    ap.add_argument("--write-report", required=True, help="output markdown report path")
    args = ap.parse_args()

    out_dir = Path(args.out)
    reading_dir = Path(args.readings)
    report_path = Path(args.write_report)

    result = evaluate_quality_gate(out_dir, reading_dir)
    report = render_report(result, out_dir, reading_dir)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    ok = result["passed"] == result["total"]

    print(
        json.dumps(
            {
                "ok": ok,
                "score": result["score"],
                "passed": result["passed"],
                "total": result["total"],
                "report": str(report_path),
            },
            ensure_ascii=False,
        )
    )
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
