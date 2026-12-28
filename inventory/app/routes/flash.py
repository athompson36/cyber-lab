"""Flash, backup, restore, firmware release download, and synchronous/async SSE build routes."""
from __future__ import annotations

import os
import re
import tempfile
import time

from flask import Blueprint, Response, jsonify, request, send_file, stream_with_context

import config as config_module
from debug_ops import serial_get_buffer, serial_is_active, serial_stop
import flash_ops
from services import build_jobs, fleet_store

bp = Blueprint("flash", __name__)


def _infer_firmware_id(path_arg: str) -> str | None:
    """Infer firmware_id (meshcore, meshtastic, launcher, etc.) from artifact path."""
    low = (path_arg or "").lower()
    for fw in ("meshcore", "meshtastic", "launcher", "lumari_watch", "bruce"):
        if f"/{fw}/" in low or low.startswith(f"{fw}/") or fw in os.path.basename(low):
            return fw
    return None


def _safe_record_flash(
    *,
    device_id: str,
    firmware_id: str | None = None,
    flash_method: str = "usb_direct",
    port: str = "",
    success: bool = True,
    message: str = "",
) -> None:
    try:
        fleet_store.record_flash_event(
            device_id=device_id,
            firmware_id=firmware_id,
            flash_method=flash_method,
            port=port,
            success=success,
            message=message,
        )
    except Exception:
        pass


def _flash_error_message(raw: str) -> str:
    """Strip ANSI codes and return a clear message for common serial/esptool errors."""
    if not raw:
        return "Unknown error"
    s = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    s = s.replace("\r", " ").replace("\n", " ").strip()
    low = s.lower()
    if "port is busy" in low or "resource temporarily unavailable" in low or "could not exclusively lock" in low:
        return "Port is busy or in use. Stop watching the board and close any other app using the port, then try again."
    if "no serial data received" in low or "failed to connect" in low:
        return "Could not connect to device. Put the board in bootloader mode (hold BOOT, press RESET, release BOOT), then try again. Also try Refresh & detect devices — the port may have changed."
    if ("could not open" in low or "doesn't exist" in low or "no such file" in low) and "port" in low:
        return "Port not found — device may have disconnected or the port changed after a reset. Click Refresh & detect devices and try again."
    if s.strip().lower() == "timeout":
        return "Backup timed out. Full flash can take 20+ minutes; try again or use a smaller backup (e.g. App partition only)."
    return s[:400] if len(s) > 400 else s


def _release_port(port: str, wait_longer: bool = False) -> None:
    """Release a serial port: stop Serial Monitor if active, kill stale esptool, wait briefly."""
    if serial_is_active():
        serial_stop()
    flash_ops._kill_esptool_on_port(port)
    time.sleep(2.0 if wait_longer else 1.0)


def _resolve_safe_flash_bin_path(path_arg: str) -> str | None:
    """Resolve a user-supplied .bin path safely inside ARTIFACTS_DIR (prevents path traversal)."""
    rel = (path_arg or "").strip().lstrip("/")
    if not rel or not rel.lower().endswith(".bin"):
        return None
    try:
        artifacts_real = os.path.realpath(config_module.ARTIFACTS_DIR)
        full = os.path.realpath(os.path.join(config_module.REPO_ROOT, rel))
    except OSError:
        return None
    if not full.startswith(artifacts_real + os.sep):
        return None
    return full if os.path.isfile(full) else None


@bp.route("/api/flash/ports")
def api_flash_ports():
    """List serial ports. Query ?detect=1 to auto-detect chip on each port."""
    try:
        if request.args.get("detect") == "1":
            ports = flash_ops.list_serial_ports_with_detection(timeout_per_port=4)
        else:
            ports = flash_ops.list_serial_ports()
            # A board that's being watched can't be asked who it is, but it hasn't left since it last answered.
            if serial_is_active():
                watched = serial_get_buffer()[1]
                ports = [{**p, "mac": flash_ops.last_mac(p["port"])} if p["port"] == watched else p for p in ports]
        payload: dict = {"ports": ports}
        if config_module.REPO_ROOT == "/workspace" and not ports:
            payload["in_container_no_usb"] = True
        return jsonify(payload)
    except Exception as e:
        return jsonify({"error": str(e), "ports": []}), 500


@bp.route("/api/flash/devices")
def api_flash_devices():
    """List devices supported for flash/backup."""
    r = jsonify({"devices": flash_ops.get_flash_devices()})
    r.headers["Cache-Control"] = "no-store, no-cache"
    return r


@bp.route("/api/flash/artifacts")
def api_flash_artifacts():
    """List firmware artifacts and backups."""
    firmware = (request.args.get("firmware") or "").strip().lower()
    if firmware and firmware not in config_module.FIRMWARE_TARGETS:
        firmware = ""
    try:
        return jsonify({"files": flash_ops.list_artifacts_and_backups(firmware_filter=firmware or None)})
    except Exception as e:
        return jsonify({"error": str(e), "files": []}), 500


@bp.route("/api/flash/build-config")
def api_flash_build_config():
    try:
        return jsonify({"builds": flash_ops.get_build_config()})
    except Exception as e:
        return jsonify({"error": str(e), "builds": []}), 500


@bp.route("/api/flash/patches")
def api_flash_patches():
    device_id = (request.args.get("device_id") or "").strip()
    firmware_id = (request.args.get("firmware_id") or "").strip()
    if not device_id or not firmware_id:
        return jsonify({"patches": []})
    try:
        return jsonify({"patches": flash_ops.list_patches(device_id, firmware_id)})
    except Exception as e:
        return jsonify({"error": str(e), "patches": []}), 500


def _parse_build_request_params(data: dict) -> dict:
    patch_paths = data.get("patch_paths")
    if isinstance(patch_paths, str):
        patch_paths = [p.strip() for p in patch_paths.split(",") if p.strip()]
    elif not isinstance(patch_paths, list):
        patch_paths = []
    patch_paths = [p.strip() for p in patch_paths if p and isinstance(p, str)]
    try:
        timeout = int(data.get("timeout") or 600)
    except (TypeError, ValueError):
        timeout = 600
    timeout = max(60, min(3600, timeout))
    return {
        "device_id": (data.get("device_id") or "").strip(),
        "firmware_id": (data.get("firmware_id") or "").strip(),
        "env_name": (data.get("env_name") or "").strip(),
        "patch_paths": patch_paths,
        "clean": bool(data.get("clean")),
        "verbose": bool(data.get("verbose")),
        "timeout": timeout,
        "flash_after": bool(data.get("flash_after")),
        "port": (data.get("port") or "").strip(),
        "flash_device_id": (data.get("flash_device_id") or data.get("device_id") or "").strip(),
        "expected_mac": (data.get("expected_mac") or "").strip().lower(),
    }


@bp.route("/api/flash/build", methods=["POST"])
def api_flash_build():
    """Synchronous firmware build (backwards-compatible)."""
    params = _parse_build_request_params(request.get_json() or request.form or {})
    if not params["device_id"] or not params["firmware_id"]:
        return jsonify({"success": False, "error": "device_id and firmware_id required"}), 400
    try:
        ok, path_or_err = flash_ops.build_firmware(
            params["device_id"],
            params["firmware_id"],
            params["env_name"],
            patch_paths=params["patch_paths"],
            timeout=params["timeout"],
            clean=params["clean"],
            verbose=params["verbose"],
        )
        if not ok:
            return jsonify({"success": False, "error": path_or_err}), 500
        if params["flash_after"] and params["port"] and params["flash_device_id"]:
            abs_path = os.path.join(config_module.REPO_ROOT, path_or_err)
            if not os.path.isfile(abs_path):
                return jsonify({"success": True, "path": path_or_err, "error": "Built but flash file not found"}), 500
            if params["expected_mac"]:
                flash_ops.detect_chip_on_port(params["port"], timeout=5)
                actual_mac = (flash_ops.last_mac(params["port"]) or "").lower()
                if not actual_mac or actual_mac != params["expected_mac"]:
                    return jsonify({
                        "success": True,
                        "path": path_or_err,
                        "flashed": False,
                        "flash_error": f"Different board detected on {params['port']} (expected MAC {params['expected_mac']}, got {actual_mac or 'none'}); flashing cancelled for safety.",
                    })
            inferred_addr = flash_ops.flash_addr_from_contents(abs_path)
            if not inferred_addr:
                return jsonify({
                    "success": True,
                    "path": path_or_err,
                    "flashed": False,
                    "flash_error": "Built file does not look like a valid ESP32 firmware image; refusing to overwrite bootloader at 0x0.",
                })
            flashed_ok, flash_msg = flash_ops.flash_firmware(params["port"], params["flash_device_id"], abs_path, inferred_addr)
            _safe_record_flash(
                device_id=params["flash_device_id"],
                firmware_id=params["firmware_id"],
                flash_method="build_and_flash",
                port=params["port"],
                success=flashed_ok,
                message=flash_msg or ("Flash complete" if flashed_ok else "Flash failed"),
            )
            if not flashed_ok:
                return jsonify({"success": True, "path": path_or_err, "flashed": False, "flash_error": flash_msg})
            return jsonify({"success": True, "path": path_or_err, "flashed": True})
        return jsonify({"success": True, "path": path_or_err})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:300]}), 500


@bp.route("/api/flash/build/start", methods=["POST"])
def api_flash_build_start():
    """Start an asynchronous containerized firmware build job and return job_id for SSE log streaming."""
    params = _parse_build_request_params(request.get_json() or request.form or {})
    if not params["device_id"] or not params["firmware_id"]:
        return jsonify({"success": False, "error": "device_id and firmware_id required"}), 400
    ok, job_or_err = build_jobs.start_build_job(**params)
    if not ok:
        return jsonify({"success": False, "error": job_or_err}), 400
    return jsonify({"success": True, "job": job_or_err.to_dict(include_logs=False)}), 202


@bp.route("/api/flash/build/jobs", methods=["GET"])
def api_flash_build_jobs():
    """List recent asynchronous build jobs."""
    return jsonify({"jobs": build_jobs.list_build_jobs()})


@bp.route("/api/flash/build/jobs/<job_id>", methods=["GET"])
def api_flash_build_job_detail(job_id):
    """Get build job status and logs."""
    job = build_jobs.get_build_job(job_id)
    if not job:
        return jsonify({"error": "Build job not found"}), 404
    return jsonify({"job": job.to_dict(include_logs=True)})


@bp.route("/api/flash/build/jobs/<job_id>/stream", methods=["GET"])
def api_flash_build_job_stream(job_id):
    """Stream live build logs and completion status via Server-Sent Events (SSE)."""
    job = build_jobs.get_build_job(job_id)
    if not job:
        return jsonify({"error": "Build job not found"}), 404
    return Response(
        stream_with_context(build_jobs.stream_build_job(job)),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@bp.route("/api/flash/download-release", methods=["POST"])
def api_flash_download_release():
    data = request.get_json() or request.form or {}
    owner = (data.get("owner") or "").strip()
    repo = (data.get("repo") or "").strip()
    tag = (data.get("tag") or "").strip() or None
    device_id = (data.get("device_id") or "").strip() or None
    firmware_id = (data.get("firmware_id") or "").strip() or None
    asset_filter = (data.get("asset_filter") or "").strip() or None
    if not owner or not repo:
        return jsonify({"success": False, "error": "owner and repo required"}), 400
    try:
        ok, path_or_err = flash_ops.download_release_firmware(
            owner=owner,
            repo=repo,
            tag=tag,
            device_id=device_id,
            firmware_id=firmware_id,
            asset_filter=asset_filter,
        )
        if ok:
            return jsonify({"success": True, "path": path_or_err})
        return jsonify({"success": False, "error": path_or_err}), 500
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:300]}), 500


@bp.route("/api/flash/backup", methods=["POST"])
def api_flash_backup():
    data = request.get_json() or request.form or {}
    port = (data.get("port") or request.form.get("port") or "").strip()
    device_id = (data.get("device_id") or request.form.get("device_id") or "").strip()
    backup_type = (data.get("backup_type") or request.form.get("backup_type") or "full").strip().lower()
    backup_name = (data.get("name") or request.form.get("name") or "").strip() or None
    if not port or not device_id:
        return jsonify({"error": "port and device_id required"}), 400
    _release_port(port, wait_longer=(backup_type == "full"))
    ok, path_or_err, _ = flash_ops.backup_flash(port, device_id, backup_type, name=backup_name)
    for _ in range(2 if backup_type == "full" else 1):
        if not ok and path_or_err and ("busy" in path_or_err.lower() or "temporarily unavailable" in path_or_err.lower() or "exclusively lock" in path_or_err.lower()):
            time.sleep(2.5 if backup_type == "full" else 1.5)
            ok, path_or_err, _ = flash_ops.backup_flash(port, device_id, backup_type, name=backup_name)
        else:
            break
    if not ok and path_or_err and ("busy" in path_or_err.lower() or "temporarily unavailable" in path_or_err.lower() or "exclusively lock" in path_or_err.lower()):
        alt = flash_ops.get_alternate_port(port)
        if alt:
            _release_port(alt, wait_longer=(backup_type == "full"))
            time.sleep(1.0)
            ok, path_or_err, _ = flash_ops.backup_flash(alt, device_id, backup_type, name=backup_name)
    if not ok:
        _safe_record_flash(
            device_id=device_id,
            firmware_id=None,
            flash_method=f"backup_{backup_type}",
            port=port,
            success=False,
            message=_flash_error_message(path_or_err),
        )
        return jsonify({"error": _flash_error_message(path_or_err)}), 500
    if not os.path.isfile(path_or_err):
        return jsonify({"error": "Backup file not created"}), 500
    _safe_record_flash(
        device_id=device_id,
        firmware_id=None,
        flash_method=f"backup_{backup_type}",
        port=port,
        success=True,
        message=os.path.basename(path_or_err),
    )
    return send_file(
        path_or_err,
        as_attachment=True,
        download_name=os.path.basename(path_or_err),
        mimetype="application/octet-stream",
    )


@bp.route("/api/flash/backup/progress")
def api_flash_backup_progress():
    return jsonify(flash_ops.get_backup_progress())


@bp.route("/api/flash/restore", methods=["POST"])
def api_flash_restore():
    port = (request.form.get("port") or "").strip()
    device_id = (request.form.get("device_id") or "").strip()
    path_arg = (request.form.get("path") or "").strip()
    addr = (request.form.get("addr") or "").strip()
    if not port or not device_id:
        return jsonify({"error": "port and device_id required"}), 400
    _release_port(port)
    bin_path = None
    used_temp = False
    if path_arg:
        bin_path = _resolve_safe_flash_bin_path(path_arg)
        if not bin_path:
            return jsonify({"error": f"File not found or not under artifacts: {path_arg}"}), 400
    elif "file" in request.files:
        f = request.files["file"]
        if f.filename and f.filename.endswith(".bin"):
            fd, bin_path = tempfile.mkstemp(suffix=".bin")
            os.close(fd)
            f.save(bin_path)
            used_temp = True
        else:
            return jsonify({"error": "Upload a .bin file"}), 400
    else:
        return jsonify({"error": "Provide path or upload file"}), 400
    try:
        if not addr:
            addr = flash_ops.flash_addr_from_contents(bin_path) or ""
        if not addr:
            return jsonify({"success": False, "error": "File does not look like a valid ESP32 backup image (refusing to overwrite bootloader at 0x0)."}), 400
        ok, msg = flash_ops.restore_flash(port, device_id, bin_path, addr)
        if not ok and msg and ("busy" in msg.lower() or "temporarily unavailable" in msg.lower() or "exclusively lock" in msg.lower()):
            alt = flash_ops.get_alternate_port(port)
            if alt:
                _release_port(alt)
                time.sleep(1.0)
                ok, msg = flash_ops.restore_flash(alt, device_id, bin_path, addr)
        _safe_record_flash(
            device_id=device_id,
            firmware_id=_infer_firmware_id(path_arg),
            flash_method=f"restore@{addr}",
            port=port,
            success=bool(ok),
            message=(msg or "Restore complete") if ok else _flash_error_message(msg),
        )
        if ok:
            return jsonify({"success": True, "message": msg or "Restore complete"})
        return jsonify({"success": False, "error": _flash_error_message(msg)}), 500
    finally:
        if used_temp and bin_path and os.path.isfile(bin_path):
            try:
                os.remove(bin_path)
            except OSError:
                pass


@bp.route("/api/flash/flash", methods=["POST"])
def api_flash_flash():
    port = (request.form.get("port") or "").strip()
    device_id = (request.form.get("device_id") or "").strip()
    path_arg = (request.form.get("path") or "").strip()
    addr = (request.form.get("addr") or "").strip()
    if not port or not device_id:
        return jsonify({"error": "port and device_id required"}), 400
    _release_port(port)
    bin_path = None
    used_temp = False
    if path_arg:
        bin_path = _resolve_safe_flash_bin_path(path_arg)
        if not bin_path:
            return jsonify({"error": f"File not found or not under artifacts: {path_arg}"}), 400
    elif "file" in request.files:
        f = request.files["file"]
        if f.filename and f.filename.endswith(".bin"):
            fd, bin_path = tempfile.mkstemp(suffix=".bin")
            os.close(fd)
            f.save(bin_path)
            used_temp = True
        else:
            return jsonify({"error": "Upload a .bin file"}), 400
    else:
        return jsonify({"error": "Provide path or upload file"}), 400
    try:
        if not addr:
            addr = flash_ops.flash_addr_from_contents(bin_path) or ""
        if not addr:
            return jsonify({"success": False, "error": "File does not look like a valid ESP32 firmware image (refusing to overwrite bootloader at 0x0)."}), 400
        ok, msg = flash_ops.flash_firmware(port, device_id, bin_path, addr)
        if not ok and msg and ("busy" in msg.lower() or "temporarily unavailable" in msg.lower() or "exclusively lock" in msg.lower()):
            alt = flash_ops.get_alternate_port(port)
            if alt:
                _release_port(alt)
                time.sleep(1.0)
                ok, msg = flash_ops.flash_firmware(alt, device_id, bin_path, addr)
        _safe_record_flash(
            device_id=device_id,
            firmware_id=_infer_firmware_id(path_arg),
            flash_method=f"usb_direct@{addr}",
            port=port,
            success=bool(ok),
            message=(msg or "Flash complete") if ok else _flash_error_message(msg),
        )
        if ok:
            return jsonify({"success": True, "message": msg or "Flash complete"})
        return jsonify({"success": False, "error": _flash_error_message(msg)}), 500
    finally:
        if used_temp and bin_path and os.path.isfile(bin_path):
            try:
                os.remove(bin_path)
            except OSError:
                pass


@bp.route("/api/flash/file", methods=["DELETE"])
def api_flash_delete_file():
    data = request.get_json() or {}
    path_arg = (data.get("path") or request.args.get("path") or "").strip()
    allow_artifact = bool(data.get("allow_artifact") or request.args.get("allow_artifact") == "1")
    if not path_arg:
        return jsonify({"error": "path required"}), 400
    ok, err = flash_ops.delete_artifact_or_backup(path_arg, allow_artifact=allow_artifact)
    if ok:
        return jsonify({"success": True, "message": "File deleted"})
    return jsonify({"success": False, "error": err or "Delete failed"}), 400
