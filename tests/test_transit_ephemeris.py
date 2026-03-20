from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import run_operator
from reader_runner import build_gemini_user_message_content, extract_ephemeris_visual_refs
from transit_ephemeris import pick_catalog_entry_for_year, select_ephemeris_target_dates


def test_select_ephemeris_target_dates_includes_as_of_and_next_three_years() -> None:
    targets = select_ephemeris_target_dates(as_of_date="2026-03-18", question_text="未来三年趋势")
    assert targets == ["2026-03-18", "2027-03-18", "2028-03-18", "2029-03-18"]


def test_pick_catalog_entry_for_year_matches_filename_range() -> None:
    catalog = [
        {"start_year": 2025, "end_year": 2029, "path": Path("/tmp/2025_2029.pdf")},
        {"start_year": 2030, "end_year": 2034, "path": Path("/tmp/2030_2034.pdf")},
    ]
    entry = pick_catalog_entry_for_year(catalog, 2028)
    assert entry is not None
    assert entry["path"].name == "2025_2029.pdf"
    assert pick_catalog_entry_for_year(catalog, 2040) is None


def test_extract_ephemeris_visual_refs_parses_payload_lines() -> None:
    payload = """
EPHEMERIS_VISUAL_REF: date=2026-03-18 | pdf=/tmp/2025_2029.pdf | page=17 | image=/tmp/2026-03-18.jpg | page_pdf=/tmp/2026-03-18.pdf
EPHEMERIS_VISUAL_REF: date=2027-03-18 | pdf=/tmp/2025_2029.pdf | page=30 | image=/tmp/2027-03-18.jpg | page_pdf=/tmp/2027-03-18.pdf
"""
    refs = extract_ephemeris_visual_refs(payload)
    assert len(refs) == 2
    assert refs[0]["date"] == "2026-03-18"
    assert refs[1]["page"] == "30"


def test_build_gemini_user_message_content_attaches_ephemeris_images(tmp_path: Path) -> None:
    image_path = tmp_path / "ephemeris.jpg"
    Image.new("RGB", (16, 16), color="white").save(image_path, quality=80)
    payload = (
        "EPHEMERIS_VISUAL_REF: date=2026-03-18 | pdf=/tmp/2025_2029.pdf | "
        f"page=17 | image={image_path} | page_pdf=/tmp/2026-03-18.pdf\n"
    )
    content = build_gemini_user_message_content("payload text", payload)
    assert isinstance(content, list)
    assert content[0]["type"] == "text"
    assert any(item["type"] == "image_url" for item in content)


def test_build_reader_payload_includes_transit_ephemeris_section(tmp_path: Path, monkeypatch) -> None:
    chart_txt = tmp_path / "chart.txt"
    chart_txt.write_text("chart facts", encoding="utf-8")

    monkeypatch.setattr(run_operator, "today_local_date", lambda: "2026-03-18")
    monkeypatch.setattr(
        run_operator,
        "build_transit_ephemeris_bundle",
        lambda **_: {
            "status": "available",
            "ephemeris_dir": "/tmp/ephemeris",
            "target_dates": ["2026-03-18"],
            "missing_dates": [],
            "references": [
                {
                    "target_date": "2026-03-18",
                    "pdf_path": "/tmp/2025_2029.pdf",
                    "page_number": 17,
                    "page_image": "/tmp/2026-03-18.jpg",
                    "page_pdf": "/tmp/2026-03-18.pdf",
                    "row_snippet": "18-03-26 ...",
                    "context_excerpt": "17-03-26 ...\n18-03-26 ...\n19-03-26 ...",
                }
            ],
        },
    )

    payload = run_operator.build_reader_payload(
        chart_txt_path=str(chart_txt),
        mode="summary",
        raw={
            "meta": {"report_language": "zh-CN", "interaction_language": "zh-CN"},
            "operator": {"focus": "future-trend", "user_question": "未来三年趋势", "user_questions": []},
        },
        bundle={"dasa": {"vimsottari": [[], []]}, "facts": {}, "strength": {}},
    )

    assert "## TRANSIT_EPHEMERIS_POLICY" in payload
    assert "TRANSIT_REFERENCE_REQUIRED: true" in payload
    assert "EPHEMERIS_VISUAL_REF: date=2026-03-18" in payload
