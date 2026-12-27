"""Desk projection mapping routes: /projection fullscreen view, homography calibration, annotations, and live SSE (Task 3.5)."""
from __future__ import annotations

import json
import time

from flask import Blueprint, Response, jsonify, render_template, request, stream_with_context

from services import projection_service as proj
from services.ai_client import sse_event

bp = Blueprint("projection", __name__)


@bp.route("/projection")
def projection_view():
    """Fullscreen dark-background desk projection overlay view (L17 Phase 2)."""
    return render_template("projection.html")


@bp.route("/api/projection/state", methods=["GET"])
def api_projection_state():
    return jsonify(proj.get_projection_snapshot())


@bp.route("/api/projection/calibrate", methods=["POST"])
def api_projection_calibrate():
    data = request.get_json() or {}
    camera_points = data.get("camera_points")
    projector_points = data.get("projector_points")
    resolution = data.get("projector_resolution")
    if not isinstance(camera_points, list) or not isinstance(projector_points, list):
        return jsonify({"success": False, "error": "camera_points and projector_points (4 [x,y] pairs each) required"}), 400
    ok, res = proj.save_calibration(
        camera_points=camera_points,
        projector_points=projector_points,
        projector_resolution=resolution,
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "calibration": res})


@bp.route("/api/projection/reset", methods=["POST"])
def api_projection_reset():
    cal = proj.reset_calibration()
    return jsonify({"success": True, "calibration": cal})


@bp.route("/api/projection/highlight", methods=["POST"])
def api_projection_highlight():
    data = request.get_json() or {}
    cal = proj.update_projection_options(
        enabled=data.get("enabled"),
        theme=data.get("theme"),
        highlight_keyword=data.get("highlight_keyword"),
    )
    return jsonify({"success": True, "calibration": cal})


@bp.route("/api/projection/annotations", methods=["POST", "DELETE"])
def api_projection_annotations():
    if request.method == "DELETE":
        ann_id = (request.args.get("id") or "").strip() or None
        remaining = proj.clear_annotations(ann_id)
        return jsonify({"success": True, "annotations": remaining})
    data = request.get_json() or {}
    try:
        x = float(data.get("x", 0.5))
        y = float(data.get("y", 0.5))
    except (TypeError, ValueError):
        return jsonify({"error": "x and y must be numeric (0..1)"}), 400
    ann = proj.add_annotation(
        label=str(data.get("label") or "Marker"),
        x=x,
        y=y,
        color=str(data.get("color") or "#00ff88"),
        space=str(data.get("space") or "projector"),
    )
    return jsonify({"success": True, "annotation": ann}), 201


@bp.route("/api/projection/stream", methods=["GET"])
def api_projection_stream():
    """SSE stream pushing projected detections, step highlights, and annotations to /projection."""
    max_events_arg = request.args.get("max_events")
    max_events = int(max_events_arg) if (max_events_arg and max_events_arg.isdigit()) else None

    def _gen():
        last_payload = None
        sent = 0
        while True:
            snap = proj.get_projection_snapshot()
            serialized = json.dumps(snap, sort_keys=True)
            if serialized != last_payload:
                last_payload = serialized
                yield sse_event(snap)
                sent += 1
            else:
                yield sse_event({"heartbeat": True})
                sent += 1
            if max_events is not None and sent >= max_events:
                return
            time.sleep(0.25)

    return Response(
        stream_with_context(_gen()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
