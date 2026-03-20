from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from report_assembler import normalize_mode_output


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_split_payload(base_payload: str, directive: str) -> str:
    return f"{base_payload.rstrip()}\n\n## SPLIT_VOLUME_DIRECTIVE\n{directive.strip()}\n"


def run_reader(
    *,
    payload_path: Path,
    prompt_path: Path,
    out_dir: Path,
    state_path: Path,
    base_url: str,
    api_key: str,
    model: str,
    timeout: int,
    max_tokens: int,
) -> tuple[int, str, str]:
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(PROJECT_ROOT / "reader_runner.py"),
            "--payload",
            str(payload_path),
            "--prompt",
            str(prompt_path),
            "--mode",
            "volume_1",
            "--out",
            str(out_dir),
            "--state",
            str(state_path),
            "--base-url",
            base_url,
            "--api-key",
            api_key,
            "--model",
            model,
            "--timeout",
            str(timeout),
            "--max-tokens",
            str(max_tokens),
            "--strict-model",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=os.environ.copy(),
    )
    return proc.returncode, proc.stdout, proc.stderr


def combine_parts(part_one: str, part_two: str) -> str:
    first = normalize_mode_output(part_one, mode="volume_1")
    second = normalize_mode_output(part_two, mode="volume_1")

    second_lines = second.splitlines()
    if second_lines and second_lines[0].startswith("# "):
        second = "\n".join(second_lines[1:]).lstrip()

    return (first.rstrip() + "\n\n" + second.lstrip()).strip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Split long volume_1 generation into smaller Gemini runs")
    parser.add_argument("--payload", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--max-tokens", type=int, default=7000)
    args = parser.parse_args()

    payload_path = Path(args.payload)
    prompt_path = Path(args.prompt)
    out_dir = Path(args.out)
    state_path = Path(args.state)
    reading_dir = out_dir
    tmp_dir = out_dir / ".split_volume_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    base_payload = read_text(payload_path)

    directive_one = """
    This is split run 1 of volume_1 only.
    You must generate the first half of volume_1 and keep the final heading exactly `# 卷一：本命架构与灵魂蓝图`.
    Cover, in this order:
    1. Future 3-year trend priority section grounded in CURRENT_DASHA_LOCK and TRANSIT_EPHEMERIS_REFERENCES.
    2. Natal chart basic data and planetary strength.
    3. Houses 1 through 6.
    4. Wealth mode, speech power, emotional values, and diet pattern.
    Minimum target: 5000 Chinese characters.
    Do not try to finish all of volume_1 in this run.
    """
    directive_two = """
    This is split run 2 of volume_1 only.
    Continue the same volume_1 seamlessly.
    Do not repeat the title, opening preface, or the future-3-year priority section from split run 1.
    Cover, in this order:
    1. Houses 7 through 12.
    2. Lagna, lord of Lagna, Nakshatra code, outer-vs-inner contrast.
    3. Remaining foundational identity analysis required by volume_1.
    Minimum target: 5000 Chinese characters.
    """

    payload_one = tmp_dir / "reader_payload_volume1_part1.md"
    payload_two = tmp_dir / "reader_payload_volume1_part2.md"
    out_one = tmp_dir / "part1"
    out_two = tmp_dir / "part2"

    write_text(payload_one, build_split_payload(base_payload, directive_one))
    write_text(payload_two, build_split_payload(base_payload, directive_two))

    rc1, stdout1, stderr1 = run_reader(
        payload_path=payload_one,
        prompt_path=prompt_path,
        out_dir=out_one,
        state_path=state_path,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        timeout=args.timeout,
        max_tokens=args.max_tokens,
    )
    if rc1 != 0:
        print(stderr1 or stdout1)
        sys.exit(rc1)

    rc2, stdout2, stderr2 = run_reader(
        payload_path=payload_two,
        prompt_path=prompt_path,
        out_dir=out_two,
        state_path=state_path,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        timeout=args.timeout,
        max_tokens=args.max_tokens,
    )
    if rc2 != 0:
        print(stderr2 or stdout2)
        sys.exit(rc2)

    part_one_text = read_text(out_one / "reading_volume_1.md")
    part_two_text = read_text(out_two / "reading_volume_1.md")
    combined = combine_parts(part_one_text, part_two_text)
    final_text_path = reading_dir / "reading_volume_1.md"
    final_meta_path = reading_dir / "reading_volume_1.meta.json"
    write_text(final_text_path, combined)

    meta = {
        "mode": "volume_1",
        "model": args.model,
        "api_kind": "split-volume-runner",
        "parts": [
            str(out_one / "reading_volume_1.meta.json"),
            str(out_two / "reading_volume_1.meta.json"),
        ],
    }
    write_text(final_meta_path, json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"ok": True, "reading_volume_1": str(final_text_path), "meta": str(final_meta_path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
