"""Voice Copilot API routes ("Computer" wake word, intent routing, config, history — Task 3.4)."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from services import voice_router
from services.db import get_db

bp = Blueprint("voice", __name__)


@bp.route("/api/voice/status", methods=["GET"])
def api_voice_status():
    return jsonify(voice_router.get_voice_status())


@bp.route("/api/voice/config", methods=["GET", "POST"])
def api_voice_config():
    if request.method == "GET":
        return jsonify({"config": voice_router.get_voice_config()})
    data = request.get_json() or {}
    cfg = voice_router.save_voice_config(data)
    return jsonify({"success": True, "config": cfg})


@bp.route("/api/voice/command", methods=["POST"])
def api_voice_command():
    """Dispatch a voice or text transcript through Cyber-Lab's intent router."""
    data = request.get_json() or {}
    transcript = (data.get("transcript") or data.get("text") or "").strip()
    if not transcript:
        return jsonify({"ok": False, "error": "transcript required"}), 400
    require_ww = bool(data.get("require_wake_word", False))
    source = (data.get("source") or "web").strip()[:32]
    result = voice_router.route_voice_command(
        transcript,
        require_wake_word=require_ww,
        source=source,
        conn=get_db(),
    )
    return jsonify(result)


@bp.route("/api/voice/history", methods=["GET"])
def api_voice_history():
    try:
        limit = int(request.args.get("limit") or 20)
    except ValueError:
        limit = 20
    return jsonify({"history": voice_router.get_voice_history(limit=limit)})
