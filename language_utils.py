from __future__ import annotations

import re


LANGUAGE_ALIASES = {
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh_hans": "zh-CN",
    "zh-hans": "zh-CN",
    "cn": "zh-CN",
    "中文": "zh-CN",
    "简体中文": "zh-CN",
    "chinese": "zh-CN",
    "simplified chinese": "zh-CN",
    "en": "en-US",
    "en-us": "en-US",
    "english": "en-US",
}


def normalize_language_code(raw: str, fallback: str = "zh-CN") -> str:
    value = raw.strip().lower()
    if not value:
        return fallback
    return LANGUAGE_ALIASES.get(value, raw.strip())


def count_cjk_characters(text: str) -> int:
    return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", text))


def count_latin_words(text: str) -> int:
    return len(re.findall(r"\b[a-zA-Z]{2,}\b", text))


def detect_interaction_language(*texts: str, fallback: str = "zh-CN") -> str:
    joined = "\n".join(text for text in texts if text).strip()
    if not joined:
        return fallback

    cjk_count = count_cjk_characters(joined)
    latin_count = count_latin_words(joined)

    if cjk_count == 0 and latin_count == 0:
        return fallback
    if cjk_count > 0 and cjk_count >= latin_count:
        return "zh-CN"
    if latin_count > 0 and cjk_count == 0:
        return "en-US"
    if latin_count > cjk_count * 2:
        return "en-US"
    return "zh-CN"


def resolve_report_language(
    *,
    explicit_report_language: str = "",
    explicit_interaction_language: str = "",
    fallback_texts: list[str] | None = None,
    fallback: str = "zh-CN",
) -> tuple[str, str]:
    interaction_language = normalize_language_code(explicit_interaction_language, fallback="")
    report_language = normalize_language_code(explicit_report_language, fallback="")

    if not interaction_language:
        interaction_language = detect_interaction_language(*(fallback_texts or []), fallback=fallback)
    if not report_language:
        report_language = interaction_language or fallback

    return interaction_language or fallback, report_language or fallback


def substantial_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if len(line.strip()) >= 20]


def normalize_markdown_headings(text: str) -> str:
    normalized_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line
        line = re.sub(r"^(#{1,6})\s+#{1,6}\s+", r"\1 ", line)
        normalized_lines.append(line)
    return "\n".join(normalized_lines).strip() + ("\n" if text.endswith("\n") or normalized_lines else "")


def analyze_language_consistency(text: str, expected_language: str) -> dict[str, object]:
    lines = substantial_lines(text)
    cjk_count = count_cjk_characters(text)
    latin_count = count_latin_words(text)

    if expected_language == "zh-CN":
        foreign_lines = [
            line
            for line in lines
            if count_cjk_characters(line) == 0 and count_latin_words(line) >= 8
        ]
        ok = len(foreign_lines) <= 1 and latin_count <= max(120, cjk_count * 0.45)
    elif expected_language == "en-US":
        foreign_lines = [line for line in lines if count_cjk_characters(line) >= 8]
        ok = len(foreign_lines) <= 1 and cjk_count <= max(40, latin_count * 0.2)
    else:
        foreign_lines = []
        ok = True

    return {
        "ok": ok,
        "expected_language": expected_language,
        "cjk_count": cjk_count,
        "latin_word_count": latin_count,
        "foreign_lines": foreign_lines[:5],
    }


def extract_language_targets(payload_text: str) -> tuple[str, str]:
    interaction_match = re.search(r"(?im)^INTERACTION_LANGUAGE:\s*(.+?)\s*$", payload_text)
    report_match = re.search(r"(?im)^REPORT_LANGUAGE:\s*(.+?)\s*$", payload_text)
    interaction_language = normalize_language_code(interaction_match.group(1), fallback="zh-CN") if interaction_match else "zh-CN"
    report_language = normalize_language_code(report_match.group(1), fallback=interaction_language) if report_match else interaction_language
    return interaction_language, report_language
