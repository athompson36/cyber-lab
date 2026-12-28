"""
Asynchronous containerized firmware build job manager with live SSE log streaming.

Starts builds via scripts/lab-build.sh (platformio-lab / esp-idf-lab containers) in a
background thread, streams stdout/stderr lines to subscribers, and tracks recent jobs.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import config as config_module
from flash_ops import build_firmware, detect_chip_on_port, flash_addr_from_contents, flash_firmware, last_mac
from services.ai_client import sse_event

MAX_STORED_JOBS = 25
MAX_LOG_LINES = 2000


@dataclass
class BuildJob:
    job_id: str
    device_id: str
    firmware_id: str
    env_name: str
    status: str = "queued"  # queued | running | succeeded | failed
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    finished_at: str | None = None
    artifact_path: str | None = None
    flashed: bool | None = None
    flash_error: str | None = None
    error: str | None = None
    logs: list[str] = field(default_factory=list)
    _cond: threading.Condition = field(default_factory=threading.Condition, repr=False)

    def append_log(self, line: str) -> None:
        clean = (line or "").rstrip("\r\n")
        with self._cond:
            if len(self.logs) >= MAX_LOG_LINES:
                self.logs.pop(0)
            self.logs.append(clean)
            self._cond.notify_all()

    def finish(
        self,
        *,
        status: str,
        artifact_path: str | None = None,
        error: str | None = None,
        flashed: bool | None = None,
        flash_error: str | None = None,
    ) -> None:
        with self._cond:
            self.status = status
            self.artifact_path = artifact_path
            self.error = error
            self.flashed = flashed
            self.flash_error = flash_error
            self.finished_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self._cond.notify_all()

    def to_dict(self, include_logs: bool = False) -> dict:
        with self._cond:
            data = {
                "job_id": self.job_id,
                "device_id": self.device_id,
                "firmware_id": self.firmware_id,
                "env_name": self.env_name,
                "status": self.status,
                "created_at": self.created_at,
                "finished_at": self.finished_at,
                "artifact_path": self.artifact_path,
                "flashed": self.flashed,
                "flash_error": self.flash_error,
                "error": self.error,
                "log_count": len(self.logs),
            }
            if include_logs:
                data["logs"] = list(self.logs)
            return data


_jobs_lock = threading.Lock()
_jobs: dict[str, BuildJob] = {}
_job_order: list[str] = []


def _register_job(job: BuildJob) -> None:
    with _jobs_lock:
        _jobs[job.job_id] = job
        _job_order.append(job.job_id)
        while len(_job_order) > MAX_STORED_JOBS:
            old_id = _job_order.pop(0)
            _jobs.pop(old_id, None)


def get_build_job(job_id: str) -> BuildJob | None:
    with _jobs_lock:
        return _jobs.get(job_id)


def list_build_jobs() -> list[dict]:
    with _jobs_lock:
        return [_jobs[jid].to_dict(include_logs=False) for jid in reversed(_job_order) if jid in _jobs]


def _run_container_build_streaming(job: BuildJob, timeout: int) -> tuple[bool, str]:
    """Run scripts/lab-build.sh streaming stdout/stderr line-by-line into job.logs."""
    root = config_module.REPO_ROOT
    script = os.path.join(root, "scripts", "lab-build.sh")
    if not os.path.isfile(script):
        return False, "scripts/lab-build.sh not found"

    safe_env = re.sub(r"[^\w\-]", "_", job.env_name or "default")
    version_tag = f"build_{safe_env}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    cmd = [script, job.device_id, job.firmware_id, job.env_name or "", version_tag]
    job.append_log(f"$ {' '.join(cmd)}")

    proc = subprocess.Popen(
        cmd,
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    deadline = time.monotonic() + timeout
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            job.append_log(line)
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait(timeout=5)
                return False, f"Build timed out after {timeout}s"
        rc = proc.wait(timeout=max(1, int(deadline - time.monotonic())))
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
        return False, f"Build timed out after {timeout}s"

    if rc != 0:
        return False, f"Container build failed (exit {rc})"

    art_dir = os.path.join(config_module.ARTIFACTS_DIR, job.device_id, job.firmware_id, version_tag)
    factory = os.path.join(art_dir, "firmware.factory.bin")
    fw_bin = os.path.join(art_dir, "firmware.bin")
    if os.path.isfile(factory):
        return True, os.path.relpath(factory, root)
    if os.path.isfile(fw_bin):
        return True, os.path.relpath(fw_bin, root)
    return True, os.path.relpath(art_dir, root)


def start_build_job(
    *,
    device_id: str,
    firmware_id: str,
    env_name: str = "",
    patch_paths: list[str] | None = None,
    clean: bool = False,
    verbose: bool = False,
    timeout: int = 600,
    flash_after: bool = False,
    port: str = "",
    flash_device_id: str = "",
    expected_mac: str = "",
    prefer_container: bool = True,
) -> tuple[bool, BuildJob | str]:
    """Validate build target and spawn an asynchronous build job."""
    build_cfg = config_module.BUILD_CONFIG or {}
    if device_id not in build_cfg or firmware_id not in build_cfg[device_id]:
        return False, f"Unknown build target: {device_id}/{firmware_id}"

    cfg = build_cfg[device_id][firmware_id]
    envs = cfg.get("envs") or []
    toolchain = cfg.get("toolchain") or "platformio"
    if toolchain != "idf":
        if not env_name or env_name not in envs:
            env_name = envs[0] if envs else ""

    job = BuildJob(
        job_id=str(uuid.uuid4())[:12],
        device_id=device_id,
        firmware_id=firmware_id,
        env_name=env_name,
    )
    _register_job(job)

    def _worker():
        with job._cond:
            job.status = "running"
            job._cond.notify_all()
        try:
            use_script = prefer_container and not patch_paths and not clean and not verbose
            if use_script:
                ok, path_or_err = _run_container_build_streaming(job, timeout=timeout)
            else:
                job.append_log(f"Running build_firmware({device_id}, {firmware_id}, {env_name})...")
                ok, path_or_err = build_firmware(
                    device_id,
                    firmware_id,
                    env_name,
                    patch_paths=patch_paths,
                    timeout=timeout,
                    clean=clean,
                    verbose=verbose,
                )
                job.append_log(f"Result: {'OK' if ok else 'ERROR'} — {path_or_err}")

            if not ok:
                job.finish(status="failed", error=path_or_err)
                return

            flashed = None
            flash_error = None
            if flash_after and port and (flash_device_id or device_id):
                target_dev = flash_device_id or device_id
                abs_path = os.path.join(config_module.REPO_ROOT, path_or_err)
                job.append_log(f"Flashing {path_or_err} to {port} ({target_dev})...")
                if not os.path.isfile(abs_path):
                    flashed = False
                    flash_error = "Built artifact file not found for flashing"
                else:
                    # Verify the board wasn't swapped while building if we recorded its hardware MAC
                    mac_ok = True
                    want_mac = (expected_mac or "").strip().lower()
                    if want_mac:
                        detect_chip_on_port(port, timeout=5)
                        actual_mac = (last_mac(port) or "").strip().lower()
                        if not actual_mac or actual_mac != want_mac:
                            mac_ok = False
                            flashed = False
                            flash_error = (
                                f"Different board detected on {port} (expected MAC {want_mac}, "
                                f"got {actual_mac or 'none'}); build saved, but flashing cancelled for safety."
                            )
                            job.append_log(f"Flash cancelled: {flash_error}")
                    if mac_ok:
                        inferred_addr = flash_addr_from_contents(abs_path)
                        if not inferred_addr:
                            flashed = False
                            flash_error = "Built file does not look like a valid ESP32 firmware image; refusing to overwrite bootloader at 0x0."
                            job.append_log(f"Flash cancelled: {flash_error}")
                        else:
                            # A program-only firmware.bin written at 0x0 would overwrite the bootloader.
                            f_ok, f_msg = flash_firmware(port, target_dev, abs_path, inferred_addr)
                            flashed = f_ok
                            if not f_ok:
                                flash_error = f_msg
                            try:
                                from services import fleet_store
                                fleet_store.record_flash_event(
                                    device_id=target_dev,
                                    firmware_id=firmware_id,
                                    flash_method=f"async_build_and_flash@{inferred_addr}",
                                    port=port,
                                    success=f_ok,
                                    message=f_msg or ("Flash complete" if f_ok else "Flash failed"),
                                )
                            except Exception:
                                pass
                            job.append_log("Flash complete." if f_ok else f"Flash failed: {f_msg}")

            job.finish(
                status="succeeded",
                artifact_path=path_or_err,
                flashed=flashed,
                flash_error=flash_error,
            )
        except Exception as e:
            job.append_log(f"[Exception] {e}")
            job.finish(status="failed", error=str(e)[:300])

    threading.Thread(target=_worker, daemon=True).start()
    return True, job


def stream_build_job(job: BuildJob):
    """Yield SSE events for all log lines and final completion status of a BuildJob."""
    cursor = 0
    while True:
        with job._cond:
            while cursor >= len(job.logs) and job.status in ("queued", "running"):
                job._cond.wait(timeout=15.0)
                if cursor >= len(job.logs) and job.status in ("queued", "running"):
                    # Keepalive heartbeat
                    break
            new_lines = job.logs[cursor:]
            cursor = len(job.logs)
            status = job.status
            done = status in ("succeeded", "failed")
            summary = job.to_dict(include_logs=False) if done else None

        if new_lines:
            for ln in new_lines:
                yield sse_event({"log": ln, "status": status})
        elif not done:
            yield sse_event({"heartbeat": True, "status": status})

        if done:
            yield sse_event({"done": True, "job": summary})
            return
