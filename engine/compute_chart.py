from __future__ import annotations

import argparse
import json
import os
from typing import Any

from .pyjhora_runtime import apply_pyjhora_compat_patches, ensure_outdir, load_input
from .compute import compute_all
from .facts_contract import render_divisional_inventory_lines, render_shadbala_summary_lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Path to input JSON")
    ap.add_argument("--out", required=True, help="Output directory")
    args = ap.parse_args()

    bi, settings = load_input(args.input)

    patches = apply_pyjhora_compat_patches(ayanamsa_mode=(settings.get("ayanamsa_mode") or "LAHIRI"))
    bundle = compute_all(bi, settings)
    bundle["runtime_patches"] = patches

    outdir = ensure_outdir(args.out)

    json_path = os.path.join(outdir, "chart.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)

    # Prompt-ready text: keep it compact but complete in raw facts.
    # The long 30k+ prose is produced by the reader agent using your internal prompt.
    txt_path = os.path.join(outdir, "chart.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(render_prompt_text(bundle))

    print(f"Wrote: {json_path}")
    print(f"Wrote: {txt_path}")


def render_prompt_text(bundle: dict[str, Any]) -> str:
    inp = bundle["input"]
    meta = bundle["meta"]
    facts = bundle.get("facts") or {}

    lines: list[str] = []
    lines.append("# PyJHora Computation Output (Prompt Feed)")
    lines.append("")
    lines.append(f"Name: {inp.get('name')}")
    lines.append(f"Birth: {inp['birth']['date']} {inp['birth']['time']}")
    p = inp["place"]
    lines.append(f"Place: {p['name']} (lat={p['lat']}, lon={p['lon']}, tz={p['tz']})")
    lines.append(f"JD: {inp['jd']}")
    lines.append("")
    lines.append("Settings:")
    lines.append(f"- Ayanamsa: {meta['ayanamsa_mode']}")
    lines.append(f"- True Nodes: {meta['use_true_nodes']}")
    lines.append(f"- Western planets: {meta['include_western_planets']}")
    lines.append("")

    lines.append("## Natal Chart (D1 / Rasi) - raw positions")
    lines.append(json.dumps(bundle["natal"]["rasi_positions"], ensure_ascii=False))
    lines.append("")

    lines.append("## Birth Nakshatra (raw)")
    lines.append(json.dumps(bundle["natal"]["nakshatra"], ensure_ascii=False))
    lines.append("")

    lines.append("## Divisional Charts (raw positions)")
    for key, val in bundle["divisional"].items():
        lines.append(f"### {key}")
        lines.append(json.dumps(val, ensure_ascii=False))
        lines.append("")

    if facts.get("divisional_chart_inventory"):
        lines.extend(render_divisional_inventory_lines(facts["divisional_chart_inventory"]))

    lines.append("## Vimshottari Dasa (raw)")
    lines.append(json.dumps(bundle["dasa"]["vimsottari"], ensure_ascii=False))
    lines.append("")

    lines.append("## Shadbala (raw / best-effort)")
    lines.append(json.dumps(bundle["strength"]["shadbala"], ensure_ascii=False))
    lines.append("")
    if bundle["strength"].get("ishtaphala") is not None:
        lines.append("## Ishtaphala (raw / best-effort)")
        lines.append(json.dumps(bundle["strength"]["ishtaphala"], ensure_ascii=False))
        lines.append("")
    if facts.get("shadbala_summary"):
        lines.extend(render_shadbala_summary_lines(facts["shadbala_summary"]))

    lines.append("---")
    lines.append("Instruction to reader model: Use this factual dataset as ground truth. Generate long-form multi-part analysis per the internal prompt. Do NOT invent planet positions.")

    return "\n".join(lines)


if __name__ == "__main__":
    main()
