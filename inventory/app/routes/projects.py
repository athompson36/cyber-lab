"""Project planning proposals, AI BOM/design assistant, stock checks, and CSV/MD exports."""
from __future__ import annotations

import json
import re
from io import BytesIO
from urllib.parse import unquote

from flask import Blueprint, Response, jsonify, request, send_file, stream_with_context

from config import get_openai_api_key, get_openai_model
from project_ops import (
    bom_csv_digikey,
    bom_csv_mouser,
    check_bom_against_inventory,
    delete_proposal,
    get_controllers_in_inventory,
    list_proposals,
    load_proposal,
    save_proposal,
)
from project_templates import get_templates
from services.ai_client import get_openai_client, sse_event
from services.db import get_db, standalone_db

bp = Blueprint("projects", __name__)

PROJECT_PLANNING_SYSTEM = (
    "You are a project planning assistant for electronics/hardware projects. "
    "The user has an inventory list below; use it to suggest parts they might already have or need to buy. "
    "Help them develop their idea into a concrete plan. "
    "When you suggest specific parts, end your reply with a line starting exactly with 'BOM:' followed by a JSON array of objects, each with keys: name (string), part_number (string, optional), quantity (integer). "
    "Example: BOM: [{\"name\": \"ESP32 DevKit C\", \"part_number\": \"\", \"quantity\": 2}, {\"name\": \"10k resistor\", \"part_number\": \"\", \"quantity\": 10}] "
    "When the project involves a circuit or PCB, also output a DESIGN block for pinouts, wiring, schematic, and enclosure. "
    "Use exactly: DESIGN: then a single JSON object with keys: pin_outs (array of {pin, function, notes}), wiring (array of {from, to, net}), schematic (string: markdown description or block diagram notes for a schematic), enclosure (string: markdown notes for 3D-printed enclosure, dimensions and mounting). "
    "Example: DESIGN: {\"pin_outs\": [{\"pin\": \"GPIO21\", \"function\": \"I2C SDA\", \"notes\": \"\"}], \"wiring\": [{\"from\": \"ESP32.GPIO21\", \"to\": \"OLED.SDA\", \"net\": \"I2C_SDA\"}], \"schematic\": \"ESP32 I2C to OLED...\", \"enclosure\": \"Box 80x60x30mm, cutouts for USB and display.\"} "
    "You can also help with moving parts: to add an inventory item to this project's BOM, tell the user to open the Inventory tab, click the item, and use 'Add to project' to choose this project. To add a BOM row to their inventory, tell them to use 'Add to inventory' next to that row in the Parts BOM section."
)


def parse_bom_from_ai_text(text: str):
    """Extract BOM JSON array from AI reply."""
    if not text:
        return []
    idx = text.upper().find("BOM:")
    if idx >= 0:
        start = text.find("[", idx)
        if start >= 0:
            depth = 1
            i = start + 1
            while i < len(text) and depth > 0:
                c = text[i]
                if c in "[{":
                    depth += 1
                elif c in "]}":
                    depth -= 1
                elif c == '"' and depth > 0:
                    i += 1
                    while i < len(text) and (text[i] != '"' or text[i - 1] == "\\"):
                        i += 1
                i += 1
            if depth == 0:
                try:
                    return json.loads(text[start:i])
                except json.JSONDecodeError:
                    pass
    m = re.search(r"```(?:json)?\s*(\[[\s\S]*?\])\s*```", text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    return []


def parse_design_from_ai_text(text: str):
    """Extract hardware design (pin_outs, wiring, schematic, enclosure) from AI reply."""
    out = {"pin_outs": [], "wiring": [], "schematic": "", "enclosure": ""}
    if not text:
        return out
    idx = text.upper().find("DESIGN:")
    if idx >= 0:
        start = text.find("{", idx)
        if start >= 0:
            depth = 1
            i = start + 1
            while i < len(text) and depth > 0:
                c = text[i]
                if c in "[{":
                    depth += 1
                elif c in "]}":
                    depth -= 1
                elif c == '"' and depth > 0:
                    i += 1
                    while i < len(text) and (text[i] != '"' or text[i - 1] == "\\"):
                        i += 1
                i += 1
            if depth == 0:
                try:
                    obj = json.loads(text[start:i])
                    out["pin_outs"] = obj.get("pin_outs") if isinstance(obj.get("pin_outs"), list) else out["pin_outs"]
                    out["wiring"] = obj.get("wiring") if isinstance(obj.get("wiring"), list) else out["wiring"]
                    if isinstance(obj.get("schematic"), str):
                        out["schematic"] = obj["schematic"].strip()
                    if isinstance(obj.get("enclosure"), str):
                        out["enclosure"] = obj["enclosure"].strip()
                    return out
                except json.JSONDecodeError:
                    pass
    for marker, key in [("PINOUTS:", "pin_outs"), ("WIRING:", "wiring")]:
        i = text.upper().find(marker)
        if i >= 0:
            start = text.find("[", i)
            if start >= 0:
                depth = 1
                j = start + 1
                while j < len(text) and depth > 0:
                    c = text[j]
                    if c in "[{":
                        depth += 1
                    elif c in "]}":
                        depth -= 1
                    j += 1
                if depth == 0:
                    try:
                        out[key] = json.loads(text[start:j])
                    except json.JSONDecodeError:
                        pass
    for marker, key in [("SCHEMATIC:", "schematic"), ("ENCLOSURE:", "enclosure")]:
        i = text.upper().find(marker)
        if i >= 0:
            end = len(text)
            for other in ["DESIGN:", "BOM:", "PINOUTS:", "WIRING:", "SCHEMATIC:", "ENCLOSURE:"]:
                if other == marker:
                    continue
                j = text.upper().find(other, i + len(marker))
                if 0 <= j < end:
                    end = j
            out[key] = text[i + len(marker):end].strip()
    return out


def _build_project_ai_prompt(conn, project_id: str, message: str) -> str:
    inventory_summary = ""
    if conn:
        try:
            rows = conn.execute(
                "SELECT id, name, part_number, category, quantity FROM items ORDER BY category, name LIMIT 500"
            ).fetchall()
            inventory_summary = "\n".join(
                f"- {r[1]} (id={r[0]}, part_number={r[2] or '—'}, category={r[3]}, qty={r[4]})"
                for r in rows
            )
        except Exception:
            pass
        if not inventory_summary:
            inventory_summary = "No inventory items loaded."
    else:
        inventory_summary = "Inventory database not available."

    project_context = ""
    existing_bom = []
    if project_id:
        proj = load_proposal(project_id)
        if proj:
            project_context = f"Project: {proj.get('title') or 'Untitled'}. {proj.get('description') or ''}"
            conv = proj.get("conversation") or []
            if conv:
                project_context += "\nPrevious conversation:\n" + "\n".join(
                    f"{c.get('role', 'user')}: {c.get('content', '')[:200]}"
                    for c in conv[-8:]
                )
            existing_bom = proj.get("parts_bom") or []

    user_content = f"Inventory (id, name, part_number, category, qty):\n{inventory_summary}\n\n"
    if project_context:
        user_content += f"{project_context}\n\n"
    if existing_bom:
        user_content += f"Current BOM: {json.dumps(existing_bom)}\n\n"
    user_content += f"User: {message}"
    return user_content


def _stock_check_bom(conn, suggested_bom: list) -> list:
    if not suggested_bom:
        return []
    if conn:
        try:
            return check_bom_against_inventory(conn, suggested_bom)
        except Exception:
            pass
    return [
        {
            "name": r.get("name"),
            "part_number": r.get("part_number"),
            "quantity": r.get("quantity", 0),
            "in_stock": None,
            "qty_on_hand": None,
            "shortfall": None,
        }
        for r in suggested_bom
    ]


@bp.route("/api/projects/templates")
def api_projects_templates():
    controller = (request.args.get("controller") or "").strip()
    try:
        out = get_templates(controller or None)
        if not controller:
            conn = get_db()
            out["inventory_controller_ids"] = get_controllers_in_inventory(conn) if conn else []
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e), "controllers": [], "templates": [], "inventory_controller_ids": []}), 500


@bp.route("/api/projects", methods=["GET"])
def api_projects_list():
    try:
        return jsonify({"projects": list_proposals()})
    except Exception as e:
        return jsonify({"error": str(e), "projects": []}), 500


@bp.route("/api/projects", methods=["POST"])
def api_projects_create():
    data = request.get_json() or {}
    if not (data.get("title") or "").strip():
        return jsonify({"error": "title required"}), 400
    data.setdefault("parts_bom", [])
    data.setdefault("conversation", [])
    try:
        pid = save_proposal(data)
        return jsonify({"id": pid, "project": load_proposal(pid)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/projects/<proposal_id>", methods=["GET"])
def api_projects_get(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    return jsonify(proj)


@bp.route("/api/projects/<proposal_id>", methods=["PUT"])
def api_projects_update(proposal_id):
    existing = load_proposal(proposal_id)
    if existing is None:
        return jsonify({"error": "Not found"}), 404
    data = request.get_json() or {}
    for key in (
        "title", "description", "idea_summary", "parts_bom", "conversation", "conversation_summary",
        "pin_outs", "wiring", "schematic", "enclosure", "controller",
    ):
        if key in data:
            existing[key] = data[key]
    existing["id"] = proposal_id
    try:
        save_proposal(existing)
        return jsonify(load_proposal(proposal_id))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/projects/<proposal_id>", methods=["DELETE"])
def api_projects_delete(proposal_id):
    if not delete_proposal(proposal_id):
        return jsonify({"error": "Not found"}), 404
    return jsonify({"success": True})


@bp.route("/api/projects/ai", methods=["POST"])
def api_projects_ai():
    data = request.get_json() or {}
    message = (data.get("message") or "").strip()
    project_id = (data.get("project_id") or "").strip()
    if not message:
        return jsonify({"error": "message required"}), 400

    conn = get_db()
    user_content = _build_project_ai_prompt(conn, project_id, message)
    reply_text = ""
    suggested_bom = []
    suggested_design = {"pin_outs": [], "wiring": [], "schematic": "", "enclosure": ""}

    if get_openai_api_key():
        try:
            client = get_openai_client()
            resp = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": PROJECT_PLANNING_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=1200,
            )
            reply_text = (resp.choices[0].message.content or "").strip()
            suggested_bom = parse_bom_from_ai_text(reply_text)
            suggested_design = parse_design_from_ai_text(reply_text)
        except Exception as e:
            reply_text = f"(AI error: {e})"
    else:
        reply_text = "Set an API key in AI API settings to use project planning with AI."

    return jsonify({
        "reply": reply_text,
        "suggested_bom": _stock_check_bom(conn, suggested_bom),
        "suggested_design": suggested_design,
        "project_id": project_id or None,
    })


@bp.route("/api/projects/ai/stream", methods=["POST"])
def api_projects_ai_stream():
    data = request.get_json() or {}
    message = (data.get("message") or "").strip()
    project_id = (data.get("project_id") or "").strip()
    if not message:
        return jsonify({"error": "message required"}), 400

    conn = get_db()
    user_content = _build_project_ai_prompt(conn, project_id, message)

    def generate():
        reply_text = ""
        if not get_openai_api_key():
            yield sse_event({"delta": "Set an API key in AI API settings to use project planning with AI."})
            yield sse_event({"done": True, "suggested_bom": [], "suggested_design": {"pin_outs": [], "wiring": [], "schematic": "", "enclosure": ""}})
            return
        try:
            client = get_openai_client()
            stream = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": PROJECT_PLANNING_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=1200,
                stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    reply_text += content
                    yield sse_event({"delta": content})
        except Exception as e:
            reply_text = ""
            yield sse_event({"delta": f"(AI error: {e})"})

        suggested_bom = parse_bom_from_ai_text(reply_text)
        suggested_design = parse_design_from_ai_text(reply_text)
        with standalone_db() as stream_conn:
            bom_with_stock = _stock_check_bom(stream_conn, suggested_bom)
        yield sse_event({"done": True, "suggested_bom": bom_with_stock, "suggested_design": suggested_design})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@bp.route("/api/projects/<proposal_id>/bom/items", methods=["POST"])
def api_projects_bom_add_item(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Project not found"}), 404
    data = request.get_json() or {}
    item_id = (data.get("item_id") or "").strip()
    if not item_id:
        return jsonify({"error": "item_id required"}), 400
    conn = get_db()
    if not conn:
        return jsonify({"error": "Database not found"}), 503
    row = conn.execute("SELECT id, name, part_number, quantity FROM items WHERE id = ?", (unquote(item_id),)).fetchone()
    if not row:
        return jsonify({"error": "Inventory item not found"}), 404
    qty = max(1, int(data.get("quantity") or row[3] or 1))
    bom = proj.get("parts_bom") or []
    entry = {"name": row[1], "part_number": row[2] or "", "quantity": qty}
    if entry.get("part_number") == "":
        del entry["part_number"]
    bom.append(entry)
    proj["parts_bom"] = bom
    try:
        save_proposal(proj)
        return jsonify(load_proposal(proposal_id))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/projects/<proposal_id>/bom/items/<int:index>", methods=["DELETE"])
def api_projects_bom_remove_item(proposal_id, index):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Project not found"}), 404
    bom = proj.get("parts_bom") or []
    if index < 0 or index >= len(bom):
        return jsonify({"error": "Invalid BOM index"}), 400
    bom.pop(index)
    proj["parts_bom"] = bom
    try:
        save_proposal(proj)
        return jsonify(load_proposal(proposal_id))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/projects/<proposal_id>/check-inventory", methods=["GET"])
def api_projects_check_inventory(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    bom = proj.get("parts_bom") or []
    conn = get_db()
    if not conn:
        return jsonify({"bom": [], "error": "Database not available"})
    return jsonify({"bom": check_bom_against_inventory(conn, bom)})


@bp.route("/api/projects/<proposal_id>/bom/digikey", methods=["GET"])
def api_projects_bom_digikey(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    buf = BytesIO(bom_csv_digikey(proj.get("parts_bom") or []).encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"bom_digikey_{proposal_id}.csv")


@bp.route("/api/projects/<proposal_id>/bom/mouser", methods=["GET"])
def api_projects_bom_mouser(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    buf = BytesIO(bom_csv_mouser(proj.get("parts_bom") or []).encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"bom_mouser_{proposal_id}.csv")


def _pinout_csv(rows):
    lines = ["Pin,Function,Notes"]
    for r in rows or []:
        pin = (r.get("pin") or "").replace('"', '""')
        fn = (r.get("function") or "").replace('"', '""')
        notes = (r.get("notes") or "").replace('"', '""')
        lines.append(f'"{pin}","{fn}","{notes}"')
    return "\n".join(lines)


def _wiring_csv(rows):
    lines = ["From,To,Net"]
    for r in rows or []:
        fr = (r.get("from") or "").replace('"', '""')
        to = (r.get("to") or "").replace('"', '""')
        net = (r.get("net") or "").replace('"', '""')
        lines.append(f'"{fr}","{to}","{net}"')
    return "\n".join(lines)


@bp.route("/api/projects/<proposal_id>/export/pinout", methods=["GET"])
def api_projects_export_pinout(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    buf = BytesIO(_pinout_csv(proj.get("pin_outs") or []).encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"pinout_{proposal_id}.csv")


@bp.route("/api/projects/<proposal_id>/export/wiring", methods=["GET"])
def api_projects_export_wiring(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    buf = BytesIO(_wiring_csv(proj.get("wiring") or []).encode("utf-8"))
    return send_file(buf, mimetype="text/csv", as_attachment=True, download_name=f"wiring_{proposal_id}.csv")


@bp.route("/api/projects/<proposal_id>/export/schematic", methods=["GET"])
def api_projects_export_schematic(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    text = proj.get("schematic") or "# Schematic\n\n(No schematic notes yet.)"
    buf = BytesIO(text.encode("utf-8"))
    return send_file(buf, mimetype="text/markdown", as_attachment=True, download_name=f"schematic_{proposal_id}.md")


@bp.route("/api/projects/<proposal_id>/export/enclosure", methods=["GET"])
def api_projects_export_enclosure(proposal_id):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    text = proj.get("enclosure") or "# Enclosure\n\n(No enclosure notes yet.)"
    buf = BytesIO(text.encode("utf-8"))
    return send_file(buf, mimetype="text/markdown", as_attachment=True, download_name=f"enclosure_{proposal_id}.md")
