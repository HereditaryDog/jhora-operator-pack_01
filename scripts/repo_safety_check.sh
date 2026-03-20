#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/4] Git status"
git status --short

echo
echo "[2/4] Secret scan"
rg -n "sk-proj-|AIza[0-9A-Za-z_-]{20,}|BEGIN .*PRIVATE KEY|ghp_[0-9A-Za-z]{20,}|github_pat_[0-9A-Za-z_]{20,}" . \
  -g '!out/**' \
  -g '!.git/**' \
  -g '!.venv/**' \
  -g '!deploy/cloud/ephemeris/**' \
  -g '!scripts/repo_safety_check.sh' \
  -g '!*.tgz' || true

echo
echo "[3/4] Python syntax"
python3 -m py_compile web_app.py feishu_bridge.py pipeline_runner.py reader_runner.py quality_gate.py

echo
echo "[4/4] Docker compose config"
if command -v docker >/dev/null 2>&1; then
  docker compose config >/dev/null
else
  echo "docker not found, skipping compose config check"
fi

echo
echo "Repo safety check complete."
