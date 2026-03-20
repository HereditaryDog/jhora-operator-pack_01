#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${TARGET_DIR:-/opt/jhora-operator-pack}"
REPO_URL="${1:-${REPO_URL:-}}"
BRANCH="${BRANCH:-main}"

checkout_branch() {
  local target_dir="$1"
  local branch="$2"

  if git -C "$target_dir" show-ref --verify --quiet "refs/heads/$branch"; then
    git -C "$target_dir" checkout "$branch"
    return
  fi

  if git -C "$target_dir" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    git -C "$target_dir" checkout -b "$branch" --track "origin/$branch"
    return
  fi

  echo "Branch '$branch' not found locally or on origin."
  exit 1
}

if [[ -z "$REPO_URL" ]]; then
  echo "Usage: bash deploy/web-instance/bootstrap.sh <repo-url>"
  echo "Or set REPO_URL in the environment."
  exit 1
fi

echo "[1/6] Checking required tools"
command -v git >/dev/null 2>&1 || { echo "git is required"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "docker compose plugin is required"; exit 1; }

echo "[2/6] Preparing target directory: $TARGET_DIR"
mkdir -p "$(dirname "$TARGET_DIR")"

if [[ -d "$TARGET_DIR/.git" ]]; then
  echo "[3/6] Repository already exists, updating"
  git -C "$TARGET_DIR" fetch --all --tags
  checkout_branch "$TARGET_DIR" "$BRANCH"
  git -C "$TARGET_DIR" pull --ff-only origin "$BRANCH"
else
  echo "[3/6] Cloning repository"
  git clone --branch "$BRANCH" "$REPO_URL" "$TARGET_DIR"
fi

echo "[4/6] Preparing runtime directories"
mkdir -p "$TARGET_DIR/deploy/cloud/ephemeris"
mkdir -p "$TARGET_DIR/out/web_app"

if [[ ! -f "$TARGET_DIR/.env.local" ]]; then
  echo "[5/6] Creating .env.local from .env.web.example"
  cp "$TARGET_DIR/.env.web.example" "$TARGET_DIR/.env.local"
else
  echo "[5/6] Keeping existing .env.local"
fi

echo "[6/6] Bootstrap complete"
echo
echo "Next steps:"
echo "  1. Edit $TARGET_DIR/.env.local"
echo "  2. Put ephemeris PDFs into $TARGET_DIR/deploy/cloud/ephemeris/"
echo "  3. Start test mode:"
echo "     cd $TARGET_DIR && docker compose up -d --build"
echo "  4. Or start HTTPS mode:"
echo "     cd $TARGET_DIR && docker compose --profile proxy up -d --build"
echo
echo "Deployment docs:"
echo "  - $TARGET_DIR/deploy/web-instance/README.md"
echo "  - $TARGET_DIR/DEPLOY_WEB_ONLY_DOCKER.md"
echo "  - $TARGET_DIR/SERVER_ACCEPTANCE_CHECKLIST.md"
