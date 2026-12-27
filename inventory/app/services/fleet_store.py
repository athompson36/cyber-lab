"""
Cyberdeck Fleet & Hardware Lifecycle Data Store (Master Plan A.3.2 / cyberdeck_schema.sql).

Dual-backend implementation:
- PostgreSQL when DATABASE_URL starts with 'postgresql://' or 'postgres://' (fs-dev Docker stack).
- SQLite fallback at artifacts/cyberlab_fleet.db for zero-config local development and offline tests.

Stores: devices, firmware, forks, flash_history, map_builds, rf_presets, hardware_snapshots, users.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

import config as config_module

_init_lock = threading.Lock()
_initialized_targets: set[str] = set()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def get_fleet_db_url() -> str:
    """Return configured PostgreSQL DATABASE_URL or default local SQLite path."""
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if url.startswith(("postgresql://", "postgres://")):
        return url
    return os.path.join(config_module.ARTIFACTS_DIR, "cyberlab_fleet.db")


def is_postgres_backend(db_url: str | None = None) -> bool:
    u = db_url or get_fleet_db_url()
    return u.startswith(("postgresql://", "postgres://"))


def _postgres_schema_statements() -> list[str]:
    """PostgreSQL-compatible DDL mirroring scripts/schema/cyberdeck_schema.sql."""
    return [
        """CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT,
            role TEXT NOT NULL DEFAULT 'viewer',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            mcu TEXT,
            radios TEXT,
            display TEXT,
            battery TEXT,
            storage TEXT,
            flash_methods TEXT,
            compatible_firmware TEXT,
            capability_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS firmware (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            repo_owner TEXT,
            repo_name TEXT,
            firmware_type TEXT,
            supported_devices TEXT,
            build_targets TEXT,
            latest_release_tag TEXT,
            latest_release_at TEXT,
            flash_method TEXT,
            partition_scheme TEXT,
            launcher_compatible INTEGER DEFAULT 0,
            metadata_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS forks (
            id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL REFERENCES devices(id),
            fork_name TEXT NOT NULL,
            upstream_ref TEXT,
            patch_notes TEXT,
            build_flags TEXT,
            path TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(device_id, fork_name)
        )""",
        """CREATE TABLE IF NOT EXISTS flash_history (
            id SERIAL PRIMARY KEY,
            user_id TEXT REFERENCES users(id),
            device_id TEXT NOT NULL,
            firmware_id TEXT,
            flash_method TEXT NOT NULL,
            port TEXT,
            success INTEGER NOT NULL,
            message TEXT,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS map_builds (
            id SERIAL PRIMARY KEY,
            user_id TEXT REFERENCES users(id),
            region_slug TEXT NOT NULL,
            zoom_min INTEGER NOT NULL,
            zoom_max INTEGER NOT NULL,
            tile_count INTEGER NOT NULL,
            estimated_gb DOUBLE PRECISION,
            output_path TEXT,
            sd_valid INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS rf_presets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            region TEXT NOT NULL,
            allowed_bands TEXT,
            tx_power_limits TEXT,
            channel_spacing TEXT,
            legal_warning TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS hardware_snapshots (
            id SERIAL PRIMARY KEY,
            user_id TEXT REFERENCES users(id),
            device_id TEXT,
            serial_or_uid TEXT,
            mcu_version TEXT,
            radio_version TEXT,
            bootloader_version TEXT,
            app_firmware_version TEXT,
            sd_firmware_version TEXT,
            can_version TEXT,
            secure_element TEXT,
            raw_json TEXT,
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_flash_history_device ON flash_history(device_id)",
        "CREATE INDEX IF NOT EXISTS idx_flash_history_created ON flash_history(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_hardware_snapshots_device ON hardware_snapshots(device_id)",
    ]


def _sqlite_schema_sql() -> str:
    """Load scripts/schema/cyberdeck_schema.sql (relaxing FKs on history/snapshots for unregistered boards)."""
    schema_path = os.path.join(config_module.REPO_ROOT, "scripts", "schema", "cyberdeck_schema.sql")
    if os.path.isfile(schema_path):
        with open(schema_path, "r", encoding="utf-8") as f:
            return f.read()
    # Minimal inline fallback if schema file missing in isolated temp dir
    stmts = [s.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT") for s in _postgres_schema_statements()]
    return ";\n".join(stmts) + ";"


def _connect():
    """Return (conn, is_pg) ensuring schema is initialized once per target."""
    target = get_fleet_db_url()
    is_pg = is_postgres_backend(target)

    if is_pg:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(target, row_factory=dict_row)
        with _init_lock:
            if target not in _initialized_targets:
                with conn.cursor() as cur:
                    for stmt in _postgres_schema_statements():
                        cur.execute(stmt)
                conn.commit()
                _initialized_targets.add(target)
        return conn, True

    os.makedirs(os.path.dirname(target), exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    with _init_lock:
        if target not in _initialized_targets or not _table_exists_sqlite(conn, "flash_history"):
            conn.executescript(_sqlite_schema_sql())
            conn.commit()
            _initialized_targets.add(target)
    return conn, False


def _table_exists_sqlite(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _ph(is_pg: bool) -> str:
    return "%s" if is_pg else "?"


def _execute(conn, is_pg: bool, sql: str, params: tuple = ()):
    if is_pg:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur
    return conn.execute(sql, params)


def _fetch_all_dicts(cur) -> list[dict[str, Any]]:
    rows = cur.fetchall()
    return [dict(r) for r in rows]


def check_redis_status() -> dict[str, Any]:
    """Check Redis connectivity if REDIS_URL is set. Never raises."""
    url = (os.environ.get("REDIS_URL") or "").strip()
    if not url:
        return {"configured": False, "connected": False, "message": "REDIS_URL not configured"}
    try:
        import redis as redis_lib

        client = redis_lib.Redis.from_url(url, socket_connect_timeout=1.5, socket_timeout=1.5)
        pong = client.ping()
        return {"configured": True, "connected": bool(pong), "message": "Connected" if pong else "Ping failed"}
    except Exception as e:
        return {"configured": True, "connected": False, "message": str(e)[:160]}


def sync_registry_to_fleet_db() -> dict[str, int]:
    """Upsert registry/devices/*.json, registry/firmware/*.json, and rf_presets.json into fleet DB."""
    from services.registry_service import load_all_devices, load_all_firmware, load_rf_presets

    now = _utc_now()
    devices = load_all_devices()
    firmwares = load_all_firmware()
    presets = load_rf_presets()

    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        for did, d in devices.items():
            _execute(
                conn,
                is_pg,
                f"""INSERT INTO devices (id, name, mcu, radios, display, battery, storage, flash_methods, compatible_firmware, capability_json, created_at, updated_at)
                VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p})
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, mcu=excluded.mcu, radios=excluded.radios,
                    display=excluded.display, battery=excluded.battery, storage=excluded.storage,
                    flash_methods=excluded.flash_methods, compatible_firmware=excluded.compatible_firmware,
                    capability_json=excluded.capability_json, updated_at=excluded.updated_at""",
                (
                    did,
                    d.get("name") or did,
                    d.get("mcu") or "",
                    json.dumps(d.get("radios") or []),
                    d.get("display") or "",
                    d.get("battery") or "",
                    d.get("storage") or "",
                    json.dumps(d.get("flash_methods") or []),
                    json.dumps(d.get("compatible_firmware") or []),
                    json.dumps(d.get("capability") or {}),
                    now,
                    now,
                ),
            )

        for fid, fw in firmwares.items():
            upstream = fw.get("upstream") or {}
            repo_url = (upstream.get("repo") or "").rstrip("/")
            parts = repo_url.split("/")
            repo_owner = parts[-2] if len(parts) >= 2 else ""
            repo_name = parts[-1] if parts else ""
            _execute(
                conn,
                is_pg,
                f"""INSERT INTO firmware (id, name, repo_owner, repo_name, firmware_type, supported_devices, build_targets, flash_method, launcher_compatible, metadata_json, created_at, updated_at)
                VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p})
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, repo_owner=excluded.repo_owner, repo_name=excluded.repo_name,
                    supported_devices=excluded.supported_devices, build_targets=excluded.build_targets,
                    metadata_json=excluded.metadata_json, updated_at=excluded.updated_at""",
                (
                    fid,
                    fw.get("name") or fid,
                    repo_owner,
                    repo_name,
                    fid,
                    json.dumps(fw.get("compatible_devices") or []),
                    json.dumps(fw.get("variants") or []),
                    fw.get("flash_method") or "usb_direct",
                    1 if fw.get("launcher_compatible") else 0,
                    json.dumps(fw),
                    now,
                    now,
                ),
            )

        for pr in presets:
            pid = (pr.get("id") or "").strip()
            if not pid:
                continue
            _execute(
                conn,
                is_pg,
                f"""INSERT INTO rf_presets (id, name, region, allowed_bands, tx_power_limits, channel_spacing, legal_warning, created_at, updated_at)
                VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p})
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, region=excluded.region, allowed_bands=excluded.allowed_bands,
                    tx_power_limits=excluded.tx_power_limits, channel_spacing=excluded.channel_spacing,
                    legal_warning=excluded.legal_warning, updated_at=excluded.updated_at""",
                (
                    pid,
                    pr.get("name") or pid,
                    pr.get("region") or pid,
                    json.dumps(pr.get("allowed_bands") or []),
                    json.dumps(pr.get("tx_power_limits") or {}),
                    pr.get("channel_spacing") or "",
                    pr.get("legal_warning") or "",
                    now,
                    now,
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return {"devices": len(devices), "firmware": len(firmwares), "rf_presets": len(presets)}


def record_flash_event(
    *,
    device_id: str,
    firmware_id: str | None = None,
    flash_method: str = "usb_direct",
    port: str = "",
    success: bool = True,
    message: str = "",
    user_id: str | None = None,
) -> dict[str, Any]:
    """Insert an audit row into flash_history."""
    now = _utc_now()
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        # Ensure device exists in devices table when foreign keys are enforced
        _execute(
            conn,
            is_pg,
            f"INSERT INTO devices (id, name, created_at, updated_at) VALUES ({p},{p},{p},{p}) ON CONFLICT(id) DO NOTHING",
            (device_id, device_id, now, now),
        )
        cur = _execute(
            conn,
            is_pg,
            f"""INSERT INTO flash_history (user_id, device_id, firmware_id, flash_method, port, success, message, created_at)
            VALUES ({p},{p},{p},{p},{p},{p},{p},{p})""" + (" RETURNING id" if is_pg else ""),
            (user_id, device_id, firmware_id, flash_method, port, 1 if success else 0, (message or "")[:500], now),
        )
        row_id = cur.fetchone()["id"] if is_pg else cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {
        "id": row_id,
        "device_id": device_id,
        "firmware_id": firmware_id,
        "flash_method": flash_method,
        "port": port,
        "success": bool(success),
        "message": (message or "")[:500],
        "created_at": now,
    }


def list_flash_history(device_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit or 50), 500))
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        if device_id:
            cur = _execute(
                conn,
                is_pg,
                f"SELECT * FROM flash_history WHERE device_id = {p} ORDER BY id DESC LIMIT {p}",
                (device_id, limit),
            )
        else:
            cur = _execute(conn, is_pg, f"SELECT * FROM flash_history ORDER BY id DESC LIMIT {p}", (limit,))
        rows = _fetch_all_dicts(cur)
        for r in rows:
            r["success"] = bool(r.get("success"))
        return rows
    finally:
        conn.close()


def record_hardware_snapshot(
    *,
    device_id: str | None = None,
    serial_or_uid: str = "",
    mcu_version: str = "",
    radio_version: str = "",
    bootloader_version: str = "",
    app_firmware_version: str = "",
    raw_data: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Store a hardware inspection snapshot (chip, MAC, flash size, features, raw probe output)."""
    now = _utc_now()
    raw_json = json.dumps(raw_data or {}, ensure_ascii=False)
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        if device_id:
            _execute(
                conn,
                is_pg,
                f"INSERT INTO devices (id, name, created_at, updated_at) VALUES ({p},{p},{p},{p}) ON CONFLICT(id) DO NOTHING",
                (device_id, device_id, now, now),
            )
        cur = _execute(
            conn,
            is_pg,
            f"""INSERT INTO hardware_snapshots (
                user_id, device_id, serial_or_uid, mcu_version, radio_version,
                bootloader_version, app_firmware_version, raw_json, created_at
            ) VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p})""" + (" RETURNING id" if is_pg else ""),
            (user_id, device_id, serial_or_uid, mcu_version, radio_version, bootloader_version, app_firmware_version, raw_json, now),
        )
        row_id = cur.fetchone()["id"] if is_pg else cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {
        "id": row_id,
        "device_id": device_id,
        "serial_or_uid": serial_or_uid,
        "mcu_version": mcu_version,
        "radio_version": radio_version,
        "bootloader_version": bootloader_version,
        "app_firmware_version": app_firmware_version,
        "raw": raw_data or {},
        "created_at": now,
    }


def list_hardware_snapshots(device_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit or 50), 500))
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        if device_id:
            cur = _execute(
                conn,
                is_pg,
                f"SELECT * FROM hardware_snapshots WHERE device_id = {p} ORDER BY id DESC LIMIT {p}",
                (device_id, limit),
            )
        else:
            cur = _execute(conn, is_pg, f"SELECT * FROM hardware_snapshots ORDER BY id DESC LIMIT {p}", (limit,))
        rows = _fetch_all_dicts(cur)
        for r in rows:
            raw = r.get("raw_json")
            if isinstance(raw, str) and raw:
                try:
                    r["raw"] = json.loads(raw)
                except json.JSONDecodeError:
                    r["raw"] = {}
        return rows
    finally:
        conn.close()


def record_map_build(
    *,
    region_slug: str,
    zoom_min: int,
    zoom_max: int,
    tile_count: int,
    estimated_gb: float = 0.0,
    output_path: str = "",
    sd_valid: bool = False,
    user_id: str | None = None,
) -> dict[str, Any]:
    now = _utc_now()
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        cur = _execute(
            conn,
            is_pg,
            f"""INSERT INTO map_builds (user_id, region_slug, zoom_min, zoom_max, tile_count, estimated_gb, output_path, sd_valid, created_at)
            VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p})""" + (" RETURNING id" if is_pg else ""),
            (user_id, region_slug, zoom_min, zoom_max, tile_count, estimated_gb, output_path, 1 if sd_valid else 0, now),
        )
        row_id = cur.fetchone()["id"] if is_pg else cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {
        "id": row_id,
        "region_slug": region_slug,
        "zoom_min": zoom_min,
        "zoom_max": zoom_max,
        "tile_count": tile_count,
        "estimated_gb": estimated_gb,
        "output_path": output_path,
        "sd_valid": bool(sd_valid),
        "created_at": now,
    }


def list_map_builds(limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit or 50), 500))
    conn, is_pg = _connect()
    p = _ph(is_pg)
    try:
        cur = _execute(conn, is_pg, f"SELECT * FROM map_builds ORDER BY id DESC LIMIT {p}", (limit,))
        rows = _fetch_all_dicts(cur)
        for r in rows:
            r["sd_valid"] = bool(r.get("sd_valid"))
        return rows
    finally:
        conn.close()


def get_fleet_status() -> dict[str, Any]:
    """Return fleet DB backend, table counts, and Redis status."""
    target = get_fleet_db_url()
    is_pg = is_postgres_backend(target)
    counts: dict[str, int] = {}
    db_ok = True
    db_error = None
    try:
        conn, actual_pg = _connect()
        try:
            for tbl in ("devices", "firmware", "flash_history", "hardware_snapshots", "map_builds", "rf_presets"):
                cur = _execute(conn, actual_pg, f"SELECT COUNT(*) AS c FROM {tbl}")
                row = cur.fetchone()
                counts[tbl] = int(row["c"] if isinstance(row, dict) else row[0])
        finally:
            conn.close()
    except Exception as e:
        db_ok = False
        db_error = str(e)[:200]

    return {
        "backend": "postgres" if is_pg else "sqlite",
        "db_ok": db_ok,
        "db_error": db_error,
        "counts": counts,
        "redis": check_redis_status(),
    }
