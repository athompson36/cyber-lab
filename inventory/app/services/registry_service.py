"""
Unified Device & Firmware Registry Service (Phase 2.3).

Single validated loader merging:
- registry/devices/*.json
- registry/firmware/*.json
- registry/rf_presets.json
- devices/*/ directory contract presence
- config.FLASH_DEVICES & config.BUILD_CONFIG overrides

Consumed by Web Flash, Build, Config Wizard, Fleet Store, and /api/registry/*.
"""
from __future__ import annotations

import json
import os
from typing import Any

import config as config_module

REQUIRED_DEVICE_FIELDS = ("id", "name", "mcu", "flash_methods", "compatible_firmware", "capability")
REQUIRED_FIRMWARE_FIELDS = ("id", "name", "toolchain", "compatible_devices")
ESPTOOL_CHIPS = frozenset({"esp32", "esp32s2", "esp32s3", "esp32c2", "esp32c3", "esp32c6", "esp32h2"})


def _registry_dir(*parts: str) -> str:
    return os.path.join(config_module.REPO_ROOT, "registry", *parts)


def load_all_devices() -> dict[str, dict[str, Any]]:
    """Return {device_id: device_dict} loaded from registry/devices/*.json."""
    dev_dir = _registry_dir("devices")
    out: dict[str, dict[str, Any]] = {}
    if not os.path.isdir(dev_dir):
        return out
    for name in sorted(os.listdir(dev_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(dev_dir, name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            did = (data.get("id") or name[:-5]).strip()
            data["id"] = did
            data["has_device_dir"] = os.path.isdir(os.path.join(config_module.REPO_ROOT, "devices", did))
            out[did] = data
        except (json.JSONDecodeError, OSError):
            continue
    return out


def load_all_firmware() -> dict[str, dict[str, Any]]:
    """Return {firmware_id: firmware_dict} loaded from registry/firmware/*.json."""
    fw_dir = _registry_dir("firmware")
    out: dict[str, dict[str, Any]] = {}
    if not os.path.isdir(fw_dir):
        return out
    for name in sorted(os.listdir(fw_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(fw_dir, name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            fid = (data.get("id") or name[:-5]).strip()
            data["id"] = fid
            out[fid] = data
        except (json.JSONDecodeError, OSError):
            continue
    return out


def load_rf_presets() -> list[dict[str, Any]]:
    """Return RF preset list from registry/rf_presets.json."""
    path = _registry_dir("rf_presets.json")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return list(data.get("presets") or [])
    except (json.JSONDecodeError, OSError):
        return []


def get_unified_flash_devices() -> dict[str, dict[str, Any]]:
    """
    Merge config.FLASH_DEVICES with ESP32/UF2 flashable devices from registry/devices/*.json.
    Config overrides take precedence so specialized flash flags (e.g. firmware_flash_modes) remain intact.
    """
    merged: dict[str, dict[str, Any]] = {}
    for did, reg in load_all_devices().items():
        cap = reg.get("capability") or {}
        chip = (cap.get("chip") or "").strip().lower()
        flash_method = (cap.get("flash_method") or "").strip().lower()
        if chip in ESPTOOL_CHIPS or flash_method == "uf2":
            entry: dict[str, Any] = {
                "chip": chip,
                "description": reg.get("name") or did,
            }
            if cap.get("flash_size"):
                entry["flash_size"] = cap["flash_size"]
            if cap.get("flash_mode"):
                entry["flash_mode"] = cap["flash_mode"]
            if cap.get("firmware_flash_modes"):
                entry["firmware_flash_modes"] = dict(cap["firmware_flash_modes"])
            if flash_method:
                entry["flash_method"] = flash_method
            merged[did] = entry

    # Overlay explicit config.FLASH_DEVICES entries (preserving authoritative lab overrides)
    for did, cfg in (config_module.FLASH_DEVICES or {}).items():
        base = merged.get(did, {})
        base.update(dict(cfg))
        merged[did] = base
    return merged


def validate_registry() -> dict[str, Any]:
    """
    Validate consistency across registry/devices/*.json, registry/firmware/*.json, and devices/*/.
    Returns { valid: bool, errors: [], warnings: [], summary: {...} }.
    """
    errors: list[str] = []
    warnings: list[str] = []
    devices = load_all_devices()
    firmwares = load_all_firmware()

    for did, d in devices.items():
        for field in REQUIRED_DEVICE_FIELDS:
            if field not in d:
                errors.append(f"registry/devices/{did}.json missing required field '{field}'")
        if not isinstance(d.get("capability"), dict):
            errors.append(f"registry/devices/{did}.json 'capability' must be an object")

    for fid, fw in firmwares.items():
        for field in REQUIRED_FIRMWARE_FIELDS:
            if field not in fw:
                errors.append(f"registry/firmware/{fid}.json missing required field '{field}'")
        for dev_id in fw.get("compatible_devices") or []:
            if dev_id not in devices:
                warnings.append(f"firmware '{fid}' references unregistered device '{dev_id}'")

    # Check every devices/<id>/ folder has a registry entry
    devices_root = os.path.join(config_module.REPO_ROOT, "devices")
    device_dirs = []
    if os.path.isdir(devices_root):
        for name in sorted(os.listdir(devices_root)):
            if os.path.isdir(os.path.join(devices_root, name)) and not name.startswith("."):
                device_dirs.append(name)
                if name not in devices:
                    errors.append(f"devices/{name}/ has no registry/devices/{name}.json entry")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "registry_devices": len(devices),
            "device_dirs": len(device_dirs),
            "registry_firmware": len(firmwares),
            "rf_presets": len(load_rf_presets()),
        },
    }
