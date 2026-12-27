# Device Context — Flipper Zero

**Device ID:** `flipper_zero`  
**Board:** Flipper Zero (STM32WB55RG)  
**Vendor:** Flipper Devices  
**Lab contract:** `firmware/` · `configs/` · `pinmaps/` · `notes/`

---

## Summary

Portable multi-tool handheld built on STM32WB55RG with Sub-GHz (CC1101), 125 kHz RFID, NFC, IR, iButton, BadUSB, and GPIO expansion (including optional ESP32 WiFi devboard for Marauder). Updated via qFlipper, microSD, mobile app (BLE), or DFU rather than esptool.

---

## Hardware at a Glance

| Item | Detail |
|------|--------|
| **MCU** | STM32WB55RG (ARM Cortex-M4 + Cortex-M0+) |
| **Radios** | Sub-GHz CC1101, 125 kHz RFID, 13.56 MHz NFC, BLE 5.0, IR |
| **Display** | 1.4" 128×64 monochrome LCD |
| **Battery** | Internal 2000 mAh LiPo, USB-C |
| **Storage** | microSD slot + internal flash |
| **Update / Flash** | qFlipper, SD update, BLE mobile app, USB DFU |

---

## Compatible Firmware

- **Official:** `flipper_firmware` (`flipperdevices/flipperzero-firmware`)
- **Unleashed:** `unleashed` (`DarkFlippers/unleashed-firmware`)
- **RogueMaster:** `roguemaster` (`RogueMaster/flipperzero-firmware-wPlugins`)

---

## References

- [docs/FLIPPER_ZERO.md](../../docs/FLIPPER_ZERO.md)
- [registry/devices/flipper_zero.json](../../registry/devices/flipper_zero.json)
- [CONTEXT.md](../../CONTEXT.md)
