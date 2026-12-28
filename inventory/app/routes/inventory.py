"""Inventory catalog, search, updates, and AI inventory query routes."""
from __future__ import annotations

import json
import re
from urllib.parse import unquote

from flask import Blueprint, Response, jsonify, render_template, request, stream_with_context

from config import get_openai_api_key, get_openai_model
from device_ops import add_bom_row_to_inventory
from project_ops import load_proposal
from services.ai_client import device_context_block_for_ai, get_openai_client, sse_event
from services.db import get_db, keyword_match_query, row_to_item
from services.inventory_store import add_item_to_yaml_and_db, sync_db_from_yaml, sync_item_to_yaml
from updates import get_updates

bp = Blueprint("inventory", __name__)

# Allowed sort columns for /api/items (whitelist for SQL safety)
ITEMS_SORT_COLUMNS = {"id", "name", "category", "quantity", "part_number", "location", "manufacturer"}


@bp.route("/")
def index():
    return render_template("index.html")


@bp.route("/api/items")
def list_items():
    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found. Run inventory/scripts/build_db.py first."}), 503
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip().lower()
    manufacturer = (request.args.get("manufacturer") or "").strip()
    sort = (request.args.get("sort") or "category").strip().lower()
    order = (request.args.get("order") or "asc").strip().lower()
    limit = request.args.get("limit", type=int) or 500
    offset = request.args.get("offset", type=int) or 0

    if sort not in ITEMS_SORT_COLUMNS:
        sort = "category"
    order = "DESC" if order == "desc" else "ASC"

    where_sql = " WHERE 1=1"
    where_params: list = []
    if category:
        where_sql += " AND category = ?"
        where_params.append(category)
    if manufacturer:
        where_sql += " AND manufacturer LIKE ?"
        where_params.append(f"%{manufacturer}%")
    if q:
        where_sql += " AND (name LIKE ? OR part_number LIKE ? OR model LIKE ? OR notes LIKE ? OR tags LIKE ? OR manufacturer LIKE ?)"
        pattern = f"%{q}%"
        where_params.extend([pattern] * 6)

    sql = f"SELECT * FROM items{where_sql} ORDER BY {sort} {order}, id ASC LIMIT ? OFFSET ?"
    rows = conn.execute(sql, where_params + [limit, offset]).fetchall()
    items = [row_to_item(r) for r in rows]
    total = conn.execute(f"SELECT COUNT(*) FROM items{where_sql}", where_params).fetchone()[0]
    return jsonify({"items": items, "total": total})


@bp.route("/api/items", methods=["POST"])
def create_item():
    """Add a part to inventory/items/<category>.yaml and SQLite (the Parts screen's "Add a part")."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "A name is needed."}), 400
    try:
        quantity = max(0, int(data.get("quantity", 1)))
    except (TypeError, ValueError):
        return jsonify({"error": "How many must be a whole number."}), 400
    text = {k: str(data.get(k) or "").strip() for k in ("manufacturer", "part_number", "model", "location", "datasheet_url", "notes")}
    ok, message, item_id = add_item_to_yaml_and_db(
        item_id=None,
        name=name,
        category=str(data.get("category") or "component"),
        quantity=quantity,
        unique_suffix=True,
        **text,
    )
    if not ok:
        return jsonify({"error": message}), 400
    return jsonify({"success": True, "id": item_id}), 201


@bp.route("/api/items/manufacturers")
def list_manufacturers():
    """Return distinct manufacturers for filter dropdown."""
    conn = get_db()
    if not conn:
        return jsonify({"manufacturers": []})
    rows = conn.execute(
        "SELECT DISTINCT manufacturer FROM items WHERE manufacturer IS NOT NULL AND manufacturer != '' ORDER BY manufacturer"
    ).fetchall()
    return jsonify({"manufacturers": [r[0] for r in rows]})


@bp.route("/api/items/<item_id>")
def get_item(item_id):
    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found."}), 503
    row = conn.execute("SELECT * FROM items WHERE id = ?", (unquote(item_id),)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    return jsonify(row_to_item(row))


@bp.route("/api/items/<item_id>", methods=["PUT"])
def update_item(item_id):
    """Update an inventory item in SQLite AND sync back to inventory/items/<category>.yaml."""
    item_id = unquote(item_id)
    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found."}), 503
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    old_category = row["category"]
    data = request.get_json() or {}
    updates = []
    params = []
    for key in ("name", "category", "manufacturer", "part_number", "model", "location", "notes", "datasheet_url", "datasheet_file"):
        if key in data:
            val = data[key]
            if val is None:
                val = ""
            if isinstance(val, (dict, list)):
                val = json.dumps(val, ensure_ascii=False)
            updates.append(f"{key} = ?")
            params.append(str(val).strip() if val else "")
    if "quantity" in data:
        try:
            qty = int(data["quantity"])
            updates.append("quantity = ?")
            params.append(max(0, qty))
        except (TypeError, ValueError):
            pass
    for key in ("specs", "used_in", "tags"):
        if key in data:
            val = data[key]
            if isinstance(val, str):
                try:
                    json.loads(val)
                except json.JSONDecodeError:
                    val = "[]" if key != "specs" else "{}"
            else:
                val = json.dumps(val, ensure_ascii=False) if val is not None else ("[]" if key != "specs" else "{}")
            updates.append(f"{key} = ?")
            params.append(val)
    if not updates:
        return jsonify(row_to_item(row))
    params.append(item_id)
    try:
        conn.execute("UPDATE items SET " + ", ".join(updates) + " WHERE id = ?", params)
        conn.commit()
    except Exception as e:
        return jsonify({"error": str(e)[:200]}), 500
    updated_row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    item_dict = row_to_item(updated_row)
    # Mirror update back to YAML source of truth so build_db.py never wipes UI edits
    try:
        sync_item_to_yaml(item_dict, old_category=old_category)
    except Exception:
        pass
    return jsonify(item_dict)


@bp.route("/api/inventory/sync", methods=["POST"])
def api_inventory_sync():
    """Rebuild SQLite inventory DB from YAML catalog files."""
    try:
        count = sync_db_from_yaml()
        return jsonify({"success": True, "count": count})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:200]}), 500


@bp.route("/api/inventory/from-bom", methods=["POST"])
def api_inventory_from_bom():
    """Add a project BOM row to inventory YAML and sync to SQLite immediately."""
    data = request.get_json() or {}
    project_id = (data.get("project_id") or "").strip()
    bom_index = data.get("bom_index")
    category = (data.get("category") or "component").strip().lower()
    if not project_id:
        return jsonify({"error": "project_id required"}), 400
    if bom_index is None or not isinstance(bom_index, int):
        return jsonify({"error": "bom_index (integer) required"}), 400
    proj = load_proposal(project_id)
    if proj is None:
        return jsonify({"error": "Project not found"}), 404
    bom = proj.get("parts_bom") or []
    if bom_index < 0 or bom_index >= len(bom):
        return jsonify({"error": "Invalid bom_index"}), 400
    row = bom[bom_index]
    name = (row.get("name") or "").strip() or "Part"
    part_number = (row.get("part_number") or "").strip() or None
    quantity = int(row.get("quantity") or 1)
    ok, msg = add_bom_row_to_inventory(name=name, part_number=part_number, quantity=quantity, category=category)
    if not ok:
        return jsonify({"error": msg}), 400
    return jsonify({"ok": True, "message": msg})


@bp.route("/api/categories")
def list_categories():
    conn = get_db()
    if not conn:
        return jsonify({"categories": []})
    rows = conn.execute("SELECT DISTINCT category FROM items ORDER BY category").fetchall()
    return jsonify({"categories": [r[0] for r in rows]})


@bp.route("/api/updates")
def api_updates():
    """Return available firmware/OS updates (GitHub latest releases)."""
    try:
        return jsonify({"updates": get_updates()})
    except Exception as e:
        return jsonify({"error": str(e), "updates": []}), 500


@bp.route("/api/ai/query", methods=["POST"])
def ai_query():
    """Natural language / keyword search. Optional OpenAI if API key set."""
    data = request.get_json() or {}
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "query required", "items": []}), 400

    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found.", "items": []}), 503

    updates_info = None
    if "update" in query.lower():
        try:
            updates_info = get_updates()
        except Exception:
            updates_info = []

    items = keyword_match_query(conn, query, limit=30)

    if get_openai_api_key() and (items or updates_info):
        try:
            client = get_openai_client()
            parts = []
            if items:
                parts.append(
                    "Inventory items:\n"
                    + "\n".join(
                        f"- {it['name']} (id={it['id']}, category={it['category']}, qty={it.get('quantity', 0)})"
                        for it in items[:25]
                    )
                )
            if updates_info:
                parts.append(
                    "Firmware updates (latest GitHub release):\n"
                    + "\n".join(
                        f"- {u['name']} ({u['device']}): {u.get('tag') or u.get('error', '?')} — {u.get('url', '')}"
                        for u in updates_info
                    )
                )
            device_block = device_context_block_for_ai()
            system_content = (
                "You are an inventory and lab assistant. You can answer about hardware inventory, firmware updates, "
                "and connected devices (serial logs, live status). Given items and/or update info and optional device context, "
                "reply with a short helpful answer. If the question is only about updates, summarize the updates. "
                "If the user asks about device logs or status, use the device context (live and historical logs, ports, esptool). "
                "If listing item IDs, end with a line 'IDS: [\"id1\", \"id2\"]'."
            )
            if device_block:
                system_content += "\n\n--- Device context (connected device logs, historical logs, live status) ---\n" + device_block[:4000]
            user_content = "\n\n".join(parts) + f"\n\nUser question: {query}"
            resp = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=400,
            )
            text = resp.choices[0].message.content or ""
            ids_match = re.search(r"IDS:\s*\[([^\]]+)\]", text, re.I)
            if ids_match and items:
                id_list = re.findall(r'"([^"]+)"', ids_match.group(1))
                id_set = set(id_list)
                items = [it for it in items if it["id"] in id_set] + [it for it in items if it["id"] not in id_set]
            ai_answer = text.split("IDS:")[0].strip() if "IDS:" in text else text
        except Exception as e:
            ai_answer = f"(AI unavailable: {e})"
    else:
        ai_answer = None
        if updates_info is not None and "update" in query.lower():
            lines = []
            for u in updates_info:
                if u.get("error"):
                    lines.append(f"{u['name']}: error — {u['error']}")
                else:
                    lines.append(f"{u['name']} ({u['device']}): {u.get('tag', '?')} — {u.get('url', '')}")
            ai_answer = "Firmware updates:\n" + "\n".join(lines) if lines else "No update info available."

    return jsonify({"items": items, "ai_answer": ai_answer, "updates": updates_info})


@bp.route("/api/ai/query/stream", methods=["POST"])
def ai_query_stream():
    """Stream AI answer as SSE; final event includes items (for IDS re-rank)."""
    data = request.get_json() or {}
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "query required"}), 400

    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found."}), 503

    updates_info = None
    if "update" in query.lower():
        try:
            updates_info = get_updates()
        except Exception:
            updates_info = []

    items = keyword_match_query(conn, query, limit=30)

    def generate():
        nonlocal items
        if not get_openai_api_key() or not (items or updates_info):
            if updates_info is not None and "update" in query.lower():
                lines = []
                for u in updates_info:
                    if u.get("error"):
                        lines.append(f"{u['name']}: error — {u['error']}")
                    else:
                        lines.append(f"{u['name']} ({u['device']}): {u.get('tag', '?')} — {u.get('url', '')}")
                text = "Firmware updates:\n" + "\n".join(lines) if lines else "No update info available."
            else:
                text = "No matching items or updates to summarize."
            yield sse_event({"delta": text})
            yield sse_event({"done": True, "items": items})
            return

        parts = []
        if items:
            parts.append(
                "Inventory items:\n"
                + "\n".join(
                    f"- {it['name']} (id={it['id']}, category={it['category']}, qty={it.get('quantity', 0)})"
                    for it in items[:25]
                )
            )
        if updates_info:
            parts.append(
                "Firmware updates (latest GitHub release):\n"
                + "\n".join(
                    f"- {u['name']} ({u['device']}): {u.get('tag') or u.get('error', '?')} — {u.get('url', '')}"
                    for u in updates_info
                )
            )
        user_content = "\n\n".join(parts) + f"\n\nUser question: {query}"
        system_content = (
            "You are an inventory and lab assistant. You can answer about hardware inventory, firmware updates, "
            "and connected devices (serial logs, live status). If the user asks about device logs or status, use the device context."
        )
        device_block = device_context_block_for_ai()
        if device_block:
            system_content += "\n\n--- Device context (connected device logs, historical logs, live status) ---\n" + device_block[:4000]
        full_text = ""
        try:
            client = get_openai_client()
            stream = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=400,
                stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_text += content
                    yield sse_event({"delta": content})
        except Exception as e:
            full_text = ""
            yield sse_event({"delta": f"(AI unavailable: {e})"})

        ids_match = re.search(r"IDS:\s*\[([^\]]+)\]", full_text, re.I)
        if ids_match and items:
            id_list = re.findall(r'"([^"]+)"', ids_match.group(1))
            id_set = set(id_list)
            items = [it for it in items if it["id"] in id_set] + [it for it in items if it["id"] not in id_set]
        yield sse_event({"done": True, "items": items})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
