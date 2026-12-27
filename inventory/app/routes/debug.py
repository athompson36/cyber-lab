"""Debug serial monitor, maintenance health checks, and AI device-context routes."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from debug_ops import (
    get_debug_context,
    run_esptool_version,
    run_health_checks,
    serial_clear_buffer,
    serial_get_buffer,
    serial_is_active,
    serial_start,
    serial_stop,
)

bp = Blueprint("debug", __name__)


@bp.route("/api/debug/context")
def api_debug_context():
    try:
        return jsonify(get_debug_context(probe_chip=False))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/ai/device-context")
def api_ai_device_context():
    try:
        return jsonify(get_debug_context(probe_chip=False))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/debug/serial", methods=["GET"])
def api_debug_serial():
    lines, port = serial_get_buffer()
    return jsonify({"lines": lines, "active_port": port, "active": serial_is_active()})


@bp.route("/api/debug/serial/start", methods=["POST"])
def api_debug_serial_start():
    data = request.get_json() or request.form or {}
    port = (data.get("port") or "").strip()
    try:
        baud = int(data.get("baud") or 115200)
        if baud <= 0:
            raise ValueError("baud must be positive")
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid baud rate"}), 400
    ok, msg = serial_start(port, baud)
    if ok:
        return jsonify({"success": True, "message": msg})
    return jsonify({"success": False, "error": msg}), 400


@bp.route("/api/debug/serial/stop", methods=["POST"])
def api_debug_serial_stop():
    serial_stop()
    return jsonify({"success": True})


@bp.route("/api/debug/serial/clear", methods=["POST"])
def api_debug_serial_clear():
    serial_clear_buffer()
    return jsonify({"success": True})


@bp.route("/api/debug/tools/health")
def api_debug_tools_health():
    try:
        return jsonify(run_health_checks(probe_chip=True))
    except Exception as e:
        return jsonify({"checks": [], "problems": [str(e)], "suggestions": []}), 500


@bp.route("/api/debug/tools/esptool-version")
def api_debug_tools_esptool():
    ok, msg = run_esptool_version()
    return jsonify({"ok": ok, "message": msg})
