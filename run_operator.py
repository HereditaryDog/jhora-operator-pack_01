from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from engine.compute import compute_all
from engine.compute_chart import render_prompt_text
from engine.facts_contract import render_divisional_inventory_lines, render_shadbala_summary_lines
from engine.pyjhora_runtime import apply_pyjhora_compat_patches, ensure_outdir, load_input
from language_utils import resolve_report_language
from transit_ephemeris import build_transit_ephemeris_bundle

DEFAULT_SETTINGS: dict[str, Any] = {
    "ayanamsa_mode": "LAHIRI",
    "use_true_nodes": True,
    "include_western_planets": False,
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def today_local_date() -> str:
    return datetime.now().astimezone().date().isoformat()


def read_json(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, data: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def validate_input(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    birth = data.get("birth") or {}
    loc = birth.get("location") or {}
    meta = data.get("meta") or {}

    if not birth.get("date"):
        errors.append("Missing birth.date (expected YYYY-MM-DD)")
    if not birth.get("time"):
        errors.append("Missing birth.time (expected HH:MM:SS, 24-hour)")
    if birth.get("time") and len(str(birth.get("time")).split(":")) != 3:
        errors.append("Invalid birth.time format (expected HH:MM:SS)")

    if birth.get("timezone") in (None, ""):
        errors.append("Missing birth.timezone (numeric UTC offset required)")
    else:
        try:
            float(birth.get("timezone"))
        except Exception:
            errors.append("Invalid birth.timezone (must be numeric, e.g. 8 or -5)")

    if not loc.get("name"):
        errors.append("Missing birth.location.name")
    if loc.get("lat") in (None, ""):
        errors.append("Missing birth.location.lat")
    else:
        try:
            float(loc.get("lat"))
        except Exception:
            errors.append("Invalid birth.location.lat")

    if loc.get("lon") in (None, ""):
        errors.append("Missing birth.location.lon")
    else:
        try:
            float(loc.get("lon"))
        except Exception:
            errors.append("Invalid birth.location.lon")

    tc = meta.get("time_confidence")
    if tc and tc not in {"exact", "approximate", "unknown"}:
        errors.append("Invalid meta.time_confidence (use exact | approximate | unknown)")

    if tc in {"approximate", "unknown"} and not meta.get("approximate_time_confirmed", False):
        errors.append("Birth time is not exact. Set meta.approximate_time_confirmed=true before running.")

    return errors


def build_state(template_path: str, *, input_path: str, outdir: str, mode: str, data: dict[str, Any]) -> dict[str, Any]:
    state = read_json(template_path)
    state["reading_id"] = hashlib.sha256(f"{input_path}:{datetime.now().timestamp()}".encode()).hexdigest()[:16]
    state["created_at"] = now_iso()
    state["input_hash"] = sha256_file(input_path)
    state["status"] = "computed"
    state["time_confidence"] = ((data.get("meta") or {}).get("time_confidence") or "exact")
    state["current_mode"] = mode
    state["artifacts"] = {
        "chart_json": os.path.join(outdir, "chart.json"),
        "chart_txt": os.path.join(outdir, "chart.txt"),
        "reader_payload": os.path.join(outdir, "reader_payload.md"),
    }
    notes = state.setdefault("notes", {})
    notes["user_questions"] = ((data.get("operator") or {}).get("user_questions") or [])
    notes["assumptions"] = ((data.get("operator") or {}).get("assumptions") or [])
    notes["warnings"] = []
    if state["time_confidence"] != "exact":
        notes["warnings"].append("Birth time is not exact; house-sensitive interpretation may shift.")
    return state


PLANET_ID_TO_NAME = {
    0: "Sun",
    1: "Moon",
    2: "Mars",
    3: "Mercury",
    4: "Jupiter",
    5: "Venus",
    6: "Saturn",
    7: "Rahu",
    8: "Ketu",
}


def _parse_dasa_datetime(raw: str) -> datetime | None:
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d %I:%M:%S %p", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    match = None
    try:
        import re

        match = re.match(r"^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2}:\d{2})(?:\s+(AM|PM))?$", text, flags=re.IGNORECASE)
    except Exception:
        match = None
    if match:
        date_part, time_part, meridiem = match.groups()
        try:
            hour = int(time_part.split(":", 1)[0])
        except ValueError:
            hour = -1
        if meridiem and hour > 12:
            try:
                return datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None
    return None


def build_current_dasha_lock(vimsottari: Any, *, as_of_date: str) -> dict[str, str] | None:
    if not isinstance(vimsottari, list) or len(vimsottari) < 2 or not isinstance(vimsottari[1], list):
        return None

    transitions: list[dict[str, Any]] = []
    for row in vimsottari[1]:
        if not isinstance(row, list) or len(row) < 3:
            continue
        maha_id, antara_id, raw_start = row[0], row[1], row[2]
        if not isinstance(maha_id, int) or not isinstance(antara_id, int):
            continue
        start_dt = _parse_dasa_datetime(str(raw_start))
        if start_dt is None:
            continue
        transitions.append(
            {
                "maha_id": maha_id,
                "antara_id": antara_id,
                "maha": PLANET_ID_TO_NAME.get(maha_id, str(maha_id)),
                "antara": PLANET_ID_TO_NAME.get(antara_id, str(antara_id)),
                "start_dt": start_dt,
            }
        )

    if not transitions:
        return None

    transitions.sort(key=lambda item: item["start_dt"])
    as_of_dt = datetime.strptime(as_of_date, "%Y-%m-%d")
    current_index = 0
    for idx, item in enumerate(transitions):
        if item["start_dt"] <= as_of_dt:
            current_index = idx
        else:
            break

    current = transitions[current_index]
    next_item = transitions[current_index + 1] if current_index + 1 < len(transitions) else None
    return {
        "as_of_date": as_of_date,
        "current_mahadasha": current["maha"],
        "current_antardasha": current["antara"],
        "current_window_start": current["start_dt"].strftime("%Y-%m-%d %H:%M:%S"),
        "current_window_end": next_item["start_dt"].strftime("%Y-%m-%d %H:%M:%S") if next_item else "",
        "next_antardasha": next_item["antara"] if next_item and next_item["maha"] == current["maha"] else "",
    }




def build_reader_payload(*, chart_txt_path: str, mode: str, raw: dict[str, Any], bundle: dict[str, Any]) -> str:
    operator = raw.get("operator") or {}
    meta = raw.get("meta") or {}
    facts = bundle.get("facts") or {}
    interaction_language, report_language = resolve_report_language(
        explicit_report_language=str(meta.get("report_language") or ""),
        explicit_interaction_language=str(meta.get("interaction_language") or ""),
        fallback_texts=[
            str(operator.get("user_question") or ""),
            str(operator.get("focus") or ""),
            str(raw.get("name") or ""),
            str((((raw.get("birth") or {}).get("location") or {}).get("name") or "")),
        ],
        fallback="zh-CN",
    )
    outdir = os.path.dirname(chart_txt_path)
    lines: list[str] = []
    lines.append("# Reader Payload (Ready to Send)")
    lines.append("")
    lines.append(f"MODE: {mode}")
    lines.append(f"TIME_CONFIDENCE: {meta.get('time_confidence', 'exact')}")
    lines.append(f"INTERACTION_LANGUAGE: {interaction_language}")
    lines.append(f"REPORT_LANGUAGE: {report_language}")
    lines.append(f"REPORT_AS_OF_DATE: {today_local_date()}")
    if operator.get("focus"):
        lines.append(f"FOCUS: {operator.get('focus')}")
    if operator.get("user_question"):
        lines.append(f"USER_QUESTION: {operator.get('user_question')}")
    lines.append("")
    if operator.get("user_questions"):
        lines.append("USER_QUESTIONS:")
        for q in operator.get("user_questions") or []:
            lines.append(f"- {q}")
        lines.append("")

    lines.append("## Instructions")
    lines.append(
        "1) Preferred path: run `python reader_runner.py --payload "
        f"{os.path.join(outdir, 'reader_payload.md')} --prompt prompts/reader_prompt.md --mode {mode} --out {os.path.join(outdir, 'reading')}`."
    )
    lines.append("2) Ground every claim in CHART_FACTS; no fabrication.")
    lines.append("3) Treat this file as pipeline input, not a manual copy-paste handoff.")
    lines.append("")
    lines.append("## Required Report Contract")
    lines.append("1) You must include a Divisional Charts section. For zh-CN, prefer `## 分盘总览`; for en-US, prefer `## Divisional Charts Snapshot`.")
    lines.append("2) You must include a Shadbala section. For zh-CN, prefer `## 行星力量（Shadbala）`; for en-US, prefer `## Shadbala / Planetary Strength`.")
    lines.append("3) The Divisional Charts section must name at least 8 available canonical charts and give one sentence of interpretation for each.")
    lines.append("4) The Shadbala section must explicitly say `Shadbala`, identify strongest and weakest planets, and explain how strength changes interpretation weight.")
    lines.append("5) You must explicitly mention `Yoga`. For zh-CN, if no strong named yoga is available from the current compute facts, write exactly `当前计算事实中没有足够强的已命名 Yoga 格局。`; for en-US, write exactly `No strong named Yoga is available in the current compute facts.`")
    lines.append("6) Output language must follow REPORT_LANGUAGE. If REPORT_LANGUAGE=zh-CN, write the report in Simplified Chinese and do not default to English prose.")
    lines.append("7) Avoid mixed-language prose. Canonical chart names such as `D9 Navamsa` may stay in Sanskrit/English, but explanatory sentences must follow REPORT_LANGUAGE.")
    lines.append("8) If either required section is missing, the output is invalid. If some charts are unavailable in compute facts, continue with the available charts only; do not mention unavailable charts in the final user-visible prose.")
    lines.append("")
    dasha_lock = build_current_dasha_lock(((bundle.get("dasa") or {}).get("vimsottari")), as_of_date=today_local_date())
    ephemeris_bundle = build_transit_ephemeris_bundle(
        as_of_date=today_local_date(),
        question_text=" ".join(
            part
            for part in [
                str(operator.get("focus") or ""),
                str(operator.get("user_question") or ""),
                " ".join(str(item) for item in (operator.get("user_questions") or [])),
            ]
            if part
        ),
        out_dir=Path(outdir) / "ephemeris_refs",
    )
    if dasha_lock:
        lines.append("## CURRENT_DASHA_LOCK")
        lines.append(f"AS_OF_DATE: {dasha_lock['as_of_date']}")
        lines.append(f"CURRENT_MAHADASHA: {dasha_lock['current_mahadasha']}")
        lines.append(f"CURRENT_ANTARDASHA: {dasha_lock['current_antardasha']}")
        lines.append(f"CURRENT_WINDOW_START: {dasha_lock['current_window_start']}")
        if dasha_lock["current_window_end"]:
            lines.append(f"CURRENT_WINDOW_END: {dasha_lock['current_window_end']}")
        if dasha_lock["next_antardasha"]:
            lines.append(f"NEXT_ANTARDASHA: {dasha_lock['next_antardasha']}")
        lines.append("")
    lines.append("## TRANSIT_EPHEMERIS_POLICY")
    lines.append("TRANSIT_REFERENCE_REQUIRED: true")
    lines.append("TRANSIT_RULE: You must use the supplied transit ephemeris PDF page images as the only authoritative source for transit astronomy.")
    lines.append("TRANSIT_RULE: Do not infer, estimate, backsolve, or invent transit planetary positions yourself.")
    lines.append("TRANSIT_RULE: If a specific transit date or planet movement is not visible in the supplied ephemeris references, explicitly say the current ephemeris reference set does not provide that detail.")
    lines.append("")
    lines.append("## TRANSIT_EPHEMERIS_REFERENCES")
    lines.append(f"STATUS: {ephemeris_bundle['status']}")
    lines.append(f"EPHEMERIS_DIR: {ephemeris_bundle['ephemeris_dir']}")
    lines.append("TARGET_DATES: " + ", ".join(ephemeris_bundle["target_dates"]))
    for target_date in ephemeris_bundle["missing_dates"]:
        lines.append(f"EPHEMERIS_MISSING_DATE: {target_date}")
    for reference in ephemeris_bundle["references"]:
        lines.append(
            "EPHEMERIS_VISUAL_REF: "
            f"date={reference['target_date']} | pdf={reference['pdf_path']} | page={reference['page_number']} | "
            f"image={reference['page_image']} | page_pdf={reference['page_pdf']}"
        )
        if reference["row_snippet"]:
            lines.append(f"EPHEMERIS_ROW_SNIPPET: {reference['row_snippet']}")
        if reference["context_excerpt"]:
            lines.append("EPHEMERIS_CONTEXT:")
            lines.append(reference["context_excerpt"])
    lines.append("")
    if facts.get("divisional_chart_inventory"):
        lines.extend(render_divisional_inventory_lines(facts["divisional_chart_inventory"]))
    if facts.get("shadbala_summary"):
        lines.extend(render_shadbala_summary_lines(facts["shadbala_summary"]))
    lines.append("## CHART_FACTS")
    with open(chart_txt_path, "r", encoding="utf-8") as f:
        lines.append(f.read().strip())
    lines.append("")
    lines.append("## END")
    return "\n".join(lines)

def main() -> None:
    ap = argparse.ArgumentParser(description="Replica-ready operator runner for PyJHora workflow")
    ap.add_argument("--input", required=True, help="Path to operator input JSON")
    ap.add_argument("--out", required=True, help="Output directory for chart artifacts")
    ap.add_argument("--mode", default="summary", choices=["summary", "volume_1", "volume_2", "volume_3", "follow_up"], help="Initial reader mode")
    ap.add_argument("--state", default=None, help="Optional explicit state output path")
    args = ap.parse_args()

    raw = read_json(args.input)
    errors = validate_input(raw)
    if errors:
        print("INPUT_VALIDATION_FAILED")
        for e in errors:
            print(f"- {e}")
        sys.exit(2)

    raw.setdefault("settings", {})
    merged_settings = {**DEFAULT_SETTINGS, **raw["settings"]}
    raw["settings"] = merged_settings

    tmp_merged_input = os.path.join(args.out, ".merged_input.json")
    ensure_outdir(args.out)
    write_json(tmp_merged_input, raw)

    try:
        bi, settings = load_input(tmp_merged_input)
        patches = apply_pyjhora_compat_patches(ayanamsa_mode=(settings.get("ayanamsa_mode") or "LAHIRI"))
        bundle = compute_all(bi, settings)
        bundle["runtime_patches"] = patches
        bundle["operator"] = {
            "mode": args.mode,
            "focus": (raw.get("operator") or {}).get("focus"),
            "user_question": (raw.get("operator") or {}).get("user_question"),
            "time_confidence": (raw.get("meta") or {}).get("time_confidence", "exact"),
        }

        chart_json_path = os.path.join(args.out, "chart.json")
        chart_txt_path = os.path.join(args.out, "chart.txt")
        reader_payload_path = os.path.join(args.out, "reader_payload.md")
        with open(chart_json_path, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
        with open(chart_txt_path, "w", encoding="utf-8") as f:
            f.write(render_prompt_text(bundle))
        with open(reader_payload_path, "w", encoding="utf-8") as f:
            f.write(build_reader_payload(chart_txt_path=chart_txt_path, mode=args.mode, raw=raw, bundle=bundle))

        template_path = os.path.join(os.path.dirname(__file__), "state", "reading_state.template.json")
        state_path = args.state or os.path.join(args.out, "reading_state.json")
        state = build_state(template_path, input_path=tmp_merged_input, outdir=args.out, mode=args.mode, data=raw)
        write_json(state_path, state)

        print("RUN_OK")
        print(f"chart_json={chart_json_path}")
        print(f"chart_txt={chart_txt_path}")
        print(f"state={state_path}")
        print(f"reader_payload={reader_payload_path}")
        print(f"reader_prompt=prompts/reader_prompt.md")
        print(f"next_mode={args.mode}")
    except Exception as e:
        state_path = args.state or os.path.join(args.out, "reading_state.json")
        write_json(
            state_path,
            {
                "reading_id": "",
                "created_at": now_iso(),
                "input_hash": sha256_file(tmp_merged_input) if os.path.exists(tmp_merged_input) else "",
                "status": "error",
                "time_confidence": ((raw.get("meta") or {}).get("time_confidence") or "exact"),
                "current_mode": args.mode,
                "completed_modes": [],
                "notes": {
                    "user_questions": ((raw.get("operator") or {}).get("user_questions") or []),
                    "assumptions": ((raw.get("operator") or {}).get("assumptions") or []),
                    "warnings": [str(e)],
                },
                "artifacts": {
                    "chart_json": os.path.join(args.out, "chart.json"),
                    "chart_txt": os.path.join(args.out, "chart.txt"),
                    "reader_payload": os.path.join(args.out, "reader_payload.md"),
                },
            },
        )
        print("RUN_FAILED")
        print(str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
