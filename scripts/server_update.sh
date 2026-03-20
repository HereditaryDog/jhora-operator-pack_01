#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRANCH="${BRANCH:-}"
USE_PROXY=1

usage() {
  cat <<'EOF'
Usage:
  bash scripts/server_update.sh [--branch <branch>] [--no-proxy]

Behavior:
  1. verifies this is a git checkout with a remote
  2. fetches origin
  3. checks out the target branch
  4. fast-forwards from origin/<branch>
  5. rebuilds docker services

Defaults:
  - branch: current checked-out branch
  - proxy profile: enabled
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --branch)
      BRANCH="${2:-}"
      shift 2
      ;;
    --no-proxy)
      USE_PROXY=0
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1"
      usage
      exit 1
      ;;
  esac
done

cd "$ROOT_DIR"

git rev-parse --is-inside-work-tree >/dev/null
git remote get-url origin >/dev/null

if [[ -z "$BRANCH" ]]; then
  BRANCH="$(git rev-parse --abbrev-ref HEAD)"
fi

if [[ ! -f .env.local ]]; then
  echo ".env.local is missing"
  exit 1
fi

if [[ ! -d deploy/cloud/ephemeris ]]; then
  echo "deploy/cloud/ephemeris is missing"
  exit 1
fi

echo "[1/4] Fetching origin"
git fetch origin --tags

echo "[2/4] Checking out $BRANCH"
if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
  git checkout "$BRANCH"
elif git show-ref --verify --quiet "refs/remotes/origin/$BRANCH"; then
  git checkout -b "$BRANCH" --track "origin/$BRANCH"
else
  echo "Branch '$BRANCH' not found locally or on origin"
  exit 1
fi

echo "[3/4] Pulling latest code"
git pull --ff-only origin "$BRANCH"

echo "[4/4] Rebuilding containers"
if [[ "$USE_PROXY" -eq 1 ]]; then
  docker compose --profile proxy up -d --build
else
  docker compose up -d --build
fi

echo
echo "Update complete."
echo "Branch: $BRANCH"
