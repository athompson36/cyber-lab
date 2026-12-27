"""AI settings, path settings, status probes, and setup-help chat routes."""
from __future__ import annotations

import os

from flask import Blueprint, jsonify, request

import config as config_module
from debug_ops import get_debug_context
from services.ai_client import get_openai_client
from services.docker_ops import docker_available

bp = Blueprint("settings", __name__)

SETUP_HELP_SYSTEM_PREFIX = (
    "You are a setup assistant for this lab. Use the following context to answer. "
    "The user can ask for setup recommendations, step-by-step wizard guidance, or explanations of what is acceptable in each area (paths, flash, map tiles, project planning, device registry, Docker). "
    "Be concise and point to the relevant wizard or doc when appropriate.\n\n"
)


def _load_setup_context() -> str:
    path = os.path.join(config_module.REPO_ROOT, "docs", "AGENT_SETUP_CONTEXT.md")
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


@bp.route("/api/settings/ai", methods=["GET"])
def api_settings_ai_get():
    """Return AI settings safe for UI: api_key_set, model, base_url (never the key)."""
    try:
        return jsonify(config_module.get_ai_settings_public())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/settings/ai", methods=["POST"])
def api_settings_ai_post():
    """Update AI settings. Body: api_key (optional, set or '' to clear), model, base_url."""
    data = request.get_json() or {}
    api_key = data.get("api_key") if "api_key" in data else None
    model = data.get("model") if "model" in data else None
    base_url = data.get("base_url") if "base_url" in data else None
    # Prevent API key exfiltration: changing base_url while keeping an existing key requires re-supplying api_key
    if base_url is not None:
        new_base = (base_url or "").strip()
        if new_base and not new_base.startswith(("http://", "https://")):
            return jsonify({"error": "base_url must start with http:// or https://"}), 400
        old_base = config_module.get_openai_base_url()
        if new_base != old_base and config_module.get_openai_api_key() and api_key is None:
            return jsonify({"error": "api_key must be provided (or cleared) when changing base_url"}), 400
    try:
        config_module.save_ai_settings(api_key=api_key, model=model, base_url=base_url)
        return jsonify(config_module.get_ai_settings_public())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/settings/paths", methods=["GET"])
def api_settings_paths_get():
    """Return path settings for UI."""
    try:
        return jsonify(config_module.get_path_settings())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/settings/paths", methods=["POST"])
def api_settings_paths_post():
    """Update path settings."""
    data = request.get_json() or {}
    try:
        config_module.save_path_settings(
            docker_container=data.get("docker_container"),
            frontend_path=data.get("frontend_path"),
            backend_path=data.get("backend_path"),
            database_path=data.get("database_path"),
            mcp_server_path=data.get("mcp_server_path"),
        )
        return jsonify(config_module.get_path_settings())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/settings/ai/status")
def api_settings_ai_status():
    """Return AI API connection status."""
    key = config_module.get_openai_api_key()
    if not key:
        return jsonify({"api_key_set": False, "connected": False, "message": "No API key set"})
    try:
        client = get_openai_client()
        next(iter(client.models.list()), None)
        return jsonify({"api_key_set": True, "connected": True, "message": "Connected"})
    except Exception as e:
        return jsonify({
            "api_key_set": True,
            "connected": False,
            "message": (str(e) or "Connection failed")[:200],
        })


@bp.route("/api/settings/paths/status")
def api_settings_paths_status():
    """Return status for Docker and each configured path."""
    result: dict = {"docker_available": False, "docker_message": "", "paths": {}}
    try:
        ok, msg = docker_available()
        result["docker_available"] = ok
        result["docker_message"] = (msg or "")[:150]
    except Exception as e:
        result["docker_message"] = str(e)[:150]
    paths_config = config_module.get_path_settings()
    for key in ("frontend_path", "backend_path", "database_path", "mcp_server_path"):
        p = (paths_config.get(key) or "").strip()
        entry = {"path": p, "exists": False, "type": None}
        if p:
            if key == "database_path":
                entry["exists"] = os.path.isfile(p)
                entry["type"] = "file"
            else:
                entry["exists"] = os.path.isdir(p)
                entry["type"] = "dir"
        result["paths"][key] = entry
    return jsonify(result)


@bp.route("/api/setup/chat", methods=["POST"])
def api_setup_chat():
    """Chat for setup help using AGENT_SETUP_CONTEXT.md and non-intrusive debug context."""
    data = request.get_json() or {}
    message = (data.get("message") or "").strip()
    history = data.get("history") or []
    if not message:
        return jsonify({"error": "message required"}), 400

    setup_doc = _load_setup_context()
    system_content = SETUP_HELP_SYSTEM_PREFIX + (setup_doc or "Setup context file (docs/AGENT_SETUP_CONTEXT.md) not found.")

    debug_ctx = None
    try:
        debug_ctx = get_debug_context(probe_chip=False)
        debug_block = (
            "\n\n--- Device context (connected device logs, historical logs, live status) ---\n"
            f"Live status: Serial monitor {'active on ' + (debug_ctx.get('serial_port') or '') if debug_ctx.get('serial_active') else 'inactive'}. "
            f"Ports: {debug_ctx.get('ports_summary', 'unknown')}. "
            f"esptool: {'ok' if debug_ctx.get('esptool_ok') else 'missing/failed'} ({debug_ctx.get('esptool_message', '')}). "
        )
        if debug_ctx.get("serial_tail"):
            debug_block += f"\nLive device log (last 80 lines):\n{debug_ctx['serial_tail'][-3000:]}\n"
        if debug_ctx.get("historical_log"):
            debug_block += f"\nHistorical device log (last 150 lines from persistent log):\n{debug_ctx['historical_log'][-4000:]}\n"
        if debug_ctx.get("health_problems"):
            debug_block += f"\nDetected problems: {', '.join(debug_ctx['health_problems'])}. "
            if debug_ctx.get("health_suggestions"):
                debug_block += f"Possible fixes: {'; '.join(debug_ctx['health_suggestions'])}. "
            debug_block += "If the user has not asked something specific, briefly suggest what to do about these problems."
        system_content += debug_block
    except Exception:
        pass

    messages = [{"role": "system", "content": system_content}]
    for h in history[-10:]:
        role = (h.get("role") or "user").strip().lower()
        if role not in ("user", "assistant"):
            role = "user"
        content = (h.get("content") or "").strip()
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    if config_module.get_openai_api_key():
        try:
            client = get_openai_client()
            resp = client.chat.completions.create(
                model=config_module.get_openai_model(),
                messages=messages,
                max_tokens=800,
            )
            reply = (resp.choices[0].message.content or "").strip()
        except Exception as e:
            reply = f"(AI error: {e})"
    else:
        reply = "Set an API key in AI API settings to use setup help."

    payload: dict = {"reply": reply}
    if debug_ctx and debug_ctx.get("health_problems"):
        payload["problems"] = debug_ctx["health_problems"]
        payload["suggestions"] = debug_ctx.get("health_suggestions") or []
    return jsonify(payload)
