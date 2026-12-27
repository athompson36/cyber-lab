"""
OTA Staging & Release Channel Management Service (L11 — Phase 2.5).

Manages staged firmware releases under ota/<channel>/<device>/<firmware>/<version>/
with SHA-256 checksums, JSON manifests, channel promotion (beta -> stable), and
non-destructive rollbacks (artifacts are never deleted per CONTEXT.md Rule #5).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from typing import Any

import config as config_module

ALLOWED_CHANNELS = ("beta", "stable")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ota_base() -> str:
    return getattr(config_module, "DATA_DIR", "") or config_module.REPO_ROOT


def _ota_root() -> str:
    env_ota = (os.environ.get("CYBER_LAB_OTA_DIR") or "").strip()
    if env_ota:
        return env_ota
    return os.path.join(_ota_base(), "ota")


def _channels_path() -> str:
    return os.path.join(_ota_root(), "channels.json")


def _safe_slug(val: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9._\-]", "_", (val or "").strip()).strip("._")
    return s[:80]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_channels_doc() -> dict[str, Any]:
    path = _channels_path()
    if not os.path.isfile(path):
        return {"channels": {c: {} for c in ALLOWED_CHANNELS}, "updated_at": None}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("channels", {})
        for c in ALLOWED_CHANNELS:
            data["channels"].setdefault(c, {})
        return data
    except (json.JSONDecodeError, OSError):
        return {"channels": {c: {} for c in ALLOWED_CHANNELS}, "updated_at": None}


def _save_channels_doc(doc: dict[str, Any]) -> None:
    root = _ota_root()
    os.makedirs(root, exist_ok=True)
    doc["updated_at"] = _utc_now()
    path = _channels_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def list_channels() -> dict[str, Any]:
    """Return current OTA channel state (beta, stable) with active/previous manifests."""
    return _load_channels_doc()


def stage_artifact(
    *,
    device_id: str,
    firmware_id: str,
    artifact_rel_path: str,
    channel: str = "beta",
    version: str | None = None,
    notes: str = "",
) -> tuple[bool, dict[str, Any] | str]:
    """
    Copy a compiled .bin from artifacts/ into ota/<channel>/<device>/<firmware>/<version>/,
    write a SHA-256 manifest, and set it as the active release for that channel.
    """
    dev = _safe_slug(device_id)
    fw = _safe_slug(firmware_id)
    ch = (channel or "beta").strip().lower()
    if ch not in ALLOWED_CHANNELS:
        return False, f"Invalid channel '{channel}'; allowed: {', '.join(ALLOWED_CHANNELS)}"
    if not dev or not fw:
        return False, "device_id and firmware_id required"

    rel = (artifact_rel_path or "").strip().lstrip("/")
    if not rel.lower().endswith(".bin"):
        return False, "Only .bin firmware artifacts can be staged"
    artifacts_real = os.path.realpath(config_module.ARTIFACTS_DIR)
    src_real = os.path.realpath(os.path.join(config_module.REPO_ROOT, rel))
    if not src_real.startswith(artifacts_real + os.sep) or not os.path.isfile(src_real):
        return False, f"Artifact not found under artifacts/: {artifact_rel_path}"

    ver = _safe_slug(version or datetime.now(timezone.utc).strftime("%Y.%m.%d-%H%M%S"))
    if not ver:
        return False, "Invalid version"

    target_dir = os.path.join(_ota_root(), ch, dev, fw, ver)
    os.makedirs(target_dir, exist_ok=True)
    bin_name = os.path.basename(src_real)
    dest_bin = os.path.join(target_dir, bin_name)
    shutil.copy2(src_real, dest_bin)

    digest = sha256_file(dest_bin)
    size_bytes = os.path.getsize(dest_bin)

    doc = _load_channels_doc()
    key = f"{dev}/{fw}"
    existing = doc["channels"][ch].get(key)
    previous_version = existing.get("version") if isinstance(existing, dict) and existing.get("version") != ver else (existing.get("previous_version") if isinstance(existing, dict) else None)
    history = list(existing.get("history") or []) if isinstance(existing, dict) else []

    base = _ota_base()
    manifest = {
        "device_id": dev,
        "firmware_id": fw,
        "channel": ch,
        "version": ver,
        "filename": bin_name,
        "path": os.path.relpath(dest_bin, base).replace("\\", "/"),
        "source_artifact": os.path.relpath(src_real, base).replace("\\", "/"),
        "sha256": digest,
        "size_bytes": size_bytes,
        "notes": (notes or "").strip(),
        "previous_version": previous_version,
        "staged_at": _utc_now(),
    }

    manifest_path = os.path.join(target_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    if ver not in history:
        history.append(ver)
    doc["channels"][ch][key] = {**manifest, "history": history}
    _save_channels_doc(doc)
    return True, manifest


def promote_release(
    *,
    device_id: str,
    firmware_id: str,
    from_channel: str = "beta",
    to_channel: str = "stable",
    notes: str = "",
) -> tuple[bool, dict[str, Any] | str]:
    """Promote the active release from one channel (e.g. beta) to another (e.g. stable) after verifying SHA-256."""
    dev = _safe_slug(device_id)
    fw = _safe_slug(firmware_id)
    src_ch = (from_channel or "beta").strip().lower()
    dst_ch = (to_channel or "stable").strip().lower()
    if src_ch not in ALLOWED_CHANNELS or dst_ch not in ALLOWED_CHANNELS or src_ch == dst_ch:
        return False, "Invalid source/destination channel"

    doc = _load_channels_doc()
    key = f"{dev}/{fw}"
    src_entry = doc["channels"][src_ch].get(key)
    if not src_entry:
        return False, f"No active release for {key} in channel '{src_ch}'"

    base = _ota_base()
    src_bin = os.path.realpath(os.path.join(base, src_entry["path"]))
    ota_real = os.path.realpath(_ota_root())
    if not src_bin.startswith(ota_real + os.sep) or not os.path.isfile(src_bin):
        return False, "Staged source binary is missing"

    actual_sha = sha256_file(src_bin)
    if actual_sha != src_entry.get("sha256"):
        return False, "SHA-256 checksum mismatch on staged binary — refusing promotion"

    ver = src_entry["version"]
    target_dir = os.path.join(_ota_root(), dst_ch, dev, fw, ver)
    os.makedirs(target_dir, exist_ok=True)
    dest_bin = os.path.join(target_dir, src_entry["filename"])
    shutil.copy2(src_bin, dest_bin)

    existing_dst = doc["channels"][dst_ch].get(key)
    previous_version = existing_dst.get("version") if isinstance(existing_dst, dict) and existing_dst.get("version") != ver else (existing_dst.get("previous_version") if isinstance(existing_dst, dict) else None)
    history = list(existing_dst.get("history") or []) if isinstance(existing_dst, dict) else []

    manifest = {
        "device_id": dev,
        "firmware_id": fw,
        "channel": dst_ch,
        "version": ver,
        "filename": src_entry["filename"],
        "path": os.path.relpath(dest_bin, base).replace("\\", "/"),
        "source_artifact": src_entry.get("source_artifact"),
        "promoted_from": src_ch,
        "sha256": actual_sha,
        "size_bytes": os.path.getsize(dest_bin),
        "notes": (notes or src_entry.get("notes") or "").strip(),
        "previous_version": previous_version,
        "staged_at": _utc_now(),
    }
    with open(os.path.join(target_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    if ver not in history:
        history.append(ver)
    doc["channels"][dst_ch][key] = {**manifest, "history": history}
    _save_channels_doc(doc)
    return True, manifest


def rollback_channel(
    *,
    device_id: str,
    firmware_id: str,
    channel: str = "stable",
    target_version: str | None = None,
) -> tuple[bool, dict[str, Any] | str]:
    """Roll a channel back to previous_version (or an explicit earlier version) without deleting binaries."""
    dev = _safe_slug(device_id)
    fw = _safe_slug(firmware_id)
    ch = (channel or "stable").strip().lower()
    if ch not in ALLOWED_CHANNELS:
        return False, f"Invalid channel '{channel}'"

    doc = _load_channels_doc()
    key = f"{dev}/{fw}"
    current = doc["channels"][ch].get(key)
    if not current:
        return False, f"No release found for {key} in channel '{ch}'"

    prev_ver = _safe_slug(target_version or current.get("previous_version") or "")
    if not prev_ver:
        return False, f"No previous version recorded for {key} in channel '{ch}'"

    prev_manifest_path = os.path.join(_ota_root(), ch, dev, fw, prev_ver, "manifest.json")
    if not os.path.isfile(prev_manifest_path):
        return False, f"Rollback manifest not found for version '{prev_ver}'"

    with open(prev_manifest_path, "r", encoding="utf-8") as f:
        prev_manifest = json.load(f)

    prev_bin = os.path.realpath(os.path.join(_ota_base(), prev_manifest["path"]))
    if not os.path.isfile(prev_bin) or sha256_file(prev_bin) != prev_manifest.get("sha256"):
        return False, f"Rollback binary missing or failed SHA-256 verification for '{prev_ver}'"

    history = list(current.get("history") or [])
    rolled = {
        **prev_manifest,
        "rolled_back_from": current.get("version"),
        "rolled_back_at": _utc_now(),
        "history": history,
    }
    doc["channels"][ch][key] = rolled
    _save_channels_doc(doc)
    return True, rolled
