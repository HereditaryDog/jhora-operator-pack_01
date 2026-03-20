#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT}/.env.local"
FORCE_DRY_RUN=0
ONCE_MODE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    --dry-run)
      FORCE_DRY_RUN=1
      shift
      ;;
    --once)
      ONCE_MODE=1
      shift
      ;;
    *)
      echo "[feishu-real] unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "[feishu-real] missing env file: ${ENV_FILE}" >&2
  exit 2
fi

set -a
source "${ENV_FILE}"
set +a

export PROJECT_ROOT="${PROJECT_ROOT:-${ROOT}}"
export OPENCLAW_WORKSPACE="${OPENCLAW_WORKSPACE:-${PROJECT_ROOT}}"
export FEISHU_AGENT_MODE="${FEISHU_AGENT_MODE:-openclaw}"
export FEISHU_DEFAULT_REPLY_MODE="${FEISHU_DEFAULT_REPLY_MODE:-file_then_chunked_full_report}"
export FEISHU_PUBLIC_BASE_URL="${FEISHU_PUBLIC_BASE_URL:-http://${FEISHU_WEBHOOK_HOST:-127.0.0.1}:${FEISHU_WEBHOOK_PORT:-8787}}"

if [[ "${FORCE_DRY_RUN}" == "1" ]]; then
  export FEISHU_ENABLE_REAL_SEND=0
fi

if [[ "${FEISHU_ENABLE_REAL_SEND:-0}" == "1" ]]; then
  export FEISHU_DRY_RUN_SENDER="false"
else
  export FEISHU_DRY_RUN_SENDER="true"
fi

if [[ -z "${OPENCLAW_AGENT_COMMAND:-}" ]]; then
  echo "[feishu-real] OPENCLAW_AGENT_COMMAND is required" >&2
  exit 2
fi

if [[ "${FEISHU_ENABLE_REAL_SEND:-0}" == "1" ]]; then
  for required_key in FEISHU_APP_ID FEISHU_APP_SECRET FEISHU_VERIFY_TOKEN FEISHU_PUBLIC_BASE_URL; do
    if [[ -z "${!required_key:-}" ]]; then
      echo "[feishu-real] missing required real-send variable: ${required_key}" >&2
      exit 2
    fi
  done
fi

SELFHECK_DIR="${PROJECT_ROOT}/out/feishu_selfcheck_real"
echo "[feishu-real] env_file=${ENV_FILE}"
echo "[feishu-real] project_root=${PROJECT_ROOT}"
echo "[feishu-real] public_webhook_url=${FEISHU_PUBLIC_BASE_URL%/}${FEISHU_WEBHOOK_PATH:-/feishu/webhook}"
echo "[feishu-real] real_send=${FEISHU_ENABLE_REAL_SEND:-0}"
echo "[feishu-real] signature_verify=${FEISHU_ENABLE_SIGNATURE_VERIFY:-0}"
echo "[feishu-real] reply_mode=${FEISHU_DEFAULT_REPLY_MODE}"
echo "[feishu-real] agent_mode=${FEISHU_AGENT_MODE}"

python3 "${PROJECT_ROOT}/feishu_selfcheck.py" \
  --env-file "${ENV_FILE}" \
  --work-root "${SELFHECK_DIR}"

echo "[feishu-real] selfcheck_ok=${SELFHECK_DIR}/selfcheck.json"

SERVER_ARGS=(
  python3 "${PROJECT_ROOT}/feishu_webhook_server.py"
  --env-file "${ENV_FILE}"
  --run-openclaw-agent
)

if [[ "${ONCE_MODE}" == "1" ]]; then
  SERVER_ARGS+=(--once)
fi

echo "[feishu-real] webhook_server_starting"
exec "${SERVER_ARGS[@]}"
