from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


SIGNS = [
    ("白羊座", "Aries"),
    ("金牛座", "Taurus"),
    ("双子座", "Gemini"),
    ("巨蟹座", "Cancer"),
    ("狮子座", "Leo"),
    ("处女座", "Virgo"),
    ("天秤座", "Libra"),
    ("天蝎座", "Scorpio"),
    ("射手座", "Sagittarius"),
    ("摩羯座", "Capricorn"),
    ("水瓶座", "Aquarius"),
    ("双鱼座", "Pisces"),
]

PLANETS = {
    "L": {"cn": "上升点", "en": "Lagna", "theme": "人格底色、气场与人生的总入口"},
    0: {"cn": "太阳", "en": "Sun", "theme": "意志、权威、自我认同与可见的生命燃料"},
    1: {"cn": "月亮", "en": "Moon", "theme": "情绪、安全感、日常反应与内在习惯"},
    2: {"cn": "火星", "en": "Mars", "theme": "行动力、攻击性、执行速度与搏杀方式"},
    3: {"cn": "水星", "en": "Mercury", "theme": "逻辑、语言、数据处理与交易嗅觉"},
    4: {"cn": "木星", "en": "Jupiter", "theme": "扩张、智慧、价值观、机会与护城河"},
    5: {"cn": "金星", "en": "Venus", "theme": "关系、金钱体验、审美、舒适度与吸引力"},
    6: {"cn": "土星", "en": "Saturn", "theme": "责任、边界、耐力、延迟满足与现实压力"},
    7: {"cn": "罗睺", "en": "Rahu", "theme": "放大、欲望、异质资源、野心与跨界突破"},
    8: {"cn": "计都", "en": "Ketu", "theme": "剥离、前业、冷感、抽离与灵性切割"},
    9: {"cn": "天王星", "en": "Uranus", "theme": "突变、创新、反常识与结构性跳变"},
    10: {"cn": "海王星", "en": "Neptune", "theme": "想象、渗透、理想化与模糊边界"},
    11: {"cn": "冥王星", "en": "Pluto", "theme": "权力、极端转化、控制与深层重构"},
}

SIGN_LORDS = {
    0: 2,
    1: 5,
    2: 3,
    3: 1,
    4: 0,
    5: 3,
    6: 5,
    7: 2,
    8: 4,
    9: 6,
    10: 6,
    11: 4,
}

SIGN_THEMES = {
    0: "急、直、要结果，行动先于解释",
    1: "稳、守、重体感，强调积累与确定性",
    2: "灵活、好奇、擅长信息穿梭与多线处理",
    3: "敏感、护城河强，需要情绪安全才肯完全打开",
    4: "要面子、要中心舞台，也要被看见与被确认",
    5: "讲究细节、流程与可验证性，宁可慢也不愿粗",
    6: "以关系、秩序、公平与交换为底层坐标",
    7: "极端、深潜、嗅觉敏锐，天然靠近危机与秘密",
    8: "扩张、远景、原则与意义感都很强",
    9: "克制、现实、讲责任，先盘底再出手",
    10: "抽离、系统化、关注网络与群体结构",
    11: "柔软、包裹、渗透，容易把边界变成流体",
}

HOUSE_THEMES = {
    1: "自我、身体、气场、主观能动性与人生主轴",
    2: "现金流、表达、价值观、原生家庭与资源观",
    3: "执行、勇气、沟通、学习路径与同辈关系",
    4: "家庭根基、房产、内在安全感与母系情绪",
    5: "创造力、才华、恋爱、投资与子女议题",
    6: "工作摩擦、债务、健康压力、竞争与敌我关系",
    7: "伴侣、合伙、客户、公开关系与市场对手",
    8: "危机、他财、税务、隐秘转化与深层心理",
    9: "高等教育、远行、信仰、贵人与人生哲学",
    10: "事业、权力、社会角色、声誉与长期抱负",
    11: "利润、人脉、社群、平台收益与愿景兑现",
    12: "潜意识、睡眠、海外、损耗、隔离与灵性出口",
}

DIVISIONAL_KEY_MAP = {
    "D2": "D2_hora",
    "D3": "D3_drekkana",
    "D4": "D4_chaturthamsa",
    "D5": "D5_panchamsa",
    "D6": "D6_shashthamsa",
    "D7": "D7_saptamsa",
    "D8": "D8_ashtamsa",
    "D9": "D9_navamsa",
    "D10": "D10_dasamsa",
    "D11": "D11_rudramsa",
    "D12": "D12_dwadasamsa",
    "D16": "D16_shodasamsa",
    "D30": "D30_trimsamsa",
    "D60": "D60_shashtyamsa",
}

EXALTATION = {
    0: 0,
    1: 1,
    2: 9,
    3: 5,
    4: 3,
    5: 11,
    6: 6,
}

DEBILITATION = {
    0: 6,
    1: 7,
    2: 3,
    3: 11,
    4: 9,
    5: 5,
    6: 0,
}

OWN_SIGNS = {
    0: {4},
    1: {3},
    2: {0, 7},
    3: {2, 5},
    4: {8, 11},
    5: {1, 6},
    6: {9, 10},
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build deterministic appendix text from chart facts")
    parser.add_argument("--out-dir", required=True, help="pipeline_output directory")
    parser.add_argument("--write", required=True, help="destination markdown path")
    parser.add_argument("--as-of-date", default="2026-03-18", help="report anchor date YYYY-MM-DD")
    return parser.parse_args()


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def sign_cn(sign_id: int) -> str:
    return SIGNS[sign_id][0]


def sign_en(sign_id: int) -> str:
    return SIGNS[sign_id][1]


def parse_positions(raw_positions: list[Any]) -> dict[Any, tuple[int, float]]:
    result: dict[Any, tuple[int, float]] = {}
    for item in raw_positions:
        if not isinstance(item, list) or len(item) != 2:
            continue
        body, detail = item
        if not isinstance(detail, list) or len(detail) < 2:
            continue
        sign_id, degree = detail[0], detail[1]
        if not isinstance(sign_id, int):
            continue
        result[body] = (sign_id, float(degree))
    return result


def derive_house(sign_id: int, lagna_sign: int) -> int:
    return ((sign_id - lagna_sign) % 12) + 1


def status_label(body: Any, sign_id: int) -> str:
    if body not in EXALTATION:
        return "常态"
    if EXALTATION[body] == sign_id:
        return "旺相"
    if DEBILITATION[body] == sign_id:
        return "落陷"
    if sign_id in OWN_SIGNS.get(body, set()):
        return "入庙"
    return "常态"


def parse_dasa_datetime(raw: str) -> datetime | None:
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d %I:%M:%S %p", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    match = re.match(r"^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2}:\d{2})(?:\s+(AM|PM))?$", text, flags=re.IGNORECASE)
    if not match:
        return None
    date_part, time_part, meridiem = match.groups()
    hour = int(time_part.split(":", 1)[0])
    if meridiem and hour > 12:
        try:
            return datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    try:
        return datetime.strptime(f"{date_part} {time_part} {meridiem or ''}".strip(), "%Y-%m-%d %I:%M:%S %p")
    except ValueError:
        try:
            return datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


def build_current_dasha_lock(vimsottari: Any, *, as_of_date: str) -> tuple[dict[str, str] | None, list[dict[str, str]]]:
    if not isinstance(vimsottari, list) or len(vimsottari) < 2 or not isinstance(vimsottari[1], list):
        return None, []

    transitions: list[dict[str, Any]] = []
    for row in vimsottari[1]:
        if not isinstance(row, list) or len(row) < 3:
            continue
        maha_id, antara_id, raw_start = row[0], row[1], row[2]
        if not isinstance(maha_id, int) or not isinstance(antara_id, int):
            continue
        start_dt = parse_dasa_datetime(str(raw_start))
        if start_dt is None:
            continue
        transitions.append(
            {
                "maha_id": maha_id,
                "antara_id": antara_id,
                "maha": PLANETS.get(maha_id, {}).get("en", str(maha_id)),
                "antara": PLANETS.get(antara_id, {}).get("en", str(antara_id)),
                "start_dt": start_dt,
            }
        )

    if not transitions:
        return None, []

    transitions.sort(key=lambda item: item["start_dt"])
    as_of_dt = datetime.strptime(as_of_date, "%Y-%m-%d")
    current_index = 0
    for idx, item in enumerate(transitions):
        if item["start_dt"] <= as_of_dt:
            current_index = idx
        else:
            break

    current = transitions[current_index]
    future_windows: list[dict[str, str]] = []
    for idx in range(current_index, min(current_index + 4, len(transitions))):
        item = transitions[idx]
        next_item = transitions[idx + 1] if idx + 1 < len(transitions) else None
        future_windows.append(
            {
                "maha": item["maha"],
                "antara": item["antara"],
                "start": item["start_dt"].strftime("%Y-%m-%d %H:%M:%S"),
                "end": next_item["start_dt"].strftime("%Y-%m-%d %H:%M:%S") if next_item else "",
            }
        )

    next_item = transitions[current_index + 1] if current_index + 1 < len(transitions) else None
    current_payload = {
        "as_of_date": as_of_date,
        "current_mahadasha": current["maha"],
        "current_antardasha": current["antara"],
        "current_window_start": current["start_dt"].strftime("%Y-%m-%d %H:%M:%S"),
        "current_window_end": next_item["start_dt"].strftime("%Y-%m-%d %H:%M:%S") if next_item else "",
        "next_antardasha": next_item["antara"] if next_item and next_item["maha"] == current["maha"] else "",
    }
    return current_payload, future_windows


def build_house_section(positions: dict[Any, tuple[int, float]], lagna_sign: int) -> list[str]:
    lines = ["## 附录一：十二宫关键信息速查", ""]
    planet_occupants: dict[int, list[Any]] = {}
    for body, (sign_id, _) in positions.items():
        if body == "L":
            continue
        planet_occupants.setdefault(derive_house(sign_id, lagna_sign), []).append(body)

    for house in range(1, 13):
        sign_id = (lagna_sign + house - 1) % 12
        lord = SIGN_LORDS[sign_id]
        occupants = sorted(planet_occupants.get(house, []), key=lambda item: (isinstance(item, str), item))
        occupant_text = "、".join(PLANETS[item]["cn"] for item in occupants) if occupants else "空宫"
        lord_sign_id, lord_degree = positions[lord]
        lord_house = derive_house(lord_sign_id, lagna_sign)
        lines.append(f"### 第{house}宫｜{HOUSE_THEMES[house]}")
        lines.append(
            f"- 宫位：{sign_cn(sign_id)}（{sign_en(sign_id)}）｜宫主星：{PLANETS[lord]['cn']}｜宫内星体：{occupant_text}"
        )
        lines.append(
            f"- 宫主星落点：{PLANETS[lord]['cn']} 落在 {sign_cn(lord_sign_id)} {lord_degree:.2f}°，第{lord_house}宫。"
        )
        if occupants:
            lines.append("- 阅读锚点：本宫有实星入驻，优先回看正文里本宫主题段落与宫内星体首次主论述。")
        else:
            lines.append("- 阅读锚点：本宫为空宫，优先回看宫主星所在宫位的正文段落。")
        lines.append("")
    return lines


def build_divisional_section(chart_json: dict[str, Any]) -> list[str]:
    lines = ["## 附录三：分盘、Chara Karaka 与 Shadbala 索引", ""]
    inventory = (chart_json.get("facts") or {}).get("divisional_chart_inventory") or []
    divisional = chart_json.get("divisional") or {}
    for item in inventory:
        if not item.get("source_present"):
            continue
        canonical_id = str(item.get("canonical_id") or "")
        display_name = str(item.get("display_name") or canonical_id)
        raw_key = DIVISIONAL_KEY_MAP.get(canonical_id, "")
        raw_positions = parse_positions(divisional.get(raw_key) or [])
        lagna = raw_positions.get("L")
        lagna_text = f"{sign_cn(lagna[0])} {lagna[1]:.2f}°" if lagna else "未单独解析出上升点"
        lines.append(
            f"- {canonical_id} {display_name}｜状态：可用｜上升参考：{lagna_text}｜用途：{item.get('one_line_meaning') or '对应垂直领域的校验尺'}"
        )
    lines.append("")
    lines.append("### Chara Karaka")
    lines.append("- 当前结构化计算 facts 未单独导出完整排序表；若正文提及角色星，请以正文首次主论述为准。")
    lines.append("")
    shadbala_summary = ((chart_json.get("facts") or {}).get("shadbala_summary") or {})
    strongest = ", ".join(shadbala_summary.get("strongest_planets") or []) or "未提供"
    weakest = ", ".join(shadbala_summary.get("weakest_planets") or []) or "未提供"
    lines.append("### Shadbala")
    lines.append(f"- 最强行星：{strongest}")
    lines.append(f"- 最弱行星：{weakest}")
    if shadbala_summary.get("one_paragraph_summary"):
        lines.append(f"- 正文锚点：{shadbala_summary['one_paragraph_summary']}")
    lines.append("")
    return lines


def build_dasha_section(chart_json: dict[str, Any], *, as_of_date: str) -> list[str]:
    lines = ["## 附录二：未来三年年度/阶段节点清单", ""]
    current, windows = build_current_dasha_lock((chart_json.get("dasa") or {}).get("vimsottari"), as_of_date=as_of_date)
    if not current:
        lines.append("- 当前未能从原始 Vimsottari 列表中解析出可用窗口。")
        lines.append("")
        return lines

    lines.append(
        f"- 当前锁定：{current['current_mahadasha']}-{current['current_antardasha']}｜{current['current_window_start']} -> {current['current_window_end'] or '未给出'}"
    )
    lines.append("- 未来关键节点：")
    for window in windows:
        lines.append(f"  - {window['maha']}-{window['antara']}：{window['start']} -> {window['end'] or '未给出'}")
    lines.append("")
    return lines


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    destination = Path(args.write).expanduser().resolve()
    chart_json = read_json(out_dir / "chart.json")
    natal_positions = parse_positions(((chart_json.get("natal") or {}).get("rasi_positions")) or [])
    lagna_sign = natal_positions["L"][0]

    lines: list[str] = []
    lines.extend(build_house_section(natal_positions, lagna_sign))
    lines.extend(build_dasha_section(chart_json, as_of_date=args.as_of_date))
    lines.extend(build_divisional_section(chart_json))

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
