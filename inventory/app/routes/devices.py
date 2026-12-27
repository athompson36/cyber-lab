"""Device catalog, datasheet analysis, scaffolding, SDK metadata, notes, and doc download routes."""
from __future__ import annotations

import os
import re
import tempfile

from flask import Blueprint, jsonify, request, send_file

import config as config_module
from device_ops import (
    device_search,
    download_device_doc,
    get_catalog_device,
    get_device_sdk_path,
    get_device_structure,
    install_device_sdk,
    list_devices_in_lab,
    load_device_catalog,
    scaffold_device,
)
from services.ai_client import get_openai_client
from services.db import get_db

bp = Blueprint("devices", __name__)


@bp.route("/api/devices/catalog")
def api_devices_catalog():
    """Device wizard catalog: vendors and devices. Optional ?vendor= & ?q= for filter/search."""
    vendor_filter = (request.args.get("vendor") or "").strip().lower()
    q = (request.args.get("q") or "").strip().lower()
    data = load_device_catalog()
    existing = list_devices_in_lab()
    vendors = data.get("vendors") or []
    devices = data.get("devices") or []
    for d in devices:
        d["already_in_lab"] = d.get("id", "") in existing
    if vendor_filter:
        devices = [d for d in devices if (d.get("vendor") or "").lower() == vendor_filter]
    if q:
        devices = [
            d
            for d in devices
            if q in (d.get("id") or "").lower()
            or q in (d.get("name") or "").lower()
            or q in (d.get("mcu") or "").lower()
            or q in (d.get("description") or "").lower()
        ]
    flasher_base = data.get("flasher_image_base") or "https://flasher.meshtastic.org/img/devices"
    return jsonify({"vendors": vendors, "devices": devices, "existing_ids": list(existing), "flasher_image_base": flasher_base})


@bp.route("/api/devices/analyze-datasheet", methods=["POST"])
def api_devices_analyze_datasheet():
    """Upload a datasheet PDF; AI extracts specs and writes design_context/<id>.md."""
    from datasheet_ops import (
        analyze_datasheet_with_ai,
        extract_text_from_pdf,
        save_datasheet_to_design_context,
        write_design_context,
    )

    if not config_module.get_openai_api_key():
        return jsonify({"error": "OpenAI API key required. Set it in Settings."}), 400
    f = request.files.get("file") or request.files.get("datasheet")
    if not f or not f.filename or not (f.filename.lower().endswith(".pdf") or f.content_type == "application/pdf"):
        return jsonify({"error": "Upload a PDF file (datasheet)"}), 400
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        f.save(tmp)
        text = extract_text_from_pdf(tmp)
        conn = get_db()
        existing_items = []
        if conn:
            rows = conn.execute("SELECT id, name, category FROM items LIMIT 500").fetchall()
            existing_items = [{"id": r[0], "name": r[1] or "", "category": r[2] or ""} for r in rows]
        client = get_openai_client()
        extracted = analyze_datasheet_with_ai(text, existing_items, client, model=config_module.get_openai_model())
        if extracted.get("error"):
            return jsonify({"error": extracted["error"], "action": "create", "extracted": extracted}), 400
        suggested_id = (extracted.get("suggested_id") or "device").strip() or "device"
        design_context_path = write_design_context(suggested_id, extracted)
        if extracted.get("action") == "assign" and extracted.get("matched_item_id"):
            mid = (extracted["matched_item_id"] or "").strip()
            if mid:
                rel_pdf = save_datasheet_to_design_context(tmp, mid)
                if rel_pdf and conn:
                    conn.execute("UPDATE items SET datasheet_file = ? WHERE id = ?", (rel_pdf, mid))
                    conn.commit()
                design_context_path = write_design_context(mid, extracted) or design_context_path
                return jsonify({
                    "success": True,
                    "action": "assign",
                    "item_id": mid,
                    "design_context_path": design_context_path,
                    "datasheet_file": rel_pdf or None,
                    "message": f"Datasheet assigned to item '{mid}'. Design context saved.",
                    "extracted": extracted,
                })
        return jsonify({
            "success": True,
            "action": "create",
            "suggested_id": suggested_id,
            "design_context_path": design_context_path,
            "message": "New device/item suggested. Create device structure or add to inventory.",
            "extracted": extracted,
        })
    except Exception as e:
        return jsonify({"error": str(e)[:300]}), 500
    finally:
        if tmp and os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


@bp.route("/api/devices/scaffold", methods=["POST"])
def api_devices_scaffold():
    """Create devices/<id>/ and registry entry from wizard."""
    body = request.get_json() or {}
    device_id = (body.get("device_id") or "").strip()
    name = (body.get("name") or "").strip()
    vendor = (body.get("vendor") or "").strip()
    mcu = (body.get("mcu") or "").strip()
    doc_links = body.get("doc_links") or {}
    add_to_inventory = bool(body.get("add_to_inventory"))
    inventory_category = (body.get("inventory_category") or "controller").strip().lower()
    install_sdk = body.get("install_sdk", True)
    if not device_id and not name:
        return jsonify({"error": "device_id or name required"}), 400
    if not device_id:
        device_id = name
    success, message, paths = scaffold_device(
        device_id,
        name,
        vendor=vendor,
        mcu=mcu,
        doc_links=doc_links,
        add_to_inventory=add_to_inventory,
        inventory_category=inventory_category,
    )
    if not success:
        return jsonify({"success": False, "error": message}), 400
    sdk_message = None
    if install_sdk:
        catalog_entry = get_catalog_device(device_id)
        if catalog_entry and (catalog_entry.get("sdk") or {}).get("available"):
            sdk_ok, sdk_message = install_device_sdk(device_id, catalog_entry=catalog_entry)
            if not sdk_ok and paths:
                paths["sdk_install_error"] = sdk_message
    return jsonify({"success": True, "message": message, "paths": paths, "sdk_message": sdk_message})


@bp.route("/api/devices/<device_id>/sdk")
def api_device_sdk(device_id):
    info = get_device_sdk_path(device_id)
    if not info:
        return jsonify({"error": "No SDK for this device"}), 404
    return jsonify(info)


@bp.route("/api/devices/<device_id>/structure")
def api_device_structure(device_id):
    structure = get_device_structure(device_id)
    if structure is None:
        return jsonify({"error": f"Device not found: {device_id}"}), 404
    return jsonify(structure)


@bp.route("/api/devices/<device_id>/notes/<path:filename>")
def api_device_note(device_id, filename):
    """Serve a device note file from devices/<device_id>/notes/."""
    if not device_id or not re.match(r"^[a-zA-Z0-9_-]+$", device_id):
        return jsonify({"error": "Invalid device_id"}), 400
    if not filename or ".." in filename or filename.startswith("/"):
        return jsonify({"error": "Invalid filename"}), 400
    notes_dir = os.path.join(config_module.REPO_ROOT, "devices", device_id, "notes")
    path = os.path.normpath(os.path.join(notes_dir, filename))
    try:
        path = os.path.realpath(path)
        notes_real = os.path.realpath(notes_dir)
    except OSError:
        return jsonify({"error": "Invalid path"}), 400
    if not path.startswith(notes_real + os.sep) and path != notes_real:
        return jsonify({"error": "Not found"}), 404
    if not os.path.isfile(path):
        return jsonify({"error": "File not found"}), 404
    mimetype = "text/markdown" if filename.lower().endswith(".md") else "text/plain"
    return send_file(path, mimetype=mimetype, as_attachment=False, download_name=os.path.basename(filename))


@bp.route("/api/devices/fetch-doc", methods=["POST"])
def api_devices_fetch_doc():
    data = request.get_json() or request.form or {}
    device_id = (data.get("device_id") or "").strip()
    url = (data.get("url") or "").strip()
    doc_type = (data.get("doc_type") or "other").strip().lower()
    suggested_filename = (data.get("suggested_filename") or "").strip() or None
    if not device_id or not url:
        return jsonify({"success": False, "error": "device_id and url required"}), 400
    ok, path_or_err = download_device_doc(device_id, url, doc_type=doc_type, suggested_filename=suggested_filename)
    if ok:
        return jsonify({"success": True, "path": path_or_err})
    return jsonify({"success": False, "error": path_or_err}), 400


@bp.route("/api/agent/device-search")
def api_agent_device_search():
    q = (request.args.get("q") or "").strip()
    try:
        max_results = max(1, min(int(request.args.get("max_results") or 10), 20))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid max_results", "results": []}), 400
    if not q:
        return jsonify({"error": "query q required", "results": []}), 400
    results, err = device_search(q, max_results=max_results)
    if err:
        return jsonify({"results": [], "message": err})
    return jsonify({"results": results})
