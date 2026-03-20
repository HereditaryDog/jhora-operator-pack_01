#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT}/.env.local"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    *)
      echo "[web-app] unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "[web-app] missing env file: ${ENV_FILE}" >&2
  exit 2
fi

set -a
source "${ENV_FILE}"
set +a

export PROJECT_ROOT="${PROJECT_ROOT:-${ROOT}}"
export OPENCLAW_WORKSPACE="${OPENCLAW_WORKSPACE:-${PROJECT_ROOT}}"
export WEB_HOST="${WEB_HOST:-0.0.0.0}"
export WEB_PORT="${WEB_PORT:-8790}"
export WEB_PUBLIC_BASE_URL="${WEB_PUBLIC_BASE_URL:-http://${WEB_HOST}:${WEB_PORT}}"
export WEB_OUT_ROOT="${WEB_OUT_ROOT:-${PROJECT_ROOT}/out/web_app/requests}"
export WEB_TITLE="${WEB_TITLE:-JHora Astrology Portal}"
export WEB_MAX_CONCURRENT_JOBS="${WEB_MAX_CONCURRENT_JOBS:-2}"

echo "[web-app] env_file=${ENV_FILE}"
echo "[web-app] public_url=${WEB_PUBLIC_BASE_URL}"
echo "[web-app] out_root=${WEB_OUT_ROOT}"
echo "[web-app] max_concurrent_jobs=${WEB_MAX_CONCURRENT_JOBS}"

exec python3 "${PROJECT_ROOT}/web_app.py" --env-file "${ENV_FILE}"
