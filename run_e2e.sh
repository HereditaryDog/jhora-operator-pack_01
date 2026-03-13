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

exec "$PYTHON_BIN" "$PROJECT_ROOT/pipeline_runner.py" "$@"
