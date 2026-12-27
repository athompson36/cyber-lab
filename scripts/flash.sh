#!/usr/bin/env bash
# Flash from host or fs-dev (esptool). Use artifact from lab-build or a path to .bin.
# Usage:
#   ./scripts/flash.sh [PORT]                    # flash latest t_beam_1w meshtastic
#   ./scripts/flash.sh [PORT] t_beam_1w meshtastic [latest|YYYY-MM-DD]
#   ./scripts/flash.sh [PORT] t_beam_1w meshcore [latest|YYYY-MM-DD]
#   ./scripts/flash.sh [PORT] /path/to/firmware.bin
# PORT defaults to first USB serial port (/dev/cu.usb* on macOS or /dev/ttyUSB*/ttyACM* on Linux).
# CHIP can be overridden with CHIP=esp32s3; otherwise looked up from registry/devices/<device>.json.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Resolve port and args: first arg can be PORT or (if only arg) path to .bin
PORT=""
BIN_PATH_ARG=""
if [[ -n "${1:-}" && -f "${1}" && "${1}" == *.bin ]]; then
  BIN_PATH_ARG="$1"
  shift
else
  PORT="${1:-}"
  if [[ -n "$PORT" && -e "$PORT" ]]; then
    shift
  else
    PORT=""
  fi
fi
# Auto-detect first USB serial on macOS or Linux if PORT not set
if [[ -z "$PORT" ]]; then
  for p in /dev/cu.usbmodem* /dev/cu.usbserial* /dev/ttyUSB* /dev/ttyACM*; do
    [[ -e "$p" ]] && PORT="$p" && break
  done 2>/dev/null
fi
if [[ -z "$PORT" || ! -e "$PORT" ]]; then
  echo "Usage: $0 [PORT] [device_id firmware_id version]" >&2
  echo "       $0 [PORT] /path/to/firmware.bin" >&2
  echo "  Example: $0 /dev/cu.usbmodem101 t_beam_1w meshtastic latest" >&2
  echo "  Example: $0 /dev/ttyUSB0 t_beam_1w meshcore latest" >&2
  echo "  Example: $0 /path/to/firmware.factory.bin" >&2
  echo "PORT required if no USB serial port (/dev/cu.usb*, /dev/ttyUSB*, /dev/ttyACM*) is found." >&2
  exit 1
fi

# Esptool: prefer 'esptool' over 'esptool.py'
ESPTOOL=""
for cmd in esptool esptool.py; do
  if command -v "$cmd" &>/dev/null; then
    ESPTOOL="$cmd"
    break
  fi
done
if [[ -z "$ESPTOOL" ]]; then
  echo "esptool not found. Install: pip install esptool" >&2
  exit 1
fi

# Resolve chip from registry/devices/<device_id>.json unless CHIP env is set
resolve_chip() {
  local dev_id="$1"
  if [[ -n "${CHIP:-}" ]]; then
    echo "$CHIP"
    return
  fi
  local reg="$ROOT/registry/devices/${dev_id}.json"
  if [[ -f "$reg" ]] && command -v python3 &>/dev/null; then
    local parsed
    parsed="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print((d.get("capability") or {}).get("chip") or "")' "$reg" 2>/dev/null || true)"
    if [[ -n "$parsed" ]]; then
      echo "$parsed"
      return
    fi
  fi
  echo "esp32s3"
}

# If user passed a direct path to .bin, flash at 0x0 (override CHIP / FLASH_MODE / FLASH_SIZE if needed)
if [[ -n "$BIN_PATH_ARG" ]]; then
  BIN_PATH="$BIN_PATH_ARG"
  ADDR="${FLASH_ADDR:-0x0}"
  TARGET_CHIP="${CHIP:-esp32s3}"
  F_MODE="${FLASH_MODE:-qio}"
  F_SIZE="${FLASH_SIZE:-16MB}"
  echo "Flashing $BIN_PATH to $PORT (chip=$TARGET_CHIP, mode=$F_MODE, size=$F_SIZE) at $ADDR..."
  "$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" write-flash --flash-mode "$F_MODE" --flash-size "$F_SIZE" "$ADDR" "$BIN_PATH"
  echo "Done. Power-cycle the device if needed."
  exit 0
fi

# Else use artifacts: device_id firmware_id [version]
DEVICE_ID="${1:-t_beam_1w}"
FIRMWARE_ID="${2:-meshtastic}"
VERSION="${3:-latest}"
TARGET_CHIP="$(resolve_chip "$DEVICE_ID")"
ARTIFACT_BASE="$ROOT/artifacts/$DEVICE_ID/$FIRMWARE_ID"
if [[ "$VERSION" == latest ]]; then
  # Most recent date dir (e.g. 2026-02-23)
  LATEST=$(find "$ARTIFACT_BASE" -maxdepth 1 -type d -name "20*" 2>/dev/null | sort -r | head -1 || true)
  if [[ -z "$LATEST" || ! -d "$LATEST" ]]; then
    echo "No build found under $ARTIFACT_BASE (no 20XX-XX-XX version dir)." >&2
    echo "Run: ./scripts/lab-build.sh $DEVICE_ID $FIRMWARE_ID" >&2
    exit 1
  fi
  ARTIFACT_DIR="$LATEST"
else
  ARTIFACT_DIR="$ARTIFACT_BASE/$VERSION"
fi
if [[ ! -d "$ARTIFACT_DIR" ]]; then
  echo "Artifact dir not found: $ARTIFACT_DIR" >&2
  echo "Run: ./scripts/lab-build.sh $DEVICE_ID $FIRMWARE_ID" >&2
  exit 1
fi

# Optional: erase flash first (fixes many no-boot cases). Use ERASE=1 ./scripts/flash.sh ...
if [[ -n "${ERASE:-}" ]]; then
  echo "Erasing flash (chip=$TARGET_CHIP)..."
  "$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" erase-flash
  echo "Erase done. Flashing..."
fi

# Meshtastic on T-Beam 1W: prefer three-part DIO flash (matches Meshtastic bootloader/image headers; QIO can cause ets_loader.c 78)
if [[ "$DEVICE_ID" == "t_beam_1w" && "$FIRMWARE_ID" == "meshtastic" && -f "$ARTIFACT_DIR/bootloader.bin" && -f "$ARTIFACT_DIR/partitions.bin" && -f "$ARTIFACT_DIR/firmware.bin" ]]; then
  echo "Flashing Meshtastic three parts to $PORT (bootloader @ 0x0, partitions @ 0x8000, firmware @ 0x10000) with DIO, 16MB..."
  "$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" write-flash --flash-mode dio --flash-size 16MB \
    0x0 "$ARTIFACT_DIR/bootloader.bin" \
    0x8000 "$ARTIFACT_DIR/partitions.bin" \
    0x10000 "$ARTIFACT_DIR/firmware.bin"
  echo "Done. Power-cycle the device if needed."
  exit 0
fi

# MeshCore on T-Beam 1W: prefer merged firmware.factory.bin (includes boot_app0 @ 0xe000) with QIO, 16MB;
# or explicit four-part flash if boot_app0.bin is present alongside components.
if [[ "$DEVICE_ID" == "t_beam_1w" && "$FIRMWARE_ID" == "meshcore" ]]; then
  if [[ -f "$ARTIFACT_DIR/firmware.factory.bin" ]]; then
    echo "Flashing MeshCore factory image to $PORT at 0x0 with QIO, 16MB..."
    "$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" write-flash --flash-mode qio --flash-size 16MB \
      0x0 "$ARTIFACT_DIR/firmware.factory.bin"
    echo "Done. Power-cycle the device if needed."
    exit 0
  elif [[ -f "$ARTIFACT_DIR/bootloader.bin" && -f "$ARTIFACT_DIR/partitions.bin" && -f "$ARTIFACT_DIR/boot_app0.bin" && -f "$ARTIFACT_DIR/firmware.bin" ]]; then
    echo "Flashing MeshCore four parts to $PORT (0x0, 0x8000, 0xe000 boot_app0, 0x10000) with QIO, 16MB..."
    "$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" write-flash --flash-mode qio --flash-size 16MB \
      0x0 "$ARTIFACT_DIR/bootloader.bin" \
      0x8000 "$ARTIFACT_DIR/partitions.bin" \
      0xe000 "$ARTIFACT_DIR/boot_app0.bin" \
      0x10000 "$ARTIFACT_DIR/firmware.bin"
    echo "Done. Power-cycle the device if needed."
    exit 0
  fi
fi

# Fallback: single image
if [[ -f "$ARTIFACT_DIR/firmware.factory.bin" ]]; then
  BIN_PATH="$ARTIFACT_DIR/firmware.factory.bin"
  ADDR="0x0"
elif [[ -f "$ARTIFACT_DIR/firmware.bin" ]]; then
  BIN_PATH="$ARTIFACT_DIR/firmware.bin"
  ADDR="0x10000"
else
  echo "No firmware.bin or firmware.factory.bin in $ARTIFACT_DIR" >&2
  exit 1
fi

FLASH_EXTRA=()
if [[ "$DEVICE_ID" == "t_beam_1w" && -f "$ARTIFACT_DIR/firmware.factory.bin" ]]; then
  # Meshtastic images are DIO; MeshCore uses QIO
  if [[ "$FIRMWARE_ID" == "meshtastic" ]]; then
    FLASH_EXTRA=(--flash-mode dio --flash-size 16MB)
  else
    FLASH_EXTRA=(--flash-mode qio --flash-size 16MB)
  fi
fi

echo "Flashing $BIN_PATH to $PORT (chip=$TARGET_CHIP) at $ADDR..."
"$ESPTOOL" --chip "$TARGET_CHIP" --port "$PORT" write-flash "${FLASH_EXTRA[@]}" "$ADDR" "$BIN_PATH"
echo "Done. Power-cycle the device if needed."
