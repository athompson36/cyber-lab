"""Docker status, container listing, allowlisted start/stop/restart, and lab tools routes."""
from __future__ import annotations

from flask import Blueprint, jsonify

from services import docker_ops

bp = Blueprint("docker", __name__)


@bp.route("/api/docker/status")
def api_docker_status():
    """Docker daemon status and lab images. Never 500: degrades to docker_available=false."""
    try:
        ok, msg = docker_ops.docker_available()
        display_msg = docker_ops.docker_status_message(ok, msg)
        images = docker_ops.docker_images() if ok else []
        return jsonify({
            "docker_available": ok,
            "docker_message": display_msg,
            "images": images,
        })
    except Exception as e:
        return jsonify({
            "docker_available": False,
            "docker_message": str(e)[:200],
            "images": [],
        })


@bp.route("/api/docker/containers")
def api_docker_containers():
    """List lab-related containers (inventory, mcp, platformio)."""
    ok, msg = docker_ops.docker_available()
    if not ok:
        return jsonify({"error": msg, "containers": []}), 503
    return jsonify({"containers": docker_ops.docker_containers()})


@bp.route("/api/docker/containers/<container_id>/<action>", methods=["POST"])
def api_docker_container_action(container_id, action):
    """Start, stop, or restart an allowlisted lab container."""
    if action not in ("start", "stop", "restart"):
        return jsonify({"error": "Invalid action"}), 400
    ok, msg = docker_ops.docker_available()
    if not ok:
        return jsonify({"error": msg}), 503
    success, message = docker_ops.docker_container_action(container_id, action)
    if success:
        return jsonify({"success": True, "message": message})
    status_code = 403 if message and message.startswith("Refused:") else 500
    return jsonify({"success": False, "error": message}), status_code


@bp.route("/api/docker/tools")
def api_docker_tools():
    """Lab tools (Docker images, scripts, docs) and availability."""
    return jsonify(docker_ops.get_docker_tools())
