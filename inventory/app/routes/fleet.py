"""Fleet lifecycle, Hardware Inspector, and Unified Device/Firmware Registry routes (Phase 2)."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from debug_ops import serial_is_active, serial_stop
import flash_ops
from services import fleet_store, registry_service

bp = Blueprint("fleet", __name__)


# --- Unified Device, Firmware & RF Preset Registry ---


@bp.route("/api/registry/devices", methods=["GET"])
def api_registry_devices():
    """Return all validated device definitions from registry/devices/*.json."""
    try:
        devices = registry_service.load_all_devices()
        return jsonify({"devices": list(devices.values()), "count": len(devices)})
    except Exception as e:
        return jsonify({"error": str(e), "devices": []}), 500


@bp.route("/api/registry/devices/<device_id>", methods=["GET"])
def api_registry_device_detail(device_id: str):
    """Return a single device definition by ID."""
    devices = registry_service.load_all_devices()
    dev = devices.get((device_id or "").strip())
    if not dev:
        return jsonify({"error": f"Device '{device_id}' not found in registry"}), 404
    return jsonify({"device": dev})


@bp.route("/api/registry/firmware", methods=["GET"])
def api_registry_firmware():
    """Return all firmware definitions from registry/firmware/*.json."""
    try:
        firmwares = registry_service.load_all_firmware()
        return jsonify({"firmware": list(firmwares.values()), "count": len(firmwares)})
    except Exception as e:
        return jsonify({"error": str(e), "firmware": []}), 500


@bp.route("/api/registry/rf-presets", methods=["GET"])
def api_registry_rf_presets():
    """Return regional RF compliance presets from registry/rf_presets.json."""
    try:
        presets = registry_service.load_rf_presets()
        return jsonify({"presets": presets, "count": len(presets)})
    except Exception as e:
        return jsonify({"error": str(e), "presets": []}), 500


@bp.route("/api/registry/validate", methods=["GET"])
def api_registry_validate():
    """Run consistency checks across registry/devices, registry/firmware, and devices/*/."""
    try:
        return jsonify(registry_service.validate_registry())
    except Exception as e:
        return jsonify({"valid": False, "errors": [str(e)], "warnings": []}), 500


# --- Fleet Store, Audit Trail & Hardware Inspector ---


@bp.route("/api/fleet/status", methods=["GET"])
def api_fleet_status():
    """Return Fleet DB backend (postgres/sqlite), table counts, and Redis status."""
    try:
        return jsonify(fleet_store.get_fleet_status())
    except Exception as e:
        return jsonify({"db_ok": False, "db_error": str(e)}), 500


@bp.route("/api/fleet/sync-registry", methods=["POST"])
def api_fleet_sync_registry():
    """Upsert registry/devices, registry/firmware, and rf_presets into the Fleet DB."""
    try:
        synced = fleet_store.sync_registry_to_fleet_db()
        return jsonify({"success": True, "synced": synced})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route("/api/fleet/flash-history", methods=["GET"])
def api_fleet_flash_history():
    """List recent flash/restore/backup audit events."""
    device_id = (request.args.get("device_id") or "").strip() or None
    try:
        limit = int(request.args.get("limit") or 50)
    except ValueError:
        limit = 50
    try:
        rows = fleet_store.list_flash_history(device_id=device_id, limit=limit)
        return jsonify({"history": rows, "count": len(rows)})
    except Exception as e:
        return jsonify({"error": str(e), "history": []}), 500


@bp.route("/api/fleet/snapshots", methods=["GET"])
def api_fleet_snapshots():
    """List hardware inspection snapshots."""
    device_id = (request.args.get("device_id") or "").strip() or None
    try:
        limit = int(request.args.get("limit") or 50)
    except ValueError:
        limit = 50
    try:
        rows = fleet_store.list_hardware_snapshots(device_id=device_id, limit=limit)
        return jsonify({"snapshots": rows, "count": len(rows)})
    except Exception as e:
        return jsonify({"error": str(e), "snapshots": []}), 500


@bp.route("/api/fleet/inspect", methods=["POST"])
def api_fleet_inspect():
    """
    Probe a connected board over USB serial (esptool chip-id + flash-id) and
    optionally persist a hardware_snapshots record in the Fleet DB.
    """
    data = request.get_json() or request.form or {}
    port = (data.get("port") or "").strip()
    device_id = (data.get("device_id") or "").strip() or None
    save_snapshot = data.get("save_snapshot", True)
    if isinstance(save_snapshot, str):
        save_snapshot = save_snapshot.strip().lower() not in ("0", "false", "no")

    if not port:
        return jsonify({"ok": False, "error": "port required"}), 400

    # Release serial monitor if active so esptool can lock the port
    if serial_is_active():
        serial_stop()

    info = flash_ops.inspect_connected_device(port)
    snapshot = None
    if info.get("ok") and save_snapshot:
        resolved_device_id = device_id
        if not resolved_device_id:
            suggested = info.get("suggested_device_ids") or []
            if len(suggested) == 1:
                resolved_device_id = suggested[0]
        try:
            snapshot = fleet_store.record_hardware_snapshot(
                device_id=resolved_device_id,
                serial_or_uid=info.get("mac") or "",
                mcu_version=info.get("chip_raw") or info.get("chip") or "",
                bootloader_version=info.get("flash_size") or "",
                raw_data=info,
            )
        except Exception:
            snapshot = None

    status_code = 200 if info.get("ok") else 500
    return jsonify({"inspection": info, "snapshot": snapshot, "ok": bool(info.get("ok"))}), status_code


@bp.route("/api/fleet/map-builds", methods=["GET", "POST"])
def api_fleet_map_builds():
    """List or record offline map tile build runs in the Fleet DB."""
    if request.method == "GET":
        try:
            limit = int(request.args.get("limit") or 50)
        except ValueError:
            limit = 50
        try:
            rows = fleet_store.list_map_builds(limit=limit)
            return jsonify({"builds": rows, "count": len(rows)})
        except Exception as e:
            return jsonify({"error": str(e), "builds": []}), 500

    data = request.get_json() or {}
    region_slug = (data.get("region_slug") or "").strip()
    if not region_slug:
        return jsonify({"error": "region_slug required"}), 400
    try:
        row = fleet_store.record_map_build(
            region_slug=region_slug,
            zoom_min=int(data.get("zoom_min") or 8),
            zoom_max=int(data.get("zoom_max") or 12),
            tile_count=int(data.get("tile_count") or 0),
            estimated_gb=float(data.get("estimated_gb") or 0.0),
            output_path=(data.get("output_path") or "").strip(),
            sd_valid=bool(data.get("sd_valid")),
        )
        return jsonify({"success": True, "build": row}), 201
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400
