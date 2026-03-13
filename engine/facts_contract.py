from __future__ import annotations

import json
from typing import Any


PLANET_NAMES = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
SHADBALA_COMPONENT_KEYS = [
    "sthana_bala",
    "kaala_bala",
    "dig_bala",
    "cheshta_bala",
    "naisargika_bala",
    "drik_bala",
]

DIVISIONAL_CHART_SPECS: list[dict[str, Any]] = [
    {
        "canonical_id": "D1",
        "display_name": "Rasi",
        "source_key": "D1_rasi",
        "aliases": ["D1", "Rasi", "Rashi", "Natal Chart"],
        "one_line_meaning": "Main natal chart for the overall life pattern, temperament, and house structure.",
    },
    {
        "canonical_id": "D2",
        "display_name": "Hora",
        "source_key": "D2_hora",
        "aliases": ["D2", "Hora"],
        "one_line_meaning": "Wealth style, resource flow, and how the chart handles nourishment and assets.",
    },
    {
        "canonical_id": "D3",
        "display_name": "Drekkana",
        "source_key": "D3_drekkana",
        "aliases": ["D3", "Drekkana", "Dreshkana"],
        "one_line_meaning": "Courage, initiative, siblings, and how effort turns into visible action.",
    },
    {
        "canonical_id": "D4",
        "display_name": "Chaturthamsa",
        "source_key": "D4_chaturthamsa",
        "aliases": ["D4", "Chaturthamsa", "Chaturthamsha"],
        "one_line_meaning": "Home roots, inner security, property, and the emotional foundation under life choices.",
    },
    {
        "canonical_id": "D5",
        "display_name": "Panchamsa",
        "source_key": "D5_panchamsa",
        "aliases": ["D5", "Panchamsa", "Panchamsha"],
        "one_line_meaning": "Creative intelligence, authority style, and how personal radiance gets expressed.",
    },
    {
        "canonical_id": "D6",
        "display_name": "Shashthamsa",
        "source_key": "D6_shashthamsa",
        "aliases": ["D6", "Shashthamsa", "Shashtamsa", "Shashthamsha"],
        "one_line_meaning": "Obstacles, stress handling, health pressure, and the native's response to friction.",
    },
    {
        "canonical_id": "D7",
        "display_name": "Saptamsa",
        "source_key": "D7_saptamsa",
        "aliases": ["D7", "Saptamsa", "Saptamsha"],
        "one_line_meaning": "Legacy, children, mentoring, and how generative or nurturing energy multiplies.",
    },
    {
        "canonical_id": "D8",
        "display_name": "Ashtamsa",
        "source_key": "D8_ashtamsa",
        "aliases": ["D8", "Ashtamsa", "Ashtamsha"],
        "one_line_meaning": "Longevity stress, reversals, hidden pressure, and intense transformational thresholds.",
    },
    {
        "canonical_id": "D9",
        "display_name": "Navamsa",
        "source_key": "D9_navamsa",
        "aliases": ["D9", "Navamsa", "Navamsha"],
        "one_line_meaning": "Marriage dharma, mature soul path, and the deeper strength or dignity behind planets.",
    },
    {
        "canonical_id": "D10",
        "display_name": "Dasamsa",
        "source_key": "D10_dasamsa",
        "aliases": ["D10", "Dasamsa", "Dashamsa", "Dasamsha"],
        "one_line_meaning": "Career karma, public reputation, contribution, and the visible professional role.",
    },
    {
        "canonical_id": "D11",
        "display_name": "Rudramsa",
        "source_key": "D11_rudramsa",
        "aliases": ["D11", "Rudramsa", "Rudramsha"],
        "one_line_meaning": "Power under strain, ambition under pressure, and how disruption reshapes momentum.",
    },
    {
        "canonical_id": "D12",
        "display_name": "Dwadasamsa",
        "source_key": "D12_dwadasamsa",
        "aliases": ["D12", "Dwadasamsa", "Dvadashamsa", "Dwadasamsha"],
        "one_line_meaning": "Ancestral inheritance, parental patterns, and lineage-level themes in the chart.",
    },
    {
        "canonical_id": "D16",
        "display_name": "Shodasamsa",
        "source_key": "D16_shodasamsa",
        "aliases": ["D16", "Shodasamsa", "Shodashamsa", "Shodasamsha"],
        "one_line_meaning": "Comforts, vehicles, luxuries, and how refinement or enjoyment is sustained.",
    },
    {
        "canonical_id": "D20",
        "display_name": "Vimsamsa",
        "source_key": "D20_vimsamsa",
        "aliases": ["D20", "Vimsamsa", "Vimshamsa", "Vimsamsha"],
        "one_line_meaning": "Spiritual practice, devotion, and disciplined inner work.",
    },
    {
        "canonical_id": "D24",
        "display_name": "Chaturvimsamsa",
        "source_key": "D24_chaturvimsamsa",
        "aliases": ["D24", "Chaturvimsamsa", "Siddhamsa", "Chaturvimshamsa"],
        "one_line_meaning": "Learning style, formal study, scripture, and how knowledge becomes mastery.",
    },
    {
        "canonical_id": "D27",
        "display_name": "Bhamsa",
        "source_key": "D27_bhamsa",
        "aliases": ["D27", "Bhamsa", "Nakshatramsa", "Bhamsha"],
        "one_line_meaning": "Hidden strengths and vulnerabilities, stamina, and resilience under pressure.",
    },
    {
        "canonical_id": "D30",
        "display_name": "Trimsamsa",
        "source_key": "D30_trimsamsa",
        "aliases": ["D30", "Trimsamsa", "Trimshamsa", "Trimsamsha"],
        "one_line_meaning": "Misfortune patterns, karmic flaws, and what kind of disturbances require cleanup.",
    },
    {
        "canonical_id": "D60",
        "display_name": "Shastiamsa",
        "source_key": "D60_shashtyamsa",
        "aliases": ["D60", "Shastiamsa", "Shashtyamsa", "Shastiamsha"],
        "one_line_meaning": "Deep karmic residue, inherited causes, and the subtle background of destiny.",
    },
]


def _truncate_text(text: str, max_chars: int = 200) -> str:
    stripped = text.strip()
    if len(stripped) <= max_chars:
        return stripped
    return stripped[: max_chars - 3].rstrip() + "..."


def _evidence_snippet(source_value: Any) -> str:
    if source_value in (None, "", [], {}):
        return ""
    sample = source_value[:3] if isinstance(source_value, list) else source_value
    return _truncate_text(json.dumps(sample, ensure_ascii=False))


def _lookup_source_value(
    *,
    natal_positions: list[Any],
    divisional: dict[str, Any],
    source_key: str,
) -> Any:
    if source_key == "D1_rasi":
        return natal_positions
    return divisional.get(source_key)


def build_divisional_chart_inventory(natal_positions: list[Any], divisional: dict[str, Any]) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    for spec in DIVISIONAL_CHART_SPECS:
        source_value = _lookup_source_value(
            natal_positions=natal_positions,
            divisional=divisional,
            source_key=spec["source_key"],
        )
        inventory.append(
            {
                "canonical_id": spec["canonical_id"],
                "display_name": spec["display_name"],
                "source_key": spec["source_key"],
                "aliases": list(spec["aliases"]),
                "source_present": bool(source_value),
                "one_line_meaning": spec["one_line_meaning"],
                "evidence_snippet": _evidence_snippet(source_value),
            }
        )
    return inventory


def build_shadbala_summary(shadbala: Any, *, ishtaphala: list[float] | None = None) -> dict[str, Any]:
    if not isinstance(shadbala, list) or len(shadbala) < 9:
        return {
            "available": False,
            "raw_excerpt": _truncate_text(json.dumps(shadbala, ensure_ascii=False)) if shadbala is not None else "",
            "per_planet": [],
            "strongest_planets": [],
            "weakest_planets": [],
            "one_paragraph_summary": "Shadbala data is not available in a structured format for this run.",
        }

    component_rows = {
        key: [round(float(v), 2) for v in shadbala[idx]]
        for idx, key in enumerate(SHADBALA_COMPONENT_KEYS)
    }
    total_virupa = [round(float(v), 2) for v in shadbala[6]]
    total_rupa = [round(float(v), 2) for v in shadbala[7]]
    strength_ratio = [round(float(v), 2) for v in shadbala[8]]

    per_planet: list[dict[str, Any]] = []
    for index, planet_name in enumerate(PLANET_NAMES):
        entry = {
            "planet": planet_name,
            "total_virupa": total_virupa[index],
            "total_rupa": total_rupa[index],
            "strength_ratio": strength_ratio[index],
            "strength_percent": round(strength_ratio[index] * 100, 2),
        }
        for key, values in component_rows.items():
            entry[key] = values[index]
        if ishtaphala and len(ishtaphala) > index:
            entry["ishtaphala"] = round(float(ishtaphala[index]), 2)
        per_planet.append(entry)

    strongest = sorted(per_planet, key=lambda item: item["total_rupa"], reverse=True)[:3]
    weakest = sorted(per_planet, key=lambda item: item["total_rupa"])[:3]
    strongest_names = [item["planet"] for item in strongest]
    weakest_names = [item["planet"] for item in weakest]
    summary_text = (
        f"Shadbala ranks {', '.join(strongest_names)} as the strongest planets and "
        f"{', '.join(weakest_names)} as the weakest planets in this chart. "
        "Use these strength scores to weight interpretation: stronger planets deserve more interpretive emphasis, "
        "while weaker planets need more caution, support, or remediation in the final reading."
    )

    return {
        "available": True,
        "per_planet": per_planet,
        "strongest_planets": strongest_names,
        "weakest_planets": weakest_names,
        "one_paragraph_summary": summary_text,
    }


def build_facts_bundle(
    *,
    natal_positions: list[Any],
    divisional: dict[str, Any],
    shadbala: Any,
    ishtaphala: list[float] | None = None,
) -> dict[str, Any]:
    return {
        "divisional_chart_inventory": build_divisional_chart_inventory(natal_positions, divisional),
        "shadbala_summary": build_shadbala_summary(shadbala, ishtaphala=ishtaphala),
    }


def render_divisional_inventory_lines(inventory: list[dict[str, Any]]) -> list[str]:
    lines = ["## Canonical Divisional Chart Inventory", ""]
    available = [item for item in inventory if item["source_present"]]
    unavailable = [item for item in inventory if not item["source_present"]]
    lines.append(
        "Available charts include: "
        + ", ".join(f"{item['canonical_id']} {item['display_name']}" for item in available)
    )
    if unavailable:
        lines.append(
            "Unavailable in this compute run: "
            + ", ".join(f"{item['canonical_id']} {item['display_name']}" for item in unavailable)
        )
    lines.append("")
    for item in inventory:
        lines.append(
            f"- {item['canonical_id']} {item['display_name']} | source_present={str(item['source_present']).lower()} | "
            f"meaning: {item['one_line_meaning']}"
        )
        if item["evidence_snippet"]:
            lines.append(f"  evidence: {item['evidence_snippet']}")
    lines.append("")
    return lines


def render_shadbala_summary_lines(summary: dict[str, Any]) -> list[str]:
    lines = ["## Shadbala Summary", ""]
    lines.append(summary.get("one_paragraph_summary", ""))
    lines.append("")
    if not summary.get("available"):
        if summary.get("raw_excerpt"):
            lines.append(f"Raw excerpt: {summary['raw_excerpt']}")
        lines.append("")
        return lines

    lines.append("Strongest planets: " + ", ".join(summary.get("strongest_planets", [])))
    lines.append("Weakest planets: " + ", ".join(summary.get("weakest_planets", [])))
    lines.append("")
    for entry in summary.get("per_planet", []):
        line = (
            f"- {entry['planet']}: {entry['total_rupa']} rupa, {entry['strength_percent']}% of required strength, "
            f"sthana={entry['sthana_bala']}, kaala={entry['kaala_bala']}, dig={entry['dig_bala']}, "
            f"cheshta={entry['cheshta_bala']}, naisargika={entry['naisargika_bala']}, drik={entry['drik_bala']}"
        )
        if "ishtaphala" in entry:
            line += f", ishtaphala={entry['ishtaphala']}"
        lines.append(line)
    lines.append("")
    return lines
