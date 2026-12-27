"""Project planning proposals, dimension-aware AI BOM/DESIGN assistant, 3D/PCB exporters, and maker-site sync (Phase 4)."""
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
from services import cad_exporter, maker_sites
from services.ai_client import get_openai_client, sse_event
from services.db import get_db, standalone_db

bp = Blueprint("projects", __name__)

PROJECT_PLANNING_SYSTEM = (
    "You are a project planning & mechanical/PCB design assistant for electronics/hardware projects. "
    "The user's inventory list below includes mechanical dimensions (length_mm x width_mm x height_mm, footprint, mounting) "
    "and any available datasheet design_context excerpts; use them to suggest parts they already have or need to buy, "
    "size the PCB and enclosure accurately, and place components cleanly without collisions. "
    "When you suggest specific parts, end your reply with a line starting exactly with 'BOM:' followed by a JSON array of objects, "
    "each with keys: name (string), part_number (string, optional), quantity (integer). "
    "Example: BOM: [{\"name\": \"ESP32 DevKit C\", \"part_number\": \"\", \"quantity\": 2}, {\"name\": \"10k resistor\", \"part_number\": \"\", \"quantity\": 10}] "
    "When the project involves a circuit, PCB, or enclosure, also output a DESIGN block. "
    "Use exactly: DESIGN: then a single JSON object with keys: "
    "pin_outs (array of {pin, function, notes}), "
    "wiring (array of {from, to, net}), "
    "schematic (string: markdown description or block diagram notes), "
    "enclosure (string: markdown notes for 3D-printed enclosure, dimensions, cutouts, mounting), "
    "placements (optional array of {part_id, name, ref_des, x_mm, y_mm, z_mm, length_mm, width_mm, height_mm, rotation_deg, footprint, mounting}), "
    "enclosure_params (optional object {inner_length_mm, inner_width_mm, inner_height_mm, wall_mm, lid, cutouts: [{name, face, x_mm, y_mm, width_mm, height_mm, shape}]}), "
    "pcb_outline (optional object {length_mm, width_mm, thickness_mm, layers}). "
    "You can also remind the user that they can export STL/3MF/OBJ/STEP enclosures, KiCad/Gerber PCBs, and prepare uploads to JLCPCB/PCBWay/OSHPark/Printables directly from this tab."
)


def _empty_design() -> dict:
    return {
        "pin_outs": [],
        "wiring": [],
        "schematic": "",
        "enclosure": "",
        "placements": [],
        "enclosure_params": {},
        "pcb_outline": {},
    }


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
    """Extract hardware design (pin_outs, wiring, schematic, enclosure, placements, enclosure_params, pcb_outline)."""
    out = _empty_design()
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
                    if isinstance(obj.get("pin_outs"), list):
                        out["pin_outs"] = obj["pin_outs"]
                    if isinstance(obj.get("wiring"), list):
                        out["wiring"] = obj["wiring"]
                    if isinstance(obj.get("schematic"), str):
                        out["schematic"] = obj["schematic"].strip()
                    if isinstance(obj.get("enclosure"), str):
                        out["enclosure"] = obj["enclosure"].strip()
                    if isinstance(obj.get("placements"), list):
                        out["placements"] = obj["placements"]
                    if isinstance(obj.get("enclosure_params"), dict):
                        out["enclosure_params"] = obj["enclosure_params"]
                    if isinstance(obj.get("pcb_outline"), dict):
                        out["pcb_outline"] = obj["pcb_outline"]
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
                "SELECT id, name, part_number, category, quantity, specs FROM items ORDER BY category, name LIMIT 500"
            ).fetchall()
            lines = []
            for r in rows:
                dims = cad_exporter.extract_item_dimensions(r[5])
                dim_note = ""
                if dims.get("length_mm") and dims.get("width_mm"):
                    h_part = f"x{dims['height_mm']}" if dims.get("height_mm") else ""
                    fp = f", footprint={dims['footprint']}" if dims.get("footprint") else ""
                    mt = f", mounting={dims['mounting']}" if dims.get("mounting") else ""
                    dim_note = f" [{dims['length_mm']}x{dims['width_mm']}{h_part}mm{fp}{mt}]"
                lines.append(f"- {r[1]} (id={r[0]}, part_number={r[2] or '—'}, category={r[3]}, qty={r[4]}){dim_note}")
            inventory_summary = "\n".join(lines)
        except Exception:
            pass
        if not inventory_summary:
            inventory_summary = "No inventory items loaded."
    else:
        inventory_summary = "Inventory database not available."

    project_context = ""
    existing_bom = []
    controller = ""
    if project_id:
        proj = load_proposal(project_id)
        if proj:
            controller = proj.get("controller") or ""
            use_case = proj.get("use_case") or ""
            project_context = f"Project: {proj.get('title') or 'Untitled'}. {proj.get('description') or ''}"
            if use_case:
                project_context += f"\nUse case: {use_case}"
            conv = proj.get("conversation") or []
            if conv:
                project_context += "\nPrevious conversation:\n" + "\n".join(
                    f"{c.get('role', 'user')}: {c.get('content', '')[:200]}"
                    for c in conv[-8:]
                )
            existing_bom = proj.get("parts_bom") or []

    design_ctx = cad_exporter.load_design_context_snippets(existing_bom, controller=controller)

    user_content = f"Inventory (with mechanical dimensions where available):\n{inventory_summary}\n\n"
    if design_ctx:
        user_content += f"Datasheet / Mechanical Design Context:\n{design_ctx}\n\n"
    if project_context:
        user_content += f"{project_context}\n\n"
    if existing_bom:
        bom_dims = cad_exporter.lookup_bom_dimensions(conn, existing_bom)
        user_content += f"Current BOM (resolved dimensions): {json.dumps(bom_dims)}\n\n"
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
        "title", "description", "idea_summary", "use_case", "parts_bom", "conversation", "conversation_summary",
        "pin_outs", "wiring", "schematic", "enclosure", "placements", "enclosure_params", "pcb_outline",
        "maker_links", "controller",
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


@bp.route("/api/projects/<proposal_id>/geometry", methods=["GET"])
def api_projects_geometry(proposal_id):
    """Return resolved 3D enclosure, PCB outline, and placed BOM parts for Three.js & CAD exporters."""
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    geom = cad_exporter.resolve_design_geometry(proj, conn=get_db())
    return jsonify({"project_id": proposal_id, "geometry": geom})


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
    suggested_design = _empty_design()

    if get_openai_api_key():
        try:
            client = get_openai_client()
            resp = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": PROJECT_PLANNING_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=1400,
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
            yield sse_event({"done": True, "suggested_bom": [], "suggested_design": _empty_design()})
            return
        try:
            client = get_openai_client()
            stream = client.chat.completions.create(
                model=get_openai_model(),
                messages=[
                    {"role": "system", "content": PROJECT_PLANNING_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=1400,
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
    """Export enclosure in markdown (default) or 3D CAD formats: ?format=md|scad|stl|obj|3mf|step."""
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    fmt = (request.args.get("format") or "md").strip().lower()
    if fmt == "md":
        text = proj.get("enclosure") or "# Enclosure\n\n(No enclosure notes yet.)"
        buf = BytesIO(text.encode("utf-8"))
        return send_file(buf, mimetype="text/markdown", as_attachment=True, download_name=f"enclosure_{proposal_id}.md")
    try:
        _, raw, mime, fname = cad_exporter.export_enclosure_artifact(proj, fmt=fmt, conn=get_db())
        return send_file(BytesIO(raw), mimetype=mime, as_attachment=True, download_name=fname)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)[:250]}), 500


@bp.route("/api/projects/<proposal_id>/export/pcb", methods=["GET"])
def api_projects_export_pcb(proposal_id):
    """Export PCB fabrication/EDA package: ?format=gerber|kicad|netlist."""
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    fmt = (request.args.get("format") or "gerber").strip().lower()
    try:
        _, raw, mime, fname = cad_exporter.export_pcb_artifact(proj, fmt=fmt, conn=get_db())
        return send_file(BytesIO(raw), mimetype=mime, as_attachment=True, download_name=fname)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)[:250]}), 500


# --- Maker Sites Catalog, Credentials, Revision Links & Upload Prep (Task 4.4) ---


@bp.route("/api/maker-sites", methods=["GET"])
def api_maker_sites_list():
    return jsonify({"sites": maker_sites.list_maker_sites_public()})


@bp.route("/api/maker-sites/<site_id>/config", methods=["POST"])
def api_maker_sites_config(site_id: str):
    data = request.get_json() or {}
    ok, res = maker_sites.save_maker_site_config(
        site_id,
        username=data.get("username"),
        api_token=data.get("api_token"),
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "config": res})


@bp.route("/api/projects/<proposal_id>/maker-links", methods=["GET", "POST"])
def api_projects_maker_links(proposal_id: str):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    if request.method == "GET":
        return jsonify({"links": maker_sites.get_project_maker_links(proposal_id)})
    data = request.get_json() or {}
    ok, res = maker_sites.add_project_maker_link(
        proposal_id,
        site_id=str(data.get("site_id") or data.get("site") or ""),
        url=str(data.get("url") or ""),
        external_id=str(data.get("external_id") or ""),
        revision=str(data.get("revision") or ""),
        notes=str(data.get("notes") or ""),
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "link": res}), 201


@bp.route("/api/projects/<proposal_id>/maker-links/<link_id>", methods=["DELETE"])
def api_projects_maker_links_delete(proposal_id: str, link_id: str):
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    if not maker_sites.delete_project_maker_link(proposal_id, link_id):
        return jsonify({"error": "Link not found"}), 404
    return jsonify({"success": True})


@bp.route("/api/projects/<proposal_id>/upload-to", methods=["POST"])
def api_projects_upload_to(proposal_id: str):
    """Build native CAD/PCB export artifact for a maker site and return download + upload URLs."""
    proj = load_proposal(proposal_id)
    if proj is None:
        return jsonify({"error": "Not found"}), 404
    data = request.get_json(silent=True) or {}
    site_id = (request.args.get("site") or data.get("site") or data.get("site_id") or "").strip()
    if not site_id:
        return jsonify({"success": False, "error": "site required (e.g. jlcpcb, pcbway, oshpark, printables, thingiverse, thangs)"}), 400
    ok, res = maker_sites.prepare_upload_package(proj, site_id, conn=get_db())
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, **res})
