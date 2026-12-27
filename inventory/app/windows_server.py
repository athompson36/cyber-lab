#!/usr/bin/env python3
"""
Cyber-Lab Native Windows WSGI Server Entrypoint.

Invoked by CyberLab.exe (native Win32 host) or cyber-lab-server.cmd.
- Seeds writable per-user data under CYBER_LAB_DATA_DIR (%LOCALAPPDATA%\\FS-Tech\\Cyber-Lab
  or portable .\\data\\) on first launch while keeping Program Files read-only.
- Serves the Flask app via Waitress (production multi-threaded Windows WSGI server)
  with graceful fallback to threaded Werkzeug if Waitress is unavailable.
- Emits CYBERLAB_READY_URL=<url> on stdout once bound so CyberLab.exe opens the UI cleanly.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import threading
import time


def _seed_user_data(repo_root: str, data_dir: str) -> None:
    """Copy initial YAML inventory items & SQLite DB into writable user data_dir on first run."""
    if not data_dir:
        return
    os.makedirs(data_dir, exist_ok=True)
    inv_dst = os.path.join(data_dir, "inventory")
    items_dst = os.path.join(inv_dst, "items")
    os.makedirs(items_dst, exist_ok=True)
    os.makedirs(os.path.join(data_dir, "artifacts", "backups"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "artifacts", "project_proposals"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "artifacts", "device_logs"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "artifacts", "edu"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "ota"), exist_ok=True)

    # Seed YAML catalog files once if empty
    items_src = os.path.join(repo_root, "inventory", "items")
    if os.path.isdir(items_src) and not any(f.endswith((".yaml", ".yml")) for f in os.listdir(items_dst)):
        for name in sorted(os.listdir(items_src)):
            src_file = os.path.join(items_src, name)
            if os.path.isfile(src_file) and name.endswith((".yaml", ".yml")):
                shutil.copy2(src_file, os.path.join(items_dst, name))

    # Seed prebuilt inventory.db once if missing
    db_dst = os.path.join(inv_dst, "inventory.db")
    db_src = os.path.join(repo_root, "inventory", "inventory.db")
    if not os.path.isfile(db_dst) and os.path.isfile(db_src):
        shutil.copy2(db_src, db_dst)


def _pick_port(host: str, preferred: int, auto_port: bool) -> int:
    """Return preferred port if free, or an OS-assigned free port when auto_port=True."""
    def _is_free(p: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, p))
                return True
            except OSError:
                return False

    if preferred > 0 and _is_free(preferred):
        return preferred
    if not auto_port:
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="Cyber-Lab Native Windows WSGI Server")
    parser.add_argument("--host", default=os.environ.get("CYBER_LAB_HOST_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5050")))
    parser.add_argument("--auto-port", action="store_true", default=os.environ.get("CYBER_LAB_AUTO_PORT", "1") == "1")
    parser.add_argument("--threads", type=int, default=int(os.environ.get("CYBER_LAB_THREADS", "8")))
    args = parser.parse_args()

    app_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.environ.get("REPO_ROOT") or os.path.dirname(os.path.dirname(app_dir))
    data_dir = (os.environ.get("CYBER_LAB_DATA_DIR") or "").strip()

    if data_dir:
        _seed_user_data(repo_root, data_dir)
        os.environ.setdefault("CYBER_LAB_INVENTORY_DIR", os.path.join(data_dir, "inventory"))
        os.environ.setdefault("CYBER_LAB_DB_PATH", os.path.join(data_dir, "inventory", "inventory.db"))
        os.environ.setdefault("CYBER_LAB_ARTIFACTS_DIR", os.path.join(data_dir, "artifacts"))
        os.environ.setdefault("CYBER_LAB_EDU_ROOT", os.path.join(data_dir, "artifacts", "edu"))
        os.environ.setdefault("CYBER_LAB_OTA_DIR", os.path.join(data_dir, "ota"))

    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    import config as config_module
    from app import create_app

    # Rebuild DB from YAML if somehow still absent
    db_path = config_module.get_database_path()
    if not os.path.isfile(db_path):
        try:
            from services.inventory_store import sync_yaml_to_sqlite
            sync_yaml_to_sqlite()
        except Exception as exc:
            print(f"[warn] Initial YAML->SQLite sync failed: {exc}", file=sys.stderr, flush=True)

    flask_app = create_app()
    port = _pick_port(args.host, args.port, args.auto_port)
    connect_host = "127.0.0.1" if args.host in ("0.0.0.0", "::", "") else args.host
    ready_url = f"http://{connect_host}:{port}"

    def _announce_when_up() -> None:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection((connect_host, port), timeout=0.4):
                    print(f"CYBERLAB_READY_URL={ready_url}", flush=True)
                    return
            except OSError:
                time.sleep(0.08)

    threading.Thread(target=_announce_when_up, daemon=True).start()
    print(f"Cyber-Lab server starting on {ready_url} (DB: {db_path})", flush=True)

    try:
        from waitress import serve
        serve(flask_app, host=args.host, port=port, threads=max(4, args.threads), ident="Cyber-Lab")
    except ImportError:
        flask_app.run(host=args.host, port=port, debug=False, use_reloader=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
