#!/usr/bin/env bash
# Deploy Cyber-Lab stack to fs-dev (192.168.4.100). Syncs repo while preserving
# server-side runtime state (artifacts/, inventory/inventory.db, design_context/),
# clears stale path_settings.json, and starts the canonical compose (web at 5050
# with repo at /workspace, webcam, Docker socket).
# For USB serial (flashing), add device lines to docker/cyber-lab-fs-dev.override.yml
# (e.g. - /dev/ttyUSB0:/dev/ttyUSB0).
#
# Usage (from repo root):
#   ./scripts/deploy-cyber-lab-to-fs-dev.sh [user@host]
# Example:
#   ./scripts/deploy-cyber-lab-to-fs-dev.sh andrew@192.168.4.100
#
# Then open http://192.168.4.100:5050 — UI, Workspace (camera), and flash (if serial in override) work from the browser.

set -euo pipefail
SERVER="${1:-andrew@192.168.4.100}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

echo "Syncing repo to $SERVER (preserving server artifacts/, inventory.db, and design_context/)..."
rsync -az --delete \
  --exclude '.git' \
  --exclude 'node_modules' \
  --exclude '.venv' \
  --exclude '.venv-inventory' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '*.egg-info' \
  --exclude 'inventory/app/build' \
  --exclude 'artifacts' \
  --exclude 'design_context' \
  --exclude 'inventory/inventory.db' \
  --exclude 'ota/beta/*' \
  --exclude 'ota/stable/*' \
  --exclude 'ota/channels.json' \
  --exclude 'models/vision/*.pt' \
  --exclude '.DS_Store' \
  "$REPO_ROOT/" "$SERVER:~/cyber-lab/"

echo "Starting Cyber-Lab stack on server (canonical compose + auto-detected USB/webcam override)..."
ssh "$SERVER" "cd ~/cyber-lab &&
  mkdir -p artifacts &&
  rm -f artifacts/path_settings.json &&
  ./scripts/generate-fs-dev-override.sh &&
  docker compose -f inventory/app/docker-compose.yml down 2>/dev/null || true &&
  docker compose -f docker/cyber-lab-compose.yml -f docker/cyber-lab-fs-dev.override.yml down 2>/dev/null || true &&
  docker compose -f docker/cyber-lab-compose.yml -f docker/cyber-lab-fs-dev.override.yml up -d --build &&
  if [ ! -f inventory/inventory.db ]; then
    docker compose -f docker/cyber-lab-compose.yml -f docker/cyber-lab-fs-dev.override.yml exec -T web python /workspace/inventory/scripts/build_db.py
  fi"

echo "Done. Open http://$(echo "$SERVER" | cut -d@ -f2):5050"
