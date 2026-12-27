"""Workspace AI v2 routes: broadcaster stream, settings, models, inventory-matched detections, persisted procedures, and chat."""
from __future__ import annotations

import json

from flask import Blueprint, Response, jsonify, request, stream_with_context

from config import get_openai_api_key, get_openai_model
from services import workspace_state as ws
from services.ai_client import get_openai_client
from services.db import get_db
import vision_ops

bp = Blueprint("workspace", __name__)


@bp.route("/api/workspace/cameras")
def api_workspace_cameras():
    return jsonify(ws.list_cameras())


@bp.route("/api/workspace/status")
def api_workspace_status():
    """Return VisionBroadcaster live stats, active settings, and model info."""
    return jsonify({
        "broadcaster": ws.get_broadcaster_status(),
        "settings": ws.get_workspace_settings(),
    })


@bp.route("/api/workspace/settings", methods=["GET", "POST"])
def api_workspace_settings():
    """Get or update persisted Workspace camera rotation, FPS, model, and confidence settings."""
    if request.method == "GET":
        return jsonify({"settings": ws.get_workspace_settings()})
    data = request.get_json() or {}
    ok, res = ws.save_workspace_settings(data)
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "settings": res})


@bp.route("/api/workspace/models", methods=["GET"])
def api_workspace_models():
    """List built-in and custom trained YOLOv8 models under models/vision/."""
    return jsonify({
        "models": vision_ops.list_available_models(),
        "active": vision_ops.get_model_info(),
    })


@bp.route("/api/workspace/chat", methods=["POST"])
def api_workspace_chat():
    """Chat with the Workspace lab assistant (detections + inventory matches + persisted procedure generation)."""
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
        desc_parts = []
        for d in detections[:15]:
            cls = d.get("class", "?")
            matches = d.get("inventory_matches") or []
            if matches:
                desc_parts.append(f"{cls} (inventory match: {matches[0]['name']})")
            else:
                desc_parts.append(cls)
        system += f" Currently visible (from camera): {', '.join(desc_parts)}."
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
        saved_proc = None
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
                        saved_proc = ws.set_procedure_steps(steps, title=message[:60])
            except (json.JSONDecodeError, TypeError):
                pass
        return jsonify({"reply": reply, "steps": steps, "procedure": saved_proc})
    except Exception as e:
        return jsonify({"error": str(e)[:200], "reply": ""}), 500


@bp.route("/api/workspace/procedure", methods=["GET"])
def api_workspace_procedure():
    proc = ws.get_active_procedure()
    if not proc:
        return jsonify({"id": None, "title": "", "steps": [], "current_index": 0, "completed_steps": []})
    return jsonify(proc)


@bp.route("/api/workspace/procedures", methods=["GET", "POST"])
def api_workspace_procedures():
    """List all persisted Workspace procedures or create a new one."""
    if request.method == "GET":
        return jsonify(ws.list_procedures())
    data = request.get_json() or {}
    steps = data.get("steps") or []
    title = (data.get("title") or "").strip()
    if not isinstance(steps, list) or not steps:
        return jsonify({"error": "non-empty steps list required"}), 400
    proc = ws.save_procedure(steps, title=title, proc_id=data.get("id"), activate=bool(data.get("activate", True)))
    return jsonify({"success": True, "procedure": proc}), 201


@bp.route("/api/workspace/procedures/<proc_id>/activate", methods=["POST"])
def api_workspace_procedure_activate(proc_id: str):
    proc = ws.activate_procedure(proc_id)
    if not proc:
        return jsonify({"error": "Procedure not found"}), 404
    return jsonify({"success": True, "procedure": proc})


@bp.route("/api/workspace/procedures/<proc_id>", methods=["DELETE"])
def api_workspace_procedure_delete(proc_id: str):
    if not ws.delete_procedure(proc_id):
        return jsonify({"error": "Procedure not found"}), 404
    return jsonify({"success": True})


@bp.route("/api/workspace/procedure/step", methods=["POST"])
def api_workspace_procedure_step():
    data = request.get_json() or {}
    index = data.get("index", 0)
    mark_completed = data.get("mark_completed")
    try:
        current = ws.set_current_step_index(int(index), mark_completed=mark_completed)
    except (TypeError, ValueError):
        _, current = ws.get_procedure_state()
    proc = ws.get_active_procedure() or {}
    return jsonify({"current_index": current, "completed_steps": proc.get("completed_steps", [])})


@bp.route("/api/workspace/detections")
def api_workspace_detections():
    return jsonify(ws.get_detection_snapshot())


@bp.route("/api/workspace/baseline")
def api_workspace_baseline():
    return jsonify({"classes": sorted(ws.baseline_classes())})


@bp.route("/api/workspace/calibrate", methods=["POST"])
def api_workspace_calibrate():
    data = request.get_json(silent=True) or {}
    device = data.get("device")
    ok, payload, status = ws.calibrate_baseline(device=int(device) if device is not None else None)
    if not ok:
        return jsonify({"error": payload}), status
    return jsonify({"baseline": payload})


@bp.route("/api/workspace/stream")
def api_workspace_stream():
    """MJPEG stream from shared async VisionBroadcaster. ?overlay=1, ?rotation=0|90|180|270, or ?flip=1."""
    try:
        device = int(request.args.get("device", ws.get_workspace_settings().get("device", 0)))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid device index"}), 400
    overlay = request.args.get("overlay", "0") == "1"
    rotation_arg = request.args.get("rotation")
    rotation_deg = None
    if rotation_arg is not None and rotation_arg != "":
        try:
            rot = int(rotation_arg) % 360
            if rot not in (0, 90, 180, 270):
                return jsonify({"error": "rotation must be 0, 90, 180, or 270"}), 400
            rotation_deg = rot
        except ValueError:
            return jsonify({"error": "Invalid rotation"}), 400
    flip_video = request.args.get("flip", "1") == "1"
    try:
        import cv2  # noqa: F401
    except ImportError:
        return jsonify({"error": "opencv not installed"}), 503
    ok, _ = ws.ensure_camera(device)
    if not ok:
        return jsonify({"error": "No camera found at device " + str(device)}), 503
    return Response(
        stream_with_context(ws.gen_workspace_frames(overlay=overlay, flip_video=flip_video, device=device, rotation_deg=rotation_deg)),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )
