from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from quality_gate import evaluate_quality_gate


def write_gate_fixture(out_dir: Path, reading_dir: Path, report_text: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    reading_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "chart.json").write_text(
        json.dumps(
            {
                "facts": {
                    "divisional_chart_inventory": [
                        {
                            "canonical_id": "D1",
                            "display_name": "Rasi",
                            "aliases": ["D1", "Rasi", "Rashi", "Natal Chart"],
                            "source_present": True,
                            "one_line_meaning": "Main natal chart.",
                            "evidence_snippet": "[['L', [5, 20.3]]]",
                        },
                        {
                            "canonical_id": "D2",
                            "display_name": "Hora",
                            "aliases": ["D2", "Hora"],
                            "source_present": True,
                            "one_line_meaning": "Wealth chart.",
                            "evidence_snippet": "[['L', [4, 10.6]]]",
                        },
                        {
                            "canonical_id": "D3",
                            "display_name": "Drekkana",
                            "aliases": ["D3", "Drekkana", "Dreshkana"],
                            "source_present": True,
                            "one_line_meaning": "Effort chart.",
                            "evidence_snippet": "[['L', [1, 0.9]]]",
                        },
                        {
                            "canonical_id": "D4",
                            "display_name": "Chaturthamsa",
                            "aliases": ["D4", "Chaturthamsa", "Chaturthamsha"],
                            "source_present": True,
                            "one_line_meaning": "Home chart.",
                            "evidence_snippet": "[['L', [11, 21.3]]]",
                        },
                        {
                            "canonical_id": "D7",
                            "display_name": "Saptamsa",
                            "aliases": ["D7", "Saptamsa", "Saptamsha"],
                            "source_present": True,
                            "one_line_meaning": "Legacy chart.",
                            "evidence_snippet": "[['L', [3, 22.2]]]",
                        },
                        {
                            "canonical_id": "D9",
                            "display_name": "Navamsa",
                            "aliases": ["D9", "Navamsa", "Navamsha"],
                            "source_present": True,
                            "one_line_meaning": "Marriage dharma chart.",
                            "evidence_snippet": "[['L', [3, 2.9]]]",
                        },
                        {
                            "canonical_id": "D10",
                            "display_name": "Dasamsa",
                            "aliases": ["D10", "Dasamsa", "Dashamsa", "Dasamsha"],
                            "source_present": True,
                            "one_line_meaning": "Career chart.",
                            "evidence_snippet": "[['L', [7, 23.2]]]",
                        },
                        {
                            "canonical_id": "D12",
                            "display_name": "Dwadasamsa",
                            "aliases": ["D12", "Dwadasamsa", "Dvadashamsa", "Dwadasamsha"],
                            "source_present": True,
                            "one_line_meaning": "Ancestral chart.",
                            "evidence_snippet": "[['L', [4, 3.1]]]",
                        },
                        {
                            "canonical_id": "D16",
                            "display_name": "Shodasamsa",
                            "aliases": ["D16", "Shodasamsa", "Shodashamsa", "Shodasamsha"],
                            "source_present": True,
                            "one_line_meaning": "Comfort chart.",
                            "evidence_snippet": "[['L', [5, 9.2]]]",
                        },
                        {
                            "canonical_id": "D20",
                            "display_name": "Vimsamsa",
                            "aliases": ["D20", "Vimsamsa", "Vimshamsa"],
                            "source_present": False,
                            "one_line_meaning": "Spiritual chart.",
                            "evidence_snippet": "",
                        },
                    ],
                    "shadbala_summary": {
                        "available": True,
                        "strongest_planets": ["Jupiter", "Mars"],
                        "weakest_planets": ["Sun", "Saturn"],
                        "one_paragraph_summary": "Shadbala shows Jupiter and Mars strongest, Sun and Saturn weakest. Strength changes interpretation weight.",
                    },
                }
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "reader_payload.md").write_text(
        "reader payload present with enough content to satisfy the non-empty artifact threshold\n"
        "and prove the contract is available to the reader.\n",
        encoding="utf-8",
    )
    (reading_dir / "reading_summary.md").write_text(report_text, encoding="utf-8")


def test_quality_gate_passes_with_divisional_and_shadbala_sections(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """## Divisional Charts Snapshot
D1 Rasi covers the overall natal pattern, and here it shows a Virgo-style analytical baseline.
D2 Hora focuses on wealth flow, and here it highlights careful resource handling.
D3 Drekkana shows effort and courage, and here it emphasizes strategic action.
D4 Chaturthamsa tracks home and foundations, and here it points to a serious inner base.
D7 Saptamsa reflects legacy and generative energy, and here it favors patient mentoring.
D9 Navamsa governs marriage dharma, and here it strengthens mature commitment themes.
D10 Dasamsa covers career expression, and here it supports visible responsibility.
D12 Dwadasamsa shows ancestral patterning, and here it keeps family inheritance themes active.
D16 Shodasamsa covers comforts and refinement, and here it suggests selective taste.

## Shadbala / Planetary Strength
Shadbala places Jupiter and Mars as the strongest planets, while Sun and Saturn are the weakest in this chart.
These planetary strength rankings change interpretation weight by giving Jupiter and Mars more emphasis, while weaker planets need more caution and support.

## Yoga
Raja yoga themes remain relevant.

## Dasha Timing
Current dasha timing favors disciplined growth.

## Practical Remedies
Daily routine and journaling are practical remedies here.

## Chara Karaka
Chara Karaka dynamics help clarify role and attachment patterns.
""",
    )

    result = evaluate_quality_gate(out_dir, reading_dir)

    assert result["checks"][2]["ok"] is True
    assert result["checks"][4]["ok"] is True
    assert result["passed"] == result["total"]


def test_quality_gate_supports_alias_mixed_divisional_names(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """## Divisional Charts Snapshot
The Rasi baseline is practical and detail-sensitive.
D2 shows cautious resource management.
In the D3 chart, effort gets routed into useful work.
Chaturthamsa keeps the home narrative serious and intentional.
Saptamsa makes long-term legacy a live theme.
Navamsa shows maturity in relationship commitments.
D10 points to Dasamsa career visibility and public competence.
Dwadasamsa keeps ancestral themes active.
Shodasamsa adds refinement and selectivity.

## Shadbala / Planetary Strength
Shadbala shows the strongest planets are Jupiter and Mars, and the weakest planets are Sun and Saturn.
That sixfold strength pattern changes interpretation weight by telling us which planets deserve the strongest emphasis.
""",
    )

    result = evaluate_quality_gate(out_dir, reading_dir)

    assert {"D1", "D2", "D3", "D4", "D7", "D9", "D10", "D12", "D16"}.issubset(set(result["divisional"]["hit_ids"]))
    assert result["checks"][2]["ok"] is True


def test_quality_gate_regression_no_false_zero_divisional_hits(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """## Divisional Charts Snapshot
D1 Rasi sets the tone.
D2 Hora adds wealth context.
D3 Drekkana adds action context.
D4 Chaturthamsa adds home context.
D7 Saptamsa adds legacy context.
D9 Navamsa adds dharma context.
D10 Dasamsa adds career context.
D12 Dwadasamsa adds ancestral context.

## Shadbala / Planetary Strength
Shadbala names Jupiter strongest and Sun weakest.
Strength changes interpretation weight by deciding which planets dominate the final reading.
""",
    )

    result = evaluate_quality_gate(out_dir, reading_dir)

    assert len(result["divisional"]["hit_ids"]) >= 8
    assert result["divisional"]["hit_ids"] != []


def test_quality_gate_accepts_interpretation_weight_alias_phrasing(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """## Divisional Charts Snapshot
D1 Rasi sets the tone.
D2 Hora adds wealth context.
D3 Drekkana adds action context.
D4 Chaturthamsa adds home context.
D7 Saptamsa adds legacy context.
D9 Navamsa adds dharma context.
D10 Dasamsa adds career context.
D12 Dwadasamsa adds ancestral context.
D16 Shodasamsa adds comfort context.

## Shadbala / Planetary Strength
Shadbala shows Jupiter and Mars as the strongest planets, while Sun and Saturn are the weakest.
This hierarchy of strength significantly alters how we interpret your chart, so stronger planets deserve more emphasis and weaker planets need more support.

## Yoga
Raja yoga themes remain relevant.

## Dasha Timing
Current dasha timing favors disciplined growth.

## Practical Remedies
Daily routine and journaling are practical remedies here.

## Chara Karaka
Chara Karaka dynamics help clarify role and attachment patterns.
""",
    )

    result = evaluate_quality_gate(out_dir, reading_dir)

    assert result["checks"][4]["ok"] is True
    assert any("alters how we interpret" in line.lower() for line in result["shadbala"]["weight_lines"])
