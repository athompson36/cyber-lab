"""OTA staging channels (beta/stable), promotion, rollback, and upstream firmware tracker routes (Phase 2.5)."""
from __future__ import annotations

import importlib.util
import os

from flask import Blueprint, jsonify, request

import config as config_module
from services import ota_service

bp = Blueprint("ota", __name__)


def _load_upstream_checker():
    """Dynamically load scripts/check-meshcore-upstream.py without mutating sys.path."""
    script_path = os.path.join(config_module.REPO_ROOT, "scripts", "check-meshcore-upstream.py")
    if not os.path.isfile(script_path):
        return None
    spec = importlib.util.spec_from_file_location("check_meshcore_upstream", script_path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@bp.route("/api/ota/channels", methods=["GET"])
def api_ota_channels():
    """Return current OTA staging channels (beta, stable) and release manifests."""
    try:
        return jsonify(ota_service.list_channels())
    except Exception as e:
        return jsonify({"error": str(e), "channels": {}}), 500


@bp.route("/api/ota/stage", methods=["POST"])
def api_ota_stage():
    """Stage a compiled artifact from artifacts/ into an OTA channel (beta or stable)."""
    data = request.get_json() or request.form or {}
    ok, res = ota_service.stage_artifact(
        device_id=(data.get("device_id") or "").strip(),
        firmware_id=(data.get("firmware_id") or "").strip(),
        artifact_rel_path=(data.get("path") or data.get("artifact_path") or "").strip(),
        channel=(data.get("channel") or "beta").strip(),
        version=(data.get("version") or "").strip() or None,
        notes=(data.get("notes") or "").strip(),
    )
    if ok:
        return jsonify({"success": True, "manifest": res}), 201
    return jsonify({"success": False, "error": res}), 400


@bp.route("/api/ota/promote", methods=["POST"])
def api_ota_promote():
    """Promote active firmware release between channels (default: beta -> stable) with SHA-256 verification."""
    data = request.get_json() or request.form or {}
    ok, res = ota_service.promote_release(
        device_id=(data.get("device_id") or "").strip(),
        firmware_id=(data.get("firmware_id") or "").strip(),
        from_channel=(data.get("from_channel") or "beta").strip(),
        to_channel=(data.get("to_channel") or "stable").strip(),
        notes=(data.get("notes") or "").strip(),
    )
    if ok:
        return jsonify({"success": True, "manifest": res})
    return jsonify({"success": False, "error": res}), 400


@bp.route("/api/ota/rollback", methods=["POST"])
def api_ota_rollback():
    """Roll a channel back to its previous verified release without deleting staged binaries."""
    data = request.get_json() or request.form or {}
    ok, res = ota_service.rollback_channel(
        device_id=(data.get("device_id") or "").strip(),
        firmware_id=(data.get("firmware_id") or "").strip(),
        channel=(data.get("channel") or "stable").strip(),
        target_version=(data.get("target_version") or "").strip() or None,
    )
    if ok:
        return jsonify({"success": True, "manifest": res})
    return jsonify({"success": False, "error": res}), 400


@bp.route("/api/ota/upstream-status", methods=["GET"])
def api_ota_upstream_status():
    """Check local submodule commits, overlay patch apply status, and MeshCore MC1-MC7 roadmap."""
    offline_param = (request.args.get("offline") or "1").strip().lower()
    offline = offline_param not in ("0", "false", "no")
    try:
        mod = _load_upstream_checker()
        if mod is None:
            return jsonify({"error": "Upstream check script not found"}), 500
        return jsonify(mod.check_upstream_status(offline=offline))
    except Exception as e:
        return jsonify({"error": str(e)}), 500
