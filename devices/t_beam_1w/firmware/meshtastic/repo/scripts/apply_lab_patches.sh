#!/usr/bin/env bash
set -euo pipefail

# Apply lab overlay patches to the Meshtastic firmware submodule (idempotent).
# Run from repo root after: git submodule update --init --recursive

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIRMWARE="$ROOT/firmware"
PATCHES="$ROOT/patches"

if [[ ! -e "$FIRMWARE/.git" ]]; then
  echo "ERROR: $FIRMWARE is not a git clone. Run: git submodule update --init --recursive" >&2
  exit 1
fi

for p in "$PATCHES"/*.patch; do
  [[ -f "$p" ]] || continue
  name="$(basename "$p")"
  if ( cd "$FIRMWARE" && git apply --reverse --check -p1 < "$p" 2>/dev/null ); then
    echo "Already applied: $name (skipping)"
  else
    echo "Applying $name..."
    ( cd "$FIRMWARE" && git apply -p1 --verbose < "$p" )
  fi
done
echo "Meshtastic lab patches applied."
