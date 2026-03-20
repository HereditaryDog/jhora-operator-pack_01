from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engine.facts_contract import render_divisional_inventory_lines


def test_render_divisional_inventory_lines_omits_unavailable_entries_from_prompt_feed() -> None:
    lines = render_divisional_inventory_lines(
        [
            {
                "canonical_id": "D9",
                "display_name": "Navamsa",
                "source_present": True,
                "one_line_meaning": "Marriage dharma chart.",
                "evidence_snippet": "[['L', [3, 2.9]]]",
            },
            {
                "canonical_id": "D20",
                "display_name": "Vimsamsa",
                "source_present": False,
                "one_line_meaning": "Spiritual chart.",
                "evidence_snippet": "",
            },
        ]
    )

    joined = "\n".join(lines)
    assert "Available charts include" not in joined
    assert "Unavailable in this compute run" not in joined
    assert "D20 Vimsamsa | source_present=false" not in joined
