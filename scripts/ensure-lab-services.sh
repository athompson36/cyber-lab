#!/usr/bin/env bash
# Rebuild lab images and bring up containers. Safe to run at login or on demand.
# Run from repo root. Used by launchd (auto-start) and by MCP tool ensure_lab_services.

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "[ensure-lab-services] Rebuilding images..."
./scripts/rebuild-containers.sh

echo "[ensure-lab-services] Starting inventory app..."
docker compose -f inventory/app/docker-compose.yml up -d

echo "[ensure-lab-services] Done. Inventory app: http://127.0.0.1:5050"
