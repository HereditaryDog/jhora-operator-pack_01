from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from quality_gate import evaluate_quality_gate


def write_gate_fixture(
    out_dir: Path,
    reading_dir: Path,
    report_text: str,
    report_language: str = "en-US",
    *,
    extra_readings: dict[str, str] | None = None,
    request_priority: str = "完整分析",
) -> None:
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
        f"REPORT_LANGUAGE: {report_language}\n"
        "EPHEMERIS_VISUAL_REF: date=2026-03-18 | pdf=/tmp/2025_2029.pdf | page=17 | image=/tmp/2026-03-18.jpg | page_pdf=/tmp/2026-03-18.pdf\n"
        "reader payload present with enough content to satisfy the non-empty artifact threshold\n"
        "and prove the contract is available to the reader.\n",
        encoding="utf-8",
    )
    (out_dir / ".merged_input.json").write_text(
        json.dumps({"meta": {"report_language": report_language, "interaction_language": report_language}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "request_context.json").write_text(
        json.dumps(
            {
                "request_id": "req_test_quality_gate",
                "name": "测试用户",
                "gender": "女" if report_language == "zh-CN" else "F",
                "birth_date": "1996-04-01",
                "birth_time": "19:00:00",
                "timezone": 8.0,
                "location_name": "南京",
                "created_at": "2026-03-19T13:40:24+08:00",
                "report_language": report_language,
                "question": "请按完整分析标准输出全部卷宗，覆盖事业、关系、财富、阶段运势。",
                "requested_priority": request_priority,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "pipeline_input.json").write_text(
        json.dumps(
            {
                "name": "测试用户",
                "gender": "女" if report_language == "zh-CN" else "F",
                "birth": {
                    "date": "1996-04-01",
                    "time": "19:00:00",
                    "timezone": 8.0,
                    "location": {"name": "南京", "lat": 32.06, "lon": 118.79},
                },
                "meta": {"report_language": report_language, "interaction_language": report_language},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (reading_dir / "reading_summary.md").write_text(report_text, encoding="utf-8")
    for mode, text in (extra_readings or {}).items():
        (reading_dir / f"reading_{mode}.md").write_text(text, encoding="utf-8")


def check_map(result: dict) -> dict[str, dict]:
    return {item["name"]: item for item in result["checks"]}


def structured_data_pairs(repeats: int = 8, language: str = "zh-CN") -> str:
    blocks = []
    for index in range(repeats):
        if language == "en-US":
            blocks.append(
                f"- **Data**: Sun (Sun): Gemini {18 + index % 10}.20 degrees, placed in house {(index % 12) + 1}.\n"
                f"- **Analysis**: because Sun is placed in house {(index % 12) + 1}, so that house becomes a primary area of manifestation.\n"
            )
        else:
            blocks.append(
                f"- **数据**：太阳 (Sun)：双子座 {18 + index % 10}.20度，落入第{(index % 12) + 1}宫。\n"
                f"- **分析**：因为太阳落入第{(index % 12) + 1}宫，所以这一宫位主题会成为命主的现实显化重点。\n"
            )
    return "\n".join(blocks)


def test_quality_gate_passes_with_divisional_and_shadbala_sections(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    long_en = "Detailed astrology prose expands the report body and keeps the effective length comfortably above the minimum threshold for the final report. " * 260
    structure = structured_data_pairs(language="en-US")
    write_gate_fixture(
        out_dir,
        reading_dir,
        f"""# Opening Thesis

Opening body. {long_en}
""",
        report_language="en-US",
        extra_readings={
            "volume_1": """# Volume One

## Divisional Charts Snapshot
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
You are currently in Ketu dasha.

## Practical Remedies
Daily routine and journaling are practical remedies here.

## Chara Karaka
Chara Karaka dynamics help clarify role and attachment patterns.
"""
            + structure
            + long_en,
            "volume_2": "# Volume Two\n\n" + structure + "\nSecond volume body.\n" + long_en,
            "volume_3": "# Volume Three\n\n" + structure + "\nThird volume body.\n" + long_en,
            "volume_4": "# Volume Four\n\nFourth volume body.\n" + long_en,
            "volume_5": "# Volume Five\n\nFifth volume body.\n" + long_en,
            "volume_6": "# Volume Six\n\nSixth volume body.\n" + long_en,
            "volume_7": "# Volume Seven\n\nSeventh volume body.\n" + long_en,
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["matches report language en-US"]["ok"] is True
    assert checks["divisional charts coverage >= 8/9"]["ok"] is True
    assert checks["mentions Shadbala"]["ok"] is True
    assert checks["effective body length meets minimum"]["ok"] is True
    assert result["release_ok"] is True
    assert result["blocking_failures"] == []


def test_quality_gate_supports_alias_mixed_divisional_names(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    structure = structured_data_pairs(language="en-US")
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
"""
        + structure,
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert {"D1", "D2", "D3", "D4", "D7", "D9", "D10", "D12", "D16"}.issubset(set(result["divisional"]["hit_ids"]))
    assert checks["divisional charts coverage >= 8/9"]["ok"] is True


def test_quality_gate_regression_no_false_zero_divisional_hits(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    structure = structured_data_pairs(language="en-US")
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
"""
        + structure,
    )

    result = evaluate_quality_gate(out_dir, reading_dir)

    assert len(result["divisional"]["hit_ids"]) >= 8
    assert result["divisional"]["hit_ids"] != []


def test_quality_gate_accepts_interpretation_weight_alias_phrasing(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    structure = structured_data_pairs(language="en-US")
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
"""
        + structure,
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["mentions Shadbala"]["ok"] is True
    assert any("alters how we interpret" in line.lower() for line in result["shadbala"]["weight_lines"])


def test_quality_gate_fails_when_report_language_is_zh_but_body_is_mostly_english(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """## Divisional Charts Snapshot
This chart shows a highly analytical personality with visible career ambition and a deep emotional life.
D1 Rasi sets the tone for the whole life pattern and emphasizes order, logic, and service.
D2 Hora highlights wealth strategy and security needs in a very practical way.
D3 Drekkana shows disciplined effort and constructive courage in difficult periods.
D4 Chaturthamsa reveals a private life that needs structure and emotional clarity.
D7 Saptamsa indicates patient mentoring and a protective legacy instinct.
D9 Navamsa deepens the marriage and soul-path narrative through emotional maturity.
D10 Dasamsa emphasizes public competence, career karma, and visible responsibility.
D12 Dwadasamsa keeps ancestral influence active in family themes.
D16 Shodasamsa points to comfort, taste, and refined environmental preferences.

## Shadbala / Planetary Strength
Shadbala makes Jupiter and Mars the strongest planets while Sun and Saturn remain the weakest.
This hierarchy changes interpretation weight because stronger planets deserve more emphasis while weaker planets need support.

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
    (out_dir / ".merged_input.json").write_text(
        json.dumps({"meta": {"report_language": "zh-CN", "interaction_language": "zh-CN"}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert result["language"]["expected_report_language"] == "zh-CN"
    assert result["language"]["ok"] is False
    assert checks["matches report language zh-CN"]["ok"] is False


def test_quality_gate_fails_on_placeholder_and_repeated_headings_and_short_length(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

简短总序。
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": """# 卷一：本命架构与灵魂蓝图

卷一正文很短。

后续卷宗正在继续生成中……

# 卷一：本命架构与灵魂蓝图

重复卷一。
"""
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["major headings appear once and in final form"]["ok"] is False
    assert checks["effective body length meets minimum"]["ok"] is False
    assert result["release_ok"] is False


def test_quality_gate_allows_release_when_only_advisory_length_check_fails(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    long_zh_1 = "这段正文负责展开整体判断、现实处境与接下来该怎么安排，保持语言连贯，也尽量贴近真实生活。"
    long_zh_2 = "这一卷继续把情绪节奏、行动方式与资源安排讲清楚，不用堆砌术语，但会把逻辑交代完整。"
    long_zh_3 = "这里会把未来阶段的重点拆开讲，让人能看懂接下来几年哪些月份更适合推进，哪些阶段适合收一收。"
    long_zh_4 = "关系部分会把靠近、确认、磨合与承诺分开说，避免只给空泛判断，也避免用一条句子反复重复。"
    long_zh_5 = "事业与财富部分强调节奏、协作和资源位，而不是只讲抽象的好运或坏运，尽量落到能执行的动作上。"
    long_zh_6 = "家庭与健康部分关注秩序、恢复和长期稳定，让整份解读不是只追求热闹结论，而是能真的拿来用。"
    long_zh_7 = "最后一卷把未来三年的路线整理成更清楚的推进图，让使用者知道应该按什么顺序推进、何时判断结果。"
    data_flow = """- **数据**：太阳 (Sun)：双子座 18.20度，落入第11宫。
- **分析**：因为太阳落入第11宫，所以现实中的表达会天然带着群体影响力。
- **数据**：月亮 (Moon)：巨蟹座 17.95度，落入第12宫。
- **分析**：因为月亮落入第12宫，所以安全感和独处空间紧密相关。
- **数据**：火星 (Mars)：狮子座 08.10度，落入第2宫。
- **分析**：因为火星落入第2宫，所以资源调度和说话方式会更直接。
- **数据**：水星 (Mercury)：处女座 12.40度，落入第3宫。
- **分析**：因为水星落入第3宫，所以沟通与学习能力会成为主要优势。
- **数据**：木星 (Jupiter)：射手座 09.55度，落入第5宫。
- **分析**：因为木星落入第5宫，所以创造力和判断力会被明显放大。
- **数据**：土星 (Saturn)：金牛座 14.05度，落入第8宫。
- **分析**：因为土星落入第8宫，所以人生重要转折往往需要更长的耐心去消化。
"""
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

这份解读会先给出全局判断，再进入各卷细节。
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": f"""# 卷一：本命架构与灵魂蓝图

## 分盘总览
D1、D2、D3、D4、D7、D9、D10、D12、D16 都会在本卷和后续章节中被引用。

## 行星力量（Shadbala）
Shadbala 显示 Jupiter 与 Mars 最强，Sun 与 Saturn 最弱，这会直接改变整份解读的权重分配。

## Yoga
关键格局会在本卷继续展开。

## Dasha Timing
当前处于 Moon 大运，2026-04-01 到 2026-08-01 是第一个明确节点。
Moon 大运在 2026-09-01 到 2026-12-01 更适合做关系确认。
Moon 大运在 2027-03-01 到 2027-06-01 适合把合作与资源重新排布。
Moon 大运在 2027-08-01 到 2027-11-01 要把节奏放慢，先稳住基础。
Moon 大运在 2028-02-01 到 2028-05-01 适合推进一次更明确的方向切换。

## Relationship Timing
适合相遇的窗口会落在 2026-06-01 至 2026-09-01，婚姻推进更适合 2027-05-01 之后。
伴侣关系的第二个时间窗口会落在 2027-10-01 到 2028-02-01，更适合谈长期承诺。

## Practical Remedies
建议以规律作息、情绪记录和节奏管理作为核心调整动作。

## Chara Karaka
Chara Karaka 会辅助理解角色与关系投射。

{data_flow}
{long_zh_1 * 8}
""",
            "volume_2": f"# 卷二：核心能量枢纽\n\n{long_zh_2 * 5}",
            "volume_3": f"# 卷三：事业、财富、关系与时运推演\n\n- **数据**：当前大运：Moon（月亮）大运，窗口落在 2026-04-01 到 2026-08-01。\n- **分析**：因为当前大运由月亮主导，所以未来三年的关系与安全感会同步放大。\n{long_zh_3 * 4}",
            "volume_4": f"# 卷四：关系与亲密节奏\n\n{long_zh_4 * 4}",
            "volume_5": f"# 卷五：事业、财富与资源配置\n\n{long_zh_5 * 4}",
            "volume_6": f"# 卷六：家庭、健康与内在秩序\n\n{long_zh_6 * 4}",
            "volume_7": f"# 卷七：未来三年路线图\n\n{long_zh_7 * 4}",
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["effective body length meets minimum"]["ok"] is False
    assert result["release_ok"] is True
    assert "effective body length meets minimum" in result["advisory_failures"]


def test_quality_gate_fails_when_cover_block_missing(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

简短总序。
""",
        report_language="zh-CN",
    )
    (out_dir / "request_context.json").unlink()
    (out_dir / "pipeline_input.json").unlink()

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["final report cover block is present and complete"]["ok"] is False


def test_quality_gate_fails_when_priority_conflicts_with_request_context(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    long_zh = "这是足够长的中文正文，用来确保长度检查不会成为这个测试的失败原因。" * 1200
    write_gate_fixture(
        out_dir,
        reading_dir,
        f"""# 总序：命局定调与开卷判断

## 优先关注点
由于你目前正处于人生运势的转换期，我已将“事业转型与财富稳固”作为本次分析的重中之重。

{long_zh}
""",
        report_language="zh-CN",
        request_priority="未来3年趋势",
        extra_readings={
            "volume_1": "# 卷一：本命架构与灵魂蓝图\n\n- **数据**：太阳 (Sun)：双子座 18.20度，落入第11宫。\n- **分析**：因为太阳落入第11宫，所以人生主轴偏向群体影响力。\n" + long_zh,
            "volume_2": "# 卷二：核心能量枢纽\n\n- **数据**：月亮 (Moon)：巨蟹座 17.95度，落入第12宫。\n- **分析**：因为月亮落入第12宫，所以安全感与独处深度绑定。\n" + long_zh,
            "volume_3": "# 卷三：事业、财富、关系与时运推演\n\n- **数据**：当前大运：Moon（月亮）大运。\n- **分析**：因为当前大运由月亮主导，所以未来三年情绪与关系主题会被放大。\n" + long_zh,
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["priority matches request context"]["ok"] is False


def test_quality_gate_fails_when_data_first_structure_is_not_continuous(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    long_zh = "这段文字延展主题，但故意不按照数据先行的结构来写。" * 1400
    write_gate_fixture(
        out_dir,
        reading_dir,
        f"""# 总序：命局定调与开卷判断

{long_zh}
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": f"# 卷一：本命架构与灵魂蓝图\n\n- **数据**：太阳 (Sun)：双子座 18.20度，落入第11宫。\n{long_zh}",
            "volume_2": f"# 卷二：核心能量枢纽\n\n- **数据**：月亮 (Moon)：巨蟹座 17.95度，落入第12宫。\n{long_zh}",
            "volume_3": f"# 卷三：事业、财富、关系与时运推演\n\n- **数据**：当前大运：Moon（月亮）大运。\n{long_zh}",
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["data-first structure stays continuous"]["ok"] is False


def test_quality_gate_fails_on_redundant_boilerplate_and_appendix_rewrite(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    long_zh = "这是足够长的中文正文，用来避免长度不足成为这次测试的失败原因。" * 1400
    write_gate_fixture(
        out_dir,
        reading_dir,
        f"""# 总序：命局定调与开卷判断

- **数据**：太阳 (Sun)：白羊座 18.20度，落入第11宫。
- **分析**：因为太阳落入第11宫，所以人生主轴偏向群体影响力。

{long_zh}
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": "# 卷一：本命架构与灵魂蓝图\n\n- **数据**：月亮 (Moon)：巨蟹座 17.95度，落入第12宫。\n- **分析**：因为月亮落入第12宫，所以安全感与独处深度绑定。\n" + long_zh,
            "volume_2": "# 卷二：核心能量枢纽\n\n分析：因为以上数据链已经明确成立，所以本段结论与行动建议严格基于该数据推导。\n" + long_zh,
            "volume_3": "# 卷三：事业、财富、关系与时运推演\n\n## 附录一：十二宫关键信息速查\n\n- 推导：因为这里是附录，所以我把正文换皮重写一次。\n\n- **数据**：当前大运：Moon（月亮）大运。\n- **分析**：因为当前大运由月亮主导，所以未来三年情绪与关系主题会被放大。\n" + long_zh,
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["no stock evidence-seal boilerplate"]["ok"] is False
    assert checks["appendices stay index-like and do not rewrite正文"]["ok"] is False


def test_quality_gate_detects_dasha_and_planet_house_conflicts(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

目前您正处于 Ketu（计都）大运。
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": "# 卷一：本命架构与灵魂蓝图\n\nSun (太阳): 摩羯座 8°30'，落入第9宫。\n",
            "volume_2": "# 卷二：核心能量枢纽\n\n当前大运：您正处于 Saturn（土星）大运。\nSun (太阳): 摩羯座 17°48'，落入第7宫。\n",
            "volume_3": """# 卷三：事业、财富、关系与时运推演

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
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert checks["current dasha wording is internally consistent"]["ok"] is False
    assert checks["planet house statements are internally consistent"]["ok"] is False


def test_quality_gate_ignores_future_dasha_mentions_when_checking_current_dasha(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

你目前正处于 Rahu（罗睺）大运。
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": """# 卷一：本命架构与灵魂蓝图

- **当前大运**：罗睺（Rahu）大运（2011年11月 - 2029年11月）。
- **未来大运**：木星（Jupiter）大运（2029年11月起）。
- **数据依据**：木星落5宫，是你未来大运的守护星，但在当前力量稍显不足。
"""
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert result["final_report"]["current_dasha"]["current_dasha_values"] == ["Rahu"]
    assert checks["current dasha wording is internally consistent"]["ok"] is True


def test_quality_gate_ignores_multi_planet_lines_when_house_not_attached_to_same_planet(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    reading_dir = out_dir / "reading"
    write_gate_fixture(
        out_dir,
        reading_dir,
        """# 总序：命局定调与开卷判断

Moon (月亮): 处女座 8°30'，落入第4宫。
""",
        report_language="zh-CN",
        extra_readings={
            "volume_1": """# 卷一：本命架构与灵魂蓝图

第四宫 (Virgo): 月亮落入；第四宫主星水星落入第9宫。
Moon (月亮): 处女座 8°30'，落入第4宫。
"""
        },
    )

    result = evaluate_quality_gate(out_dir, reading_dir)
    checks = check_map(result)

    assert result["final_report"]["planet_house_conflicts"]["conflicts"] == {}
    assert checks["planet house statements are internally consistent"]["ok"] is True
