#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from engine.facts_contract import build_divisional_chart_inventory, build_shadbala_summary


REPORT_MODES = ["summary", "volume_1", "volume_2", "volume_3", "follow_up"]
DIVISIONAL_SECTION_TERMS = ("divisional charts", "divisional chart", "varga", "分盘", "分盤")
SHADBALA_SECTION_TERMS = ("shadbala", "planetary strength", "sixfold strength", "六力", "行星强度")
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
    chart_json = read_json(out_dir / "chart.json")
    inventory = load_divisional_inventory(chart_json)
    shadbala_summary = load_shadbala_summary(chart_json)

    readings = {mode: read_text(reading_dir / f"reading_{mode}.md") for mode in REPORT_MODES}
    combined = "\n\n".join(value for value in readings.values() if value)
    lines = split_lines(combined)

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
        {"name": "chart.json exists", "ok": file_nonempty(out_dir / "chart.json"), "note": "核心结构化盘数据"},
        {"name": "reader_payload.md exists", "ok": file_nonempty(out_dir / "reader_payload.md"), "note": "Reader 输入载荷"},
        {
            "name": f"divisional charts coverage >= {required_divisional_hits}/{len(available_ids)}",
            "ok": divisional_ok,
            "note": f"命中 {len(hit_ids)}/{len(available_ids)}",
        },
        {"name": "mentions Chara Karaka", "ok": any_contains(combined, CHARA_KARAKA_TERMS), "note": "七变曜/角色星"},
        {"name": "mentions Shadbala", "ok": shadbala_ok, "note": "行星力量分析"},
        {"name": "mentions Yoga", "ok": any_contains(combined, YOGA_TERMS), "note": "关键格局识别"},
        {"name": "mentions Dasha timing", "ok": any_contains(combined, DASHA_TERMS), "note": "时运推演"},
        {"name": "has practical remedies", "ok": any_contains(combined, REMEDY_TERMS), "note": "改运/行动建议"},
    ]

    passed = sum(1 for item in checks if item["ok"])
    total = len(checks)
    score = round(passed / total * 100) if total else 0

    return {
        "checks": checks,
        "score": score,
        "passed": passed,
        "total": total,
        "divisional": {
            "required_hits": required_divisional_hits,
            "available_ids": available_ids,
            "unavailable_ids": unavailable_ids,
            "heading_lines": divisional_heading_lines[:3],
            "hit_ids": hit_ids,
            "missing_ids": missing_ids,
            "evidence": divisional_hits,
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
    lines.append(f"- Out Dir: `{out_dir}`")
    lines.append(f"- Reading Dir: `{reading_dir}`")
    lines.append("")
    lines.append("## Checks")
    lines.append("")

    for item in result["checks"]:
        lines.append(f"- {'✅' if item['ok'] else '❌'} {item['name']} — {item['note']}")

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

    print(
        json.dumps(
            {
                "ok": True,
                "score": result["score"],
                "passed": result["passed"],
                "total": result["total"],
                "report": str(report_path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
