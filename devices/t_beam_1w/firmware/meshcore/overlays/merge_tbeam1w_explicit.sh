#!/usr/bin/env bash
# Explicit merge for T-Beam 1W: bootloader + partitions + boot_app0 + app.
# Run from repo root inside container (or with platformio in PATH). Does not rely on
# PlatformIO FLASH_EXTRA_IMAGES. Use this if firmware-merged.bin from mergebin target doesn't boot.
# Usage: ./merge_tbeam1w_explicit.sh <env_name>
# Output: .pio/build/<env_name>/firmware.factory.bin (and firmware-merged.bin for compatibility)
set -e
ENV_NAME="${1:-T_Beam_1W_SX1262_repeater}"
BUILD_DIR=".pio/build/$ENV_NAME"
BOOTLOADER="$BUILD_DIR/bootloader.bin"
PARTITIONS="$BUILD_DIR/partitions.bin"
FIRMWARE="$BUILD_DIR/firmware.bin"
OUT="$BUILD_DIR/firmware.factory.bin"

for f in "$BOOTLOADER" "$PARTITIONS" "$FIRMWARE"; do
  [ -f "$f" ] || { echo "Missing: $f" >&2; exit 1; }
done

# boot_app0 from Arduino-ESP32 framework (in container: ~/.platformio/packages/...)
BOOT_APP0=""
for base in "$HOME/.platformio/packages/framework-arduinoespressif32" \
            "/root/.platformio/packages/framework-arduinoespressif32"; do
  if [ -f "$base/tools/partitions/boot_app0.bin" ]; then
    BOOT_APP0="$base/tools/partitions/boot_app0.bin"
    break
  fi
done
[ -n "$BOOT_APP0" ] || { echo "boot_app0.bin not found in framework packages" >&2; exit 1; }

echo "Merging: 0x0 bootloader, 0x8000 partitions, 0xe000 boot_app0, 0x10000 firmware -> $OUT"
# Prefer 'esptool' on PATH (container pip install); then /usr/local/bin; then python3 -m esptool
if command -v esptool >/dev/null 2>&1; then
  ESPTOOL_CMD="esptool"
elif [ -x "/usr/local/bin/esptool" ]; then
  ESPTOOL_CMD="/usr/local/bin/esptool"
elif python3 -c "import esptool" 2>/dev/null; then
  ESPTOOL_CMD="python3 -m esptool"
else
  echo "esptool not found. Install: pip install esptool" >&2
  exit 1
fi
$ESPTOOL_CMD --chip esp32s3 merge_bin \
  -o "$OUT" \
  --flash_mode qio \
  --flash_freq 80m \
  --flash_size 16MB \
  0x0 "$BOOTLOADER" \
  0x8000 "$PARTITIONS" \
  0xe000 "$BOOT_APP0" \
  0x10000 "$FIRMWARE"

cp "$OUT" "$BUILD_DIR/firmware-merged.bin"
echo "Created $OUT ($(wc -c < "$OUT") bytes)"
