"""Workspace AI webcam stream, detections, baseline calibration, procedures, and chat routes."""
from __future__ import annotations

import json

from flask import Blueprint, Response, jsonify, request, stream_with_context

from config import get_openai_api_key, get_openai_model
from services import workspace_state as ws
from services.ai_client import get_openai_client
from services.db import get_db

bp = Blueprint("workspace", __name__)


@bp.route("/api/workspace/cameras")
def api_workspace_cameras():
    return jsonify(ws.list_cameras())


@bp.route("/api/workspace/chat", methods=["POST"])
def api_workspace_chat():
    """Chat with the Workspace lab assistant (detections + inventory hint + procedure generation)."""
    data = request.get_json() or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "message required", "reply": ""}), 400
    if not get_openai_api_key():
        return jsonify({"error": "OpenAI API key required. Set it in Settings.", "reply": ""}), 400

    system = (
        "You are a lab assistant for a hardware workspace. The user may ask about objects on the bench "
        "or ask for help with a task (e.g. flashing a device, finding a tool). Answer briefly and helpfully."
    )
    detections = ws.get_latest_detections()
    if detections:
        classes = [d.get("class", "?") for d in detections[:15]]
        system += f" Currently visible (from camera): {', '.join(classes)}."
    system += " The lab has an inventory of boards, tools, components, and accessories; you can suggest the user check the inventory for specific items."

    msg_lower = message.lower()
    if ("what" in msg_lower and ("that" in msg_lower or "this" in msg_lower or "is this" in msg_lower)) or "tell me about" in msg_lower:
        try:
            conn = get_db()
            if conn:
                q = message.strip()[:50].replace("?", "").strip()
                if not q and detections:
                    q = ", ".join(d.get("class", "") for d in detections[:5])
                if not q:
                    q = "board tool"
                pattern = f"%{q}%"
                rows = conn.execute(
                    "SELECT id, name, category FROM items WHERE (name LIKE ? OR part_number LIKE ? OR notes LIKE ?) LIMIT 3",
                    [pattern, pattern, pattern],
                ).fetchall()
                if rows:
                    matches = ", ".join([f"{r[1]} (id: {r[0]})" for r in rows])
                    system += f" Inventory matches that might be relevant: {matches}. You can say e.g. 'This might be the X from your inventory.'"
        except Exception:
            pass
    system += (
        " If the user asks for step-by-step instructions (e.g. 'help me flash the T-Beam', 'how do I set up...'), "
        "reply with ONLY a JSON array of steps, no other text. Format: [{\"step_index\": 1, \"text\": \"short instruction\", \"focus_keyword\": \"cable\"}, ...]. "
        "Use focus_keyword for the object to highlight (e.g. cable, board, phone). Otherwise reply with normal helpful text."
    )

    try:
        client = get_openai_client()
        response = client.chat.completions.create(
            model=get_openai_model(),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": message},
            ],
            max_tokens=500,
        )
        reply = (response.choices[0].message.content or "").strip()
        steps = []
        if reply.strip().startswith("["):
            try:
                parsed = json.loads(reply)
                if isinstance(parsed, list) and parsed:
                    steps = [
                        {
                            "step_index": int(s.get("step_index", i + 1)),
                            "text": str(s.get("text", "")),
                            "focus_keyword": str(s.get("focus_keyword", "")).strip() or None,
                        }
                        for i, s in enumerate(parsed)
                        if isinstance(s, dict)
                    ]
                    if steps:
                        ws.set_procedure_steps(steps)
            except (json.JSONDecodeError, TypeError):
                pass
        return jsonify({"reply": reply, "steps": steps})
    except Exception as e:
        return jsonify({"error": str(e)[:200], "reply": ""}), 500


@bp.route("/api/workspace/procedure", methods=["GET"])
def api_workspace_procedure():
    steps, current_index = ws.get_procedure_state()
    return jsonify({"steps": steps, "current_index": current_index})


@bp.route("/api/workspace/procedure/step", methods=["POST"])
def api_workspace_procedure_step():
    data = request.get_json() or {}
    index = data.get("index", 0)
    try:
        current = ws.set_current_step_index(int(index))
    except (TypeError, ValueError):
        _, current = ws.get_procedure_state()
    return jsonify({"current_index": current})


@bp.route("/api/workspace/detections")
def api_workspace_detections():
    return jsonify({"detections": ws.get_latest_detections()})


@bp.route("/api/workspace/baseline")
def api_workspace_baseline():
    return jsonify({"classes": sorted(ws.baseline_classes())})


@bp.route("/api/workspace/calibrate", methods=["POST"])
def api_workspace_calibrate():
    ok, payload, status = ws.calibrate_baseline(device=0)
    if not ok:
        return jsonify({"error": payload}), status
    return jsonify({"baseline": payload})


@bp.route("/api/workspace/stream")
def api_workspace_stream():
    """MJPEG stream from server webcam. ?overlay=1 draws detection boxes; ?flip=1 flips 180 deg."""
    try:
        device = int(request.args.get("device", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid device index"}), 400
    overlay = request.args.get("overlay", "0") == "1"
    flip_video = request.args.get("flip", "1") == "1"
    try:
        import cv2  # noqa: F401
    except ImportError:
        return jsonify({"error": "opencv not installed"}), 503
    ok, _ = ws.ensure_camera(device)
    if not ok:
        return jsonify({"error": "No camera found at device " + str(device)}), 503
    return Response(
        stream_with_context(ws.gen_workspace_frames(overlay=overlay, flip_video=flip_video)),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )
