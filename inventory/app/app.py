#!/usr/bin/env python3
"""
Cyber-Lab web application factory and WSGI entrypoint.

Run locally from repo root:
  python inventory/app/app.py
Run in production (fs-dev / Docker):
  gunicorn -c inventory/app/gunicorn.conf.py app:app
Then open http://127.0.0.1:5050 (or http://192.168.4.100:5050 on fs-dev).
"""
from __future__ import annotations

import hmac
import os
import sys

# Ensure inventory/app is importable regardless of working directory (e.g. gunicorn or repo root launch)
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

if os.path.basename(os.getcwd()) == "app":
    os.chdir(os.path.dirname(os.getcwd()))

from flask import Flask, jsonify, request

import config as config_module
from routes import register_blueprints
from services.db import close_db


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Cyber-Lab Flask application."""
    flask_app = Flask(__name__, static_folder="static", template_folder="templates")
    flask_app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  # 64 MB max upload size
    if test_config:
        flask_app.config.update(test_config)

    @flask_app.before_request
    def _enforce_optional_api_auth():
        """When CYBER_LAB_API_TOKEN is configured, require Bearer / X-API-Key on mutating /api/* routes."""
        token = config_module.get_api_auth_token()
        if not token:
            return None
        if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.path.startswith("/api/"):
            auth_hdr = (request.headers.get("Authorization") or "").strip()
            supplied = ""
            if auth_hdr.lower().startswith("bearer "):
                supplied = auth_hdr[7:].strip()
            elif request.headers.get("X-API-Key"):
                supplied = (request.headers.get("X-API-Key") or "").strip()
            if not supplied or not hmac.compare_digest(supplied, token):
                return jsonify({"error": "Unauthorized: valid CYBER_LAB_API_TOKEN required"}), 401
        return None

    @flask_app.route("/api/auth/status")
    def _auth_status():
        token = config_module.get_api_auth_token()
        if not token:
            return jsonify({"token_required": False, "authenticated": True})
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        supplied = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else (request.headers.get("X-API-Key") or "").strip()
        return jsonify({
            "token_required": True,
            "authenticated": bool(supplied and hmac.compare_digest(supplied, token)),
        })

    flask_app.teardown_appcontext(close_db)
    register_blueprints(flask_app)
    return flask_app


# Default WSGI application object for `gunicorn app:app` and `python inventory/app/app.py`
app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    default_host = "0.0.0.0" if (config_module._CYBER_LAB_FS_DEV or os.path.exists("/.dockerenv")) else "127.0.0.1"
    host = (os.environ.get("CYBER_LAB_HOST_BIND") or os.environ.get("HOST") or default_host).strip()
    print(f"Using DB: {config_module.get_database_path()}")
    print(f"Listening on http://{host}:{port} (open http://127.0.0.1:{port})")
    app.run(host=host, port=port, debug=debug, threaded=True)
