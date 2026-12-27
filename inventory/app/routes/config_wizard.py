"""Device configuration wizard (pre/post flash presets and AI assist) routes."""
from __future__ import annotations

import json

from flask import Blueprint, jsonify, request

from config import get_openai_api_key, get_openai_model
from config_wizard_ops import (
    get_config_wizard_context,
    list_config_presets,
    load_config_preset,
    save_config_preset,
)
from services.ai_client import device_context_block_for_ai, get_openai_client

bp = Blueprint("config_wizard", __name__)

CONFIG_WIZARD_SYSTEM = (
    "You are an assistant for the device configuration wizard. "
    "The user is configuring a device (Meshtastic, MeshCore, or Launcher firmware) either before or after flashing. "
    "Help with region choice (RF compliance), device name, channel/LoRa settings, and any step-specific questions. "
    "Be concise; suggest values when relevant (e.g. region for their location, safe TX power). "
)


@bp.route("/api/config-wizard/context")
def api_config_wizard_context():
    try:
        return jsonify(get_config_wizard_context())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/config-wizard/presets")
def api_config_wizard_presets():
    device_id = (request.args.get("device_id") or "").strip()
    firmware = (request.args.get("firmware") or "").strip()
    if not device_id or not firmware:
        return jsonify({"presets": [], "error": "device_id and firmware required"})
    return jsonify({"presets": list_config_presets(device_id, firmware)})


@bp.route("/api/config-wizard/presets", methods=["POST"])
def api_config_wizard_save_preset():
    data = request.get_json() or request.form or {}
    device_id = (data.get("device_id") or "").strip()
    firmware = (data.get("firmware") or "").strip()
    preset_name = (data.get("preset_name") or data.get("name") or "preset").strip()
    options = data.get("options") or {}
    if not device_id or not firmware:
        return jsonify({"success": False, "error": "device_id and firmware required"}), 400
    ok, path_or_err = save_config_preset(device_id, firmware, preset_name, options)
    if ok:
        return jsonify({"success": True, "path": path_or_err})
    return jsonify({"success": False, "error": path_or_err}), 400


@bp.route("/api/config-wizard/presets/<preset_name>")
def api_config_wizard_load_preset(preset_name):
    device_id = (request.args.get("device_id") or "").strip()
    firmware = (request.args.get("firmware") or "").strip()
    if not device_id or not firmware:
        return jsonify({"error": "device_id and firmware required"}), 400
    ok, data_or_err = load_config_preset(device_id, firmware, preset_name)
    if not ok:
        return jsonify({"error": data_or_err}), 404
    return jsonify(data_or_err)


@bp.route("/api/config-wizard/chat", methods=["POST"])
def api_config_wizard_chat():
    data = request.get_json() or {}
    message = (data.get("message") or "").strip()
    step = (data.get("step") or "").strip()
    device_id = (data.get("device_id") or "").strip()
    firmware = (data.get("firmware") or "").strip()
    options = data.get("options") or {}
    if not message:
        return jsonify({"error": "message required"}), 400
    system = CONFIG_WIZARD_SYSTEM
    if step or device_id or firmware or options:
        system += "\n\nCurrent wizard state: step=%s, device_id=%s, firmware=%s. Options so far: %s" % (
            step or "—",
            device_id or "—",
            firmware or "—",
            json.dumps(options)[:500],
        )
    device_block = device_context_block_for_ai()
    if device_block:
        system += "\n\n--- Device context (connected device logs, historical logs, live status) ---\n" + device_block[:4000]
    messages = [{"role": "system", "content": system}, {"role": "user", "content": message}]
    if get_openai_api_key():
        try:
            client = get_openai_client()
            resp = client.chat.completions.create(
                model=get_openai_model(),
                messages=messages,
                max_tokens=500,
            )
            reply = (resp.choices[0].message.content or "").strip()
        except Exception as e:
            reply = f"(AI error: {e})"
    else:
        reply = "Set an API key in AI settings to use wizard assist."
    return jsonify({"reply": reply})
