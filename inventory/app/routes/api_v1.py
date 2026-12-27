"""
Versioned Stable Companion API (/api/v1/*) & OpenAPI 3.1 Spec for Native iOS / watchOS Clients (L16 — Task 5.4).

Provides compact, typed, low-latency payloads optimized for Swift/SwiftUI iPhone and Apple Watch
companion apps with voice + text AI chat, fleet/OTA monitoring, inventory lookup, and bench telemetry.
"""
from __future__ import annotations

import sys

from flask import Blueprint, jsonify, request

import config as config_module
import flash_ops
from services import fleet_store, ota_service, registry_service, voice_router, workspace_state
from services.db import get_db, keyword_match_query, row_to_item

if config_module.REPO_ROOT not in sys.path:
    sys.path.insert(0, config_module.REPO_ROOT)

from modules.edu import storage as edu_storage

bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")

API_V1_VERSION = "1.0.0"


@bp.route("/health", methods=["GET"])
def api_v1_health():
    fleet = fleet_store.get_fleet_status()
    return jsonify({
        "status": "ok",
        "api_version": API_V1_VERSION,
        "auth_required_for_mutations": bool(config_module.get_api_auth_token()),
        "capabilities": {
            "inventory": get_db() is not None,
            "fleet_db": fleet.get("db_ok", False),
            "fleet_backend": fleet.get("backend"),
            "redis": fleet.get("redis", {}).get("connected", False),
            "ai_configured": bool(config_module.get_openai_api_key()),
            "voice": True,
            "projection": True,
            "cad_pcb_export": True,
            "edu": True,
        },
    })


@bp.route("/summary", methods=["GET"])
def api_v1_summary():
    """Compact single-roundtrip snapshot tailored for Apple Watch complications & iOS dashboard."""
    devices = registry_service.load_all_devices()
    ports = flash_ops.list_serial_ports()
    fleet = fleet_store.get_fleet_status()
    ota = ota_service.list_channels()
    dets = workspace_state.get_latest_detections()
    proc = workspace_state.get_active_procedure()
    assignments = edu_storage.list_assignments()

    active_step_text = ""
    if proc and proc.get("steps"):
        idx = int(proc.get("current_index") or 0)
        if 0 <= idx < len(proc["steps"]):
            active_step_text = f"Step {idx + 1}/{len(proc['steps'])}: {proc['steps'][idx].get('text', '')}"

    return jsonify({
        "api_version": API_V1_VERSION,
        "device_count": len(devices),
        "connected_ports": [p.get("port") for p in ports if p.get("port")],
        "fleet_counts": fleet.get("counts") or {},
        "ota_counts": {
            "stable": len((ota.get("channels") or {}).get("stable") or {}),
            "beta": len((ota.get("channels") or {}).get("beta") or {}),
        },
        "bench_detections": [d.get("class") for d in dets[:6]],
        "active_procedure_step": active_step_text,
        "edu_pending_reviews": sum(int(a.get("pending_review_count") or 0) for a in assignments),
    })


@bp.route("/devices", methods=["GET"])
def api_v1_devices():
    devs = list(registry_service.load_all_devices().values())
    return jsonify({"api_version": API_V1_VERSION, "count": len(devs), "devices": devs})


@bp.route("/devices/<device_id>", methods=["GET"])
def api_v1_device_detail(device_id: str):
    dev = registry_service.load_all_devices().get((device_id or "").strip())
    if not dev:
        return jsonify({"error": f"Device '{device_id}' not found"}), 404
    return jsonify({"api_version": API_V1_VERSION, "device": dev})


@bp.route("/inventory", methods=["GET"])
def api_v1_inventory():
    conn = get_db()
    if conn is None:
        return jsonify({"api_version": API_V1_VERSION, "items": [], "count": 0})
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    try:
        limit = max(1, min(200, int(request.args.get("limit") or 50)))
    except ValueError:
        limit = 50
    if q:
        items = keyword_match_query(conn, q, limit=limit)
        if category:
            items = [it for it in items if (it.get("category") or "").lower() == category.lower()]
    else:
        if category:
            rows = conn.execute("SELECT * FROM items WHERE category = ? ORDER BY name LIMIT ?", (category, limit)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM items ORDER BY name LIMIT ?", (limit,)).fetchall()
        items = [row_to_item(r) for r in rows]
    return jsonify({"api_version": API_V1_VERSION, "count": len(items), "items": items})


@bp.route("/chat", methods=["POST"])
def api_v1_chat():
    """Unified voice/text companion assistant endpoint for iOS & watchOS."""
    data = request.get_json() or {}
    message = (data.get("message") or data.get("transcript") or "").strip()
    if not message:
        return jsonify({"error": "message required"}), 400
    mode = (data.get("mode") or "hybrid").strip().lower()
    source = (data.get("source") or "ios-companion").strip()[:32]
    require_ww = bool(data.get("require_wake_word", False))

    result = voice_router.route_voice_command(
        message,
        require_wake_word=require_ww,
        source=source,
        conn=get_db(),
    )
    return jsonify({
        "api_version": API_V1_VERSION,
        "mode": mode if mode in ("voice", "text", "hybrid") else "hybrid",
        "intent": result.get("intent"),
        "reply": result.get("spoken_reply") or "",
        "spoken_reply": result.get("spoken_reply") or "",
        "wake_word_matched": bool(result.get("wake_word_matched")),
        "data": result.get("data") or {},
        "timestamp": result.get("timestamp"),
    })


@bp.route("/fleet/status", methods=["GET"])
def api_v1_fleet_status():
    return jsonify({"api_version": API_V1_VERSION, **fleet_store.get_fleet_status()})


@bp.route("/ota/channels", methods=["GET"])
def api_v1_ota_channels():
    return jsonify({"api_version": API_V1_VERSION, **ota_service.list_channels()})


@bp.route("/openapi.json", methods=["GET"])
def api_v1_openapi():
    """OpenAPI 3.1 contract for Cyber-Lab v1 companion clients (iOS / watchOS / external SDKs)."""
    spec = {
        "openapi": "3.1.0",
        "info": {
            "title": "Cyber-Lab Companion API",
            "version": API_V1_VERSION,
            "description": "Versioned REST API for native iOS/watchOS companion apps (voice & text AI chat, devices, inventory, fleet, OTA, EDU).",
        },
        "servers": [{"url": "/api/v1"}],
        "components": {
            "securitySchemes": {
                "BearerAuth": {"type": "http", "scheme": "bearer"},
                "ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
            }
        },
        "paths": {
            "/health": {"get": {"summary": "Health & capability flags", "responses": {"200": {"description": "OK"}}}},
            "/summary": {"get": {"summary": "Compact iOS/watchOS dashboard snapshot", "responses": {"200": {"description": "OK"}}}},
            "/devices": {"get": {"summary": "List unified registry devices", "responses": {"200": {"description": "OK"}}}},
            "/devices/{device_id}": {"get": {"summary": "Get single device spec", "responses": {"200": {"description": "OK"}, "404": {"description": "Not found"}}}},
            "/inventory": {"get": {"summary": "Search hardware inventory", "responses": {"200": {"description": "OK"}}}},
            "/chat": {
                "post": {
                    "summary": "Unified voice/text companion AI chat",
                    "security": [{"BearerAuth": []}, {"ApiKeyAuth": []}],
                    "responses": {"200": {"description": "Intent & spoken reply"}, "400": {"description": "Bad request"}},
                }
            },
            "/fleet/status": {"get": {"summary": "Fleet DB & Redis status", "responses": {"200": {"description": "OK"}}}},
            "/ota/channels": {"get": {"summary": "OTA beta/stable channel manifests", "responses": {"200": {"description": "OK"}}}},
        },
    }
    return jsonify(spec)
