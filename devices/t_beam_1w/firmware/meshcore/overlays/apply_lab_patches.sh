#!/usr/bin/env bash
set -euo pipefail

# Apply lab overlay patches to the MeshCore firmware submodule (idempotent).
# Run from repo root after: git submodule update --init --recursive

OVERLAYS_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$OVERLAYS_DIR/.." && pwd)/repo"

if [[ ! -e "$REPO_DIR/.git" ]]; then
  echo "ERROR: $REPO_DIR is not a git clone. Run: git submodule update --init --recursive" >&2
  exit 1
fi

for p in "$OVERLAYS_DIR"/*.patch; do
  [[ -f "$p" ]] || continue
  name="$(basename "$p")"
  if ( cd "$REPO_DIR" && git apply --reverse --check -p1 < "$p" 2>/dev/null ); then
    echo "Already applied: $name (skipping)"
  else
    echo "Applying $name..."
    ( cd "$REPO_DIR" && git apply -p1 --verbose < "$p" )
  fi
done
echo "MeshCore lab overlays applied."
