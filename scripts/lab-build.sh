#!/usr/bin/env bash
# Minimal orchestrator: build device firmware in container (platformio-lab or esp-idf-lab), write to artifacts/.
# Applies tracked lab overlay patches automatically and restores clean submodule state afterward.
# Usage: lab-build.sh [device_id] [firmware_id] [env_name] [version]
# Example: ./scripts/lab-build.sh t_beam_1w meshcore T_Beam_1W_SX1262_repeater
# Example: ./scripts/lab-build.sh lumari_watch lumari_watch
# Build in container, flash from host (or fs-dev). See CONTEXT.md and docker/README.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DEVICE_ID="${1:-t_beam_1w}"
FIRMWARE_ID="${2:-meshcore}"
ENV_NAME="${3:-}"

# Resolve work dir: devices/<device>/firmware/<firmware>/repo or repo/firmware (Meshtastic)
FW_BASE="$ROOT/devices/$DEVICE_ID/firmware/$FIRMWARE_ID"
WORK_DIR="$FW_BASE"
[ -d "$WORK_DIR/repo" ] && WORK_DIR="$WORK_DIR/repo"
if [ ! -f "$WORK_DIR/platformio.ini" ] && [ -f "$WORK_DIR/firmware/platformio.ini" ]; then
  WORK_DIR="$WORK_DIR/firmware"
fi

# Detect toolchain: PlatformIO vs ESP-IDF (L6) vs Rust Cargo (L7)
TOOLCHAIN=""
if [ -f "$WORK_DIR/platformio.ini" ]; then
  TOOLCHAIN="platformio"
else
  TOOLCHAIN="$("$ROOT/scripts/detect-toolchain.sh" "$WORK_DIR")"
  if [ "$TOOLCHAIN" != "idf" ] && [ "$TOOLCHAIN" != "cargo" ]; then
    echo "lab-build: no platformio.ini at $WORK_DIR and toolchain is '$TOOLCHAIN' (expected platformio, idf, or cargo)" >&2
    exit 1
  fi
fi
WORK_REL="${WORK_DIR#$ROOT/}"

# Apply tracked overlay patches automatically if an apply_lab_patches.sh exists.
# If the submodule started clean, restore it on exit so upstream repos stay clean (CONTEXT.md Rule #2).
RESTORE_SUBMODULE=""
cleanup_overlays() {
  if [ -n "$RESTORE_SUBMODULE" ] && [ -e "$RESTORE_SUBMODULE/.git" ]; then
    echo "Restoring clean upstream submodule at $RESTORE_SUBMODULE..."
    git -C "$RESTORE_SUBMODULE" checkout -- . 2>/dev/null || true
  fi
}
trap cleanup_overlays EXIT

APPLY_SCRIPT=""
if [ -x "$FW_BASE/overlays/apply_lab_patches.sh" ]; then
  APPLY_SCRIPT="$FW_BASE/overlays/apply_lab_patches.sh"
elif [ -x "$FW_BASE/repo/scripts/apply_lab_patches.sh" ]; then
  APPLY_SCRIPT="$FW_BASE/repo/scripts/apply_lab_patches.sh"
fi

if [ -n "$APPLY_SCRIPT" ] && [ -e "$WORK_DIR/.git" ]; then
  if [ -z "$(git -C "$WORK_DIR" status --porcelain 2>/dev/null)" ]; then
    RESTORE_SUBMODULE="$WORK_DIR"
  fi
  echo "Applying lab overlays via ${APPLY_SCRIPT#$ROOT/}..."
  "$APPLY_SCRIPT"
fi

# Version dir: date or explicit tag (e.g. ci)
VERSION="${4:-$(date +%Y-%m-%d)}"
ARTIFACT_DIR="$ROOT/artifacts/$DEVICE_ID/$FIRMWARE_ID/$VERSION"
mkdir -p "$ARTIFACT_DIR"

# --- ESP-IDF path (esp-idf-lab) ---
if [ "$TOOLCHAIN" = "idf" ]; then
  # IDF target per device/firmware (set-target before build)
  case "$DEVICE_ID/$FIRMWARE_ID" in
    lumari_watch/lumari_watch) IDF_TARGET="esp32s3" ;;
    *) IDF_TARGET="esp32s3" ;;  # default for ESP-IDF projects
  esac
  echo "lab-build: device=$DEVICE_ID firmware=$FIRMWARE_ID (ESP-IDF target=$IDF_TARGET) -> $ARTIFACT_DIR"
  echo "Running in container (esp-idf-lab)..."
  docker run --rm \
    -v "$ROOT:/workspace" \
    -w "/workspace/$WORK_REL" \
    -e HOME=/tmp \
    -e IDF_GIT_SAFE_DIR="/workspace" \
    esp-idf-lab \
    bash -c "idf.py set-target $IDF_TARGET && idf.py build"
  # Copy IDF build outputs: bootloader.bin, partitions.bin, main app .bin
  BUILD_OUT="$WORK_DIR/build"
  if [ ! -d "$BUILD_OUT" ]; then
    echo "lab-build: no build dir at $BUILD_OUT" >&2
    exit 1
  fi
  [ -f "$BUILD_OUT/bootloader.bin" ] && cp "$BUILD_OUT/bootloader.bin" "$ARTIFACT_DIR/" && echo "Copied bootloader.bin"
  if [ -f "$BUILD_OUT/partitions.bin" ]; then
    cp "$BUILD_OUT/partitions.bin" "$ARTIFACT_DIR/" && echo "Copied partitions.bin"
  elif [ -f "$BUILD_OUT/partition_table/partitions.bin" ]; then
    cp "$BUILD_OUT/partition_table/partitions.bin" "$ARTIFACT_DIR/" && echo "Copied partition_table/partitions.bin"
  fi
  # Main app: project-named .bin (e.g. lumari_watch.bin) or first .bin that is not bootloader/partitions
  APP_BIN=""
  for b in "$BUILD_OUT"/*.bin; do
    [ -f "$b" ] || continue
    case "$(basename "$b")" in bootloader.bin|partitions.bin) continue ;; esac
    APP_BIN="$b"
    break
  done
  if [ -n "$APP_BIN" ] && [ -f "$APP_BIN" ]; then
    cp "$APP_BIN" "$ARTIFACT_DIR/firmware.bin"
    echo "Copied $(basename "$APP_BIN") -> $ARTIFACT_DIR/firmware.bin"
  fi
  echo "Done. Flash from host: ./scripts/flash.sh (or idf.py -p <port> flash)"
  exit 0
fi

# --- Rust Embedded path (rust-embedded-lab — L7) ---
if [ "$TOOLCHAIN" = "cargo" ]; then
  CARGO_TARGET="${ENV_NAME:-thumbv7em-none-eabihf}"
  echo "lab-build: device=$DEVICE_ID firmware=$FIRMWARE_ID (Rust target=$CARGO_TARGET) -> $ARTIFACT_DIR"
  echo "Running in container (rust-embedded-lab)..."
  docker run --rm \
    -v "$ROOT:/workspace" \
    -w "/workspace/$WORK_REL" \
    rust-embedded-lab \
    bash -euo pipefail -c "cargo build --release --target $CARGO_TARGET"
  RELEASE_DIR="$WORK_DIR/target/$CARGO_TARGET/release"
  if [ -d "$RELEASE_DIR" ]; then
    for f in "$RELEASE_DIR"/*.bin "$RELEASE_DIR"/*.hex "$RELEASE_DIR"/*.uf2; do
      [ -f "$f" ] && cp "$f" "$ARTIFACT_DIR/" && echo "Copied $(basename "$f")"
    done
  fi
  echo "Done. Rust embedded build outputs copied to $ARTIFACT_DIR"
  exit 0
fi

# --- PlatformIO path (platformio-lab) ---
# Default env per device/firmware
if [ -z "$ENV_NAME" ]; then
  case "$DEVICE_ID/$FIRMWARE_ID" in
    t_beam_1w/meshcore)   ENV_NAME="T_Beam_1W_SX1262_repeater" ;;
    t_beam_1w/meshtastic) ENV_NAME="t-beam-1w" ;;
    *) echo "lab-build: pass env name as third argument (e.g. pio run -e <env>)" >&2; exit 1 ;;
  esac
fi

echo "lab-build: device=$DEVICE_ID firmware=$FIRMWARE_ID env=$ENV_NAME -> $ARTIFACT_DIR"
echo "Running in container (platformio-lab)..."
if [ "$FIRMWARE_ID" = "meshcore" ]; then
  # Build first (must succeed: &&), then run tracked explicit merge helper from overlays/
  # and export boot_app0.bin as fallback for host merge.
  ARTIFACT_REL="artifacts/$DEVICE_ID/$FIRMWARE_ID/$VERSION"
  MERGE_REL="devices/$DEVICE_ID/firmware/$FIRMWARE_ID/overlays/merge_tbeam1w_explicit.sh"
  docker run --rm \
    -v "$ROOT:/workspace" \
    -w "/workspace/$WORK_REL" \
    -e "ARTIFACT_REL=$ARTIFACT_REL" \
    -e "MERGE_REL=$MERGE_REL" \
    -e "ENV_NAME=$ENV_NAME" \
    platformio-lab \
    bash -euo pipefail -c '
      pio run -e "$ENV_NAME"
      if [ -f "/workspace/$MERGE_REL" ]; then
        bash "/workspace/$MERGE_REL" "$ENV_NAME" || true
      fi
      mkdir -p "/workspace/$ARTIFACT_REL"
      for b in /root/.platformio/packages/framework-arduinoespressif32 "$HOME/.platformio/packages/framework-arduinoespressif32"; do
        if [ -f "$b/tools/partitions/boot_app0.bin" ]; then
          cp "$b/tools/partitions/boot_app0.bin" "/workspace/$ARTIFACT_REL/boot_app0.bin"
          echo "Copied boot_app0 to artifact dir"
          break
        fi
      done
    '
else
  docker run --rm \
    -v "$ROOT:/workspace" \
    -w "/workspace/$WORK_REL" \
    platformio-lab \
    pio run -e "$ENV_NAME"
fi

# Copy build output (MeshCore: firmware.bin + firmware.factory.bin; Meshtastic: firmware*.bin and .factory.bin)
BUILD_OUT="$WORK_DIR/.pio/build/$ENV_NAME"
FIRM_BIN=""
if [ -f "$BUILD_OUT/firmware.bin" ]; then
  FIRM_BIN="$BUILD_OUT/firmware.bin"
elif [ -d "$BUILD_OUT" ]; then
  FIRM_BIN=$(find "$BUILD_OUT" -maxdepth 1 -name "firmware*.bin" ! -name "*.factory.bin" ! -name "*-merged.bin" -type f | head -1 || true)
fi
if [ -n "$FIRM_BIN" ] && [ -f "$FIRM_BIN" ]; then
  cp "$FIRM_BIN" "$ARTIFACT_DIR/firmware.bin"
  echo "Copied $(basename "$FIRM_BIN") -> $ARTIFACT_DIR/firmware.bin"
  [ -f "$BUILD_OUT/partitions.bin" ] && cp "$BUILD_OUT/partitions.bin" "$ARTIFACT_DIR/" && echo "  + partitions.bin"
  [ -f "$BUILD_OUT/bootloader.bin" ] && cp "$BUILD_OUT/bootloader.bin" "$ARTIFACT_DIR/" && echo "  + bootloader.bin"
  # Prefer explicit factory image (MeshCore) or .factory.bin (Meshtastic) for full flash at 0x0
  if [ -f "$BUILD_OUT/firmware.factory.bin" ]; then
    cp "$BUILD_OUT/firmware.factory.bin" "$ARTIFACT_DIR/firmware.factory.bin"
    echo "  + firmware.factory.bin (explicit merge: flash at 0x0)"
  elif [ -f "$BUILD_OUT/firmware-merged.bin" ]; then
    cp "$BUILD_OUT/firmware-merged.bin" "$ARTIFACT_DIR/firmware.factory.bin"
    echo "  + firmware.factory.bin (merged: flash at 0x0)"
  else
    FACTORY=$(find "$BUILD_OUT" -maxdepth 1 -name "*.factory.bin" -type f | head -1 || true)
    [ -n "$FACTORY" ] && cp "$FACTORY" "$ARTIFACT_DIR/firmware.factory.bin" && echo "  + firmware.factory.bin (flash at 0x0)"
  fi
  # MeshCore: if factory image still missing, merge on host (container merge may have failed)
  if [ "$FIRMWARE_ID" = "meshcore" ] && [ ! -f "$ARTIFACT_DIR/firmware.factory.bin" ] && [ -f "$ARTIFACT_DIR/bootloader.bin" ] && [ -f "$ARTIFACT_DIR/partitions.bin" ] && [ -f "$ARTIFACT_DIR/firmware.bin" ]; then
    echo "  Merging on host (bootloader + partitions + boot_app0 + app) -> firmware.factory.bin..."
    BOOT_APP0="$ARTIFACT_DIR/boot_app0.bin"
    if [ ! -f "$BOOT_APP0" ]; then
      docker run --rm -v "$ROOT:/workspace" -w "/workspace/$WORK_REL" platformio-lab \
        sh -c 'for b in /root/.platformio/packages/framework-arduinoespressif32 "$HOME/.platformio/packages/framework-arduinoespressif32"; do [ -f "$b/tools/partitions/boot_app0.bin" ] && cat "$b/tools/partitions/boot_app0.bin" && exit 0; done; exit 1' > "$BOOT_APP0" 2>/dev/null || true
      [ ! -s "$BOOT_APP0" ] && rm -f "$BOOT_APP0"
    fi
    if [ -f "$BOOT_APP0" ]; then
      ESPTOOL_HOST=""
      for cmd in esptool esptool.py; do command -v "$cmd" >/dev/null 2>&1 && ESPTOOL_HOST="$cmd" && break; done
      if [ -n "$ESPTOOL_HOST" ]; then
        ( cd "$ARTIFACT_DIR" && "$ESPTOOL_HOST" --chip esp32s3 merge_bin -o firmware.factory.bin --flash_mode qio --flash_freq 80m --flash_size 16MB 0x0 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin ) && echo "  + firmware.factory.bin (host merge: flash at 0x0)"
      fi
    fi
  fi
else
  echo "lab-build: no firmware.bin at $BUILD_OUT" >&2
  exit 1
fi
echo "Done. Flash from host: ./scripts/flash.sh (uses firmware.factory.bin at 0x0 when present)"
