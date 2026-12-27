# Device Context — Heltec T114 v4

**Device ID:** `heltec_t114_v4`  
**Board:** Heltec T114 v4  
**Vendor:** Heltec Automation  
**Lab contract:** `firmware/` · `configs/` · `pinmaps/` · `notes/`

---

## Summary

Compact LoRa mesh node targeting Meshtastic and MeshCore workflows. See [registry/devices/heltec_t114_v4.json](../../registry/devices/heltec_t114_v4.json) for capability metadata.

---

## Hardware at a Glance

| Item | Detail |
|------|--------|
| **MCU** | ESP32-S3 (8MB flash per registry; verify board rev before flashing) |
| **Radio** | SX1262 LoRa (868 / 915 MHz) |
| **Display** | OLED |
| **Flash** | USB direct (`esptool` / PlatformIO via `platformio-lab`) |

---

## Context Files

- `firmware/` — Upstream firmware repos & overlays (`meshtastic/`, `meshcore/`)
- `configs/` — Board configs and saved preset profiles
- `pinmaps/` — Pinout and peripheral assignments
- `notes/` — Bring-up and flashing notes

---

## References

- [registry/devices/heltec_t114_v4.json](../../registry/devices/heltec_t114_v4.json)
- [CONTEXT.md](../../CONTEXT.md)
