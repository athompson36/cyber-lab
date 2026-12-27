#!/bin/bash
# Run the inventory app ON the server (fs-dev) so the Workspace tab can use the server webcam.
# Clone the repo on the server first, then run this from your Mac (from repo root):
#   scp scripts/run-inventory-app-on-server.sh andrew@192.168.4.100:~
#   ssh andrew@192.168.4.100 'bash -s' < scripts/run-inventory-app-on-server.sh
# Or on the server (from repo root):
#   bash run-inventory-app-on-server.sh
#
# Requires: repo at ~/cyber-lab or pass REPO_ROOT; Docker on server; you in video group.

set -e
REPO_ROOT="${REPO_ROOT:-$HOME/cyber-lab}"
cd "$REPO_ROOT" || { echo "Repo not found at $REPO_ROOT. Clone it or set REPO_ROOT."; exit 1; }
COMPOSE_FILE="inventory/app/docker-compose.yml"
if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "Not found: $COMPOSE_FILE (run from repo root or set REPO_ROOT)"
  exit 1
fi

# Ensure device passthrough is enabled for webcam
if ! grep -q '^    - /dev/video0:/dev/video0' "$COMPOSE_FILE"; then
  echo "Enabling /dev/video0 in docker-compose..."
  sed -i.bak \
    -e 's|^    # devices:|    devices:|' \
    -e 's|^    #   - /dev/video0:/dev/video0|    - /dev/video0:/dev/video0|' \
    "$COMPOSE_FILE"
fi

echo "Starting inventory app (with webcam) on port 5050..."
docker compose -f "$COMPOSE_FILE" up -d --build
echo "Done. Open http://$(hostname -I | awk '{print $1}'):5050 or http://192.168.4.100:5050"
echo "Workspace tab will use the server webcam."
