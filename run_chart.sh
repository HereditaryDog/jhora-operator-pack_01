#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${PROJECT_ROOT:-$SCRIPT_DIR}"
OPENCLAW_WORKSPACE="${OPENCLAW_WORKSPACE:-$PROJECT_ROOT}"
export PROJECT_ROOT OPENCLAW_WORKSPACE

PYTHON_BIN="${PYTHON_BIN:-$PROJECT_ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="${PYTHON_BIN_FALLBACK:-python3}"
fi

usage() {
  cat <<'EOF'
Usage:
  ./run_chart.sh --input tests/sample_input.json --out out/sample-run [--mode summary]

Legacy mode (still supported):
  ./run_chart.sh "姓名" "YYYY-MM-DD" "HH:MM:SS" LAT LON "城市" "male|female" [timezone] [question]
EOF
}

INPUT_PATH=""
OUT_DIR=""
MODE="summary"

if [[ "${1:-}" == "--input" ]]; then
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --input)
        INPUT_PATH="$2"
        shift 2
        ;;
      --out)
        OUT_DIR="$2"
        shift 2
        ;;
      --mode)
        MODE="$2"
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        echo "Unknown argument: $1" >&2
        usage >&2
        exit 2
        ;;
    esac
  done

  if [[ -z "$INPUT_PATH" ]]; then
    echo "ERROR: --input is required" >&2
    exit 2
  fi

  if [[ -z "$OUT_DIR" ]]; then
    safe_name="$(basename "$INPUT_PATH" .json)"
    OUT_DIR="$PROJECT_ROOT/out/$safe_name"
  fi

  "$PYTHON_BIN" "$PROJECT_ROOT/run_operator.py" --input "$INPUT_PATH" --out "$OUT_DIR" --mode "$MODE"
  echo "RESULT_PATH=$OUT_DIR/reader_payload.md"
  exit 0
fi

if [[ $# -lt 7 ]]; then
  usage >&2
  exit 2
fi

NAME="$1"
BDATE="$2"
BTIME="$3"
LAT="$4"
LON="$5"
CITY="$6"
GENDER="$7"
TIMEZONE="${8:-8}"
QUESTION="${9:-请做完整深度命理解读}"

SAFE_NAME="$(printf '%s' "$NAME" | tr ' /' '__')"
OUT_DIR="$PROJECT_ROOT/out/${SAFE_NAME}_${BDATE}"
TMP_INPUT="$(mktemp "$PROJECT_ROOT/.tmp_run_chart.XXXXXX.json")"
trap 'rm -f "$TMP_INPUT"' EXIT

export NAME BDATE BTIME LAT LON CITY GENDER TIMEZONE QUESTION TMP_INPUT
"$PYTHON_BIN" - <<PY
import json
import os
from pathlib import Path

payload = {
    "name": os.environ["NAME"],
    "birth": {
        "date": os.environ["BDATE"],
        "time": os.environ["BTIME"],
        "timezone": float(os.environ["TIMEZONE"]),
        "location": {
            "name": os.environ["CITY"],
            "lat": float(os.environ["LAT"]),
            "lon": float(os.environ["LON"]),
        },
    },
    "meta": {
        "time_confidence": "exact",
        "approximate_time_confirmed": True,
        "source": "legacy_cli",
    },
    "operator": {
        "focus": "full-life",
        "gender": os.environ["GENDER"],
        "user_question": os.environ["QUESTION"],
        "user_questions": [],
        "assumptions": [],
    },
}
Path(os.environ["TMP_INPUT"]).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("INPUT_JSON_OK", os.environ["TMP_INPUT"])
PY

"$PYTHON_BIN" "$PROJECT_ROOT/run_operator.py" --input "$TMP_INPUT" --out "$OUT_DIR" --mode "$MODE"
echo "RESULT_PATH=$OUT_DIR/reader_payload.md"
