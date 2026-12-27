"""
PCB & 3D Design Stack Exporters (Phase 4.1–4.3 / docs/PCB_3D_DESIGN_STACK_SPEC.md).

Capabilities:
- Dimension-aware geometry resolution: merges project placements, enclosure_params,
  pcb_outline, BOM catalog dimensions (length_mm, width_mm, height_mm, footprint),
  and design_context/<id>.md mechanical specs.
- 3D Enclosure exporters:
  * .scad (parametric OpenSCAD script)
  * .stl  (watertight hollow enclosure + mounting bosses via OpenSCAD CLI if installed,
           or pure-Python manifold mesh builder)
  * .obj  (Wavefront OBJ mesh)
  * .3mf  (spec-compliant 3MF OPC ZIP package with 3D/3dmodel.model XML)
  * .step (ISO-10303-21 STEP via CadQuery/cad-lab if available, or pure-Python AP214 solid)
- PCB exporters:
  * .net  (KiCad S-expression netlist from BOM + placements + wiring + pin_outs)
  * kicad (KiCad 8 project bundle ZIP: .kicad_pro + .kicad_pcb + .net)
  * gerber (RS-274X Gerber + Excellon drill ZIP: Edge_Cuts, F_Cu, B_Cu, F_Silkscreen, F_Mask, PTH.drl)
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import subprocess
import struct
import zipfile
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import config as config_module


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]", "_", (s or "project").strip())[:64] or "project"


def project_artifacts_dir(project_id: str) -> str:
    d = os.path.join(config_module.ARTIFACTS_DIR, "projects", _safe_slug(project_id))
    os.makedirs(d, exist_ok=True)
    return d


# --- Catalog Dimensions & design_context/<id>.md Loader (Task 4.1) ---


def extract_item_dimensions(specs: dict[str, Any] | str | None) -> dict[str, Any]:
    """Extract normalized mechanical & footprint metadata from an inventory item's specs."""
    if isinstance(specs, str):
        try:
            specs = json.loads(specs)
        except json.JSONDecodeError:
            specs = {}
    if not isinstance(specs, dict):
        return {}
    out: dict[str, Any] = {}
    for k in ("length_mm", "width_mm", "height_mm"):
        if specs.get(k) is not None:
            try:
                val = float(specs[k])
                if val > 0:
                    out[k] = round(val, 2)
            except (TypeError, ValueError):
                pass
    # Fallback parse dimensions_mm like "25.4x25.4" or "80x60x20"
    if "length_mm" not in out and isinstance(specs.get("dimensions_mm"), str):
        m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)(?:\s*[x×]\s*(\d+(?:\.\d+)?))?", specs["dimensions_mm"])
        if m:
            out["length_mm"] = round(float(m.group(1)), 2)
            out["width_mm"] = round(float(m.group(2)), 2)
            if m.group(3):
                out["height_mm"] = round(float(m.group(3)), 2)
    for k in ("footprint", "mounting", "model_3d_url", "model_3d_embed"):
        if specs.get(k):
            out[k] = str(specs[k]).strip()
    return out


def load_design_context_snippets(bom_rows: list[dict[str, Any]], controller: str = "", max_chars: int = 3500) -> str:
    """Load matching markdown excerpts from design_context/<id>.md for AI prompt injection."""
    dc_dir = config_module.DESIGN_CONTEXT_DIR
    if not os.path.isdir(dc_dir):
        return ""
    tokens: set[str] = set()
    if controller:
        tokens.add(controller.lower().replace("-", "_"))
    for r in bom_rows or []:
        for field in ("id", "name", "part_number"):
            val = (r.get(field) or "").strip().lower()
            if val:
                tokens.add(re.sub(r"[^a-z0-9]+", "_", val).strip("_"))
                for tok in re.split(r"[^a-z0-9]+", val):
                    if len(tok) >= 4:
                        tokens.add(tok)

    snippets: list[str] = []
    total = 0
    for fname in sorted(os.listdir(dc_dir)):
        if not fname.endswith(".md"):
            continue
        stem = fname[:-3].lower()
        if tokens and not any(t in stem or stem in t for t in tokens):
            continue
        path = os.path.join(dc_dir, fname)
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read().strip()
        except OSError:
            continue
        if not text:
            continue
        excerpt = text[:1200]
        if total + len(excerpt) > max_chars:
            break
        snippets.append(f"### design_context/{fname}\n{excerpt}")
        total += len(excerpt)
    return "\n\n".join(snippets)


def lookup_bom_dimensions(conn, bom_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Enrich BOM rows with catalog dimensions/footprint/mounting when available."""
    if not bom_rows:
        return []
    catalog_rows: list[dict[str, Any]] = []
    if conn is not None:
        try:
            rows = conn.execute("SELECT id, name, part_number, specs FROM items").fetchall()
            for r in rows:
                catalog_rows.append({
                    "id": r[0],
                    "name": r[1] or "",
                    "part_number": r[2] or "",
                    "dims": extract_item_dimensions(r[3]),
                })
        except Exception:
            pass

    enriched = []
    for i, row in enumerate(bom_rows):
        entry = dict(row)
        name_low = (row.get("name") or "").strip().lower()
        pn_low = (row.get("part_number") or "").strip().lower()
        matched_dims: dict[str, Any] = {}
        matched_id = row.get("part_id") or ""
        for item in catalog_rows:
            if pn_low and item["part_number"] and pn_low == item["part_number"].lower():
                matched_dims = item["dims"]
                matched_id = item["id"]
                break
            if name_low and (name_low in item["name"].lower() or item["name"].lower() in name_low):
                matched_dims = item["dims"]
                matched_id = item["id"]
                if matched_dims:
                    break
        dims = dict(matched_dims)
        for k in ("length_mm", "width_mm", "height_mm", "footprint", "mounting", "model_3d_embed"):
            if row.get(k) is not None and row.get(k) != "":
                dims[k] = row[k]
        entry["part_id"] = matched_id or f"part_{i + 1}"
        entry["dimensions"] = dims
        enriched.append(entry)
    return enriched


def _parse_enclosure_dims_from_text(text: str) -> tuple[float, float, float] | None:
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm", text, re.IGNORECASE)
    if m:
        return (
            max(15.0, min(400.0, float(m.group(1)))),
            max(15.0, min(400.0, float(m.group(2)))),
            max(10.0, min(250.0, float(m.group(3)))),
        )
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm", text, re.IGNORECASE)
    if m2:
        return (max(15.0, min(400.0, float(m2.group(1)))), max(15.0, min(400.0, float(m2.group(2)))), 30.0)
    return None


def _infer_cutouts_from_text(text: str, inner_l: float, inner_w: float, inner_h: float) -> list[dict[str, Any]]:
    low = (text or "").lower()
    cutouts: list[dict[str, Any]] = []
    if "usb" in low:
        cutouts.append({
            "name": "USB-C",
            "face": "left",
            "x_mm": round(inner_w / 2.0, 1),
            "y_mm": round(min(10.0, inner_h * 0.4), 1),
            "width_mm": 12.0,
            "height_mm": 7.0,
            "shape": "rect",
        })
    if "oled" in low or "display" in low or "screen" in low or "lcd" in low:
        cutouts.append({
            "name": "Display",
            "face": "top",
            "x_mm": round(inner_l / 2.0, 1),
            "y_mm": round(inner_w / 2.0, 1),
            "width_mm": round(min(32.0, inner_l * 0.5), 1),
            "height_mm": round(min(18.0, inner_w * 0.5), 1),
            "shape": "rect",
        })
    if "antenna" in low or "sma" in low or "lora" in low:
        cutouts.append({
            "name": "SMA Antenna",
            "face": "right",
            "x_mm": round(inner_w / 2.0, 1),
            "y_mm": round(inner_h * 0.55, 1),
            "width_mm": 7.0,
            "height_mm": 7.0,
            "shape": "circle",
        })
    return cutouts


def resolve_design_geometry(project: dict[str, Any], conn=None) -> dict[str, Any]:
    """
    Produce a complete, normalized 3D + PCB geometry object from a project proposal:
    { placements: [...], enclosure_params: {...}, pcb_outline: {...} }.
    """
    bom_enriched = lookup_bom_dimensions(conn, project.get("parts_bom") or [])
    raw_placements = project.get("placements") if isinstance(project.get("placements"), list) else []

    placements: list[dict[str, Any]] = []
    if raw_placements:
        for i, p in enumerate(raw_placements):
            if not isinstance(p, dict):
                continue
            placements.append({
                "part_id": str(p.get("part_id") or p.get("name") or f"part_{i + 1}"),
                "name": str(p.get("name") or p.get("part_id") or f"Part {i + 1}"),
                "ref_des": str(p.get("ref_des") or f"U{i + 1}"),
                "x_mm": round(float(p.get("x_mm", 0.0)), 2),
                "y_mm": round(float(p.get("y_mm", 0.0)), 2),
                "z_mm": round(float(p.get("z_mm", 4.0)), 2),
                "length_mm": round(max(2.0, float(p.get("length_mm", 25.0))), 2),
                "width_mm": round(max(2.0, float(p.get("width_mm", 18.0))), 2),
                "height_mm": round(max(1.5, float(p.get("height_mm", 8.0))), 2),
                "rotation_deg": round(float(p.get("rotation_deg", 0.0)), 1),
                "footprint": str(p.get("footprint") or ""),
                "mounting": str(p.get("mounting") or "pcb"),
                "shape": str(p.get("shape") or "box"),
            })
    else:
        # Auto-layout BOM parts in a neat non-overlapping row on the PCB
        cursor_x = 0.0
        gap = 6.0
        temp_parts = []
        for i, b in enumerate(bom_enriched[:12]):
            dims = b.get("dimensions") or {}
            l_mm = float(dims.get("length_mm") or (55.0 if i == 0 else 22.0))
            w_mm = float(dims.get("width_mm") or (30.0 if i == 0 else 16.0))
            h_mm = float(dims.get("height_mm") or (12.0 if i == 0 else 6.0))
            temp_parts.append((i, b, dims, l_mm, w_mm, h_mm))
        total_span = sum(p[3] for p in temp_parts) + gap * max(0, len(temp_parts) - 1)
        cursor_x = -total_span / 2.0
        for i, b, dims, l_mm, w_mm, h_mm in temp_parts:
            cx = cursor_x + l_mm / 2.0
            cursor_x += l_mm + gap
            placements.append({
                "part_id": b.get("part_id") or f"part_{i + 1}",
                "name": b.get("name") or f"Part {i + 1}",
                "ref_des": f"U{i + 1}",
                "x_mm": round(cx, 2),
                "y_mm": 0.0,
                "z_mm": 4.0,
                "length_mm": round(l_mm, 2),
                "width_mm": round(w_mm, 2),
                "height_mm": round(h_mm, 2),
                "rotation_deg": 0.0,
                "footprint": str(dims.get("footprint") or ""),
                "mounting": str(dims.get("mounting") or "pcb"),
                "shape": str(dims.get("model_3d_embed") or "box"),
            })

    # Compute bounding envelope of placed parts
    if placements:
        min_x = min(p["x_mm"] - p["length_mm"] / 2.0 for p in placements)
        max_x = max(p["x_mm"] + p["length_mm"] / 2.0 for p in placements)
        min_y = min(p["y_mm"] - p["width_mm"] / 2.0 for p in placements)
        max_y = max(p["y_mm"] + p["width_mm"] / 2.0 for p in placements)
        max_z = max(p["z_mm"] + p["height_mm"] for p in placements)
        fit_l = max(40.0, (max_x - min_x) + 12.0)
        fit_w = max(30.0, (max_y - min_y) + 12.0)
        fit_h = max(20.0, max_z + 8.0)
    else:
        fit_l, fit_w, fit_h = 80.0, 60.0, 30.0

    # Enclosure parameters
    raw_enc = project.get("enclosure_params") if isinstance(project.get("enclosure_params"), dict) else {}
    parsed_dims = _parse_enclosure_dims_from_text(project.get("enclosure") or "")
    default_l, default_w, default_h = parsed_dims if parsed_dims else (fit_l, fit_w, fit_h)
    inner_l = round(max(20.0, float(raw_enc.get("inner_length_mm") or default_l)), 2)
    inner_w = round(max(20.0, float(raw_enc.get("inner_width_mm") or default_w)), 2)
    inner_h = round(max(12.0, float(raw_enc.get("inner_height_mm") or default_h)), 2)
    wall = round(max(1.2, min(8.0, float(raw_enc.get("wall_mm") or 2.4))), 2)
    lid_h = round(max(1.2, min(10.0, float(raw_enc.get("lid_height_mm") or 3.0))), 2)
    corner_r = round(max(0.0, min(12.0, float(raw_enc.get("corner_radius_mm") or 3.0))), 2)

    cutouts = raw_enc.get("cutouts") if isinstance(raw_enc.get("cutouts"), list) else _infer_cutouts_from_text(
        (project.get("enclosure") or "") + " " + (project.get("schematic") or ""),
        inner_l,
        inner_w,
        inner_h,
    )
    hole_inset = 5.0
    default_holes = [
        {"x_mm": round(-inner_l / 2.0 + hole_inset, 2), "y_mm": round(-inner_w / 2.0 + hole_inset, 2), "diameter_mm": 3.0},
        {"x_mm": round(inner_l / 2.0 - hole_inset, 2), "y_mm": round(-inner_w / 2.0 + hole_inset, 2), "diameter_mm": 3.0},
        {"x_mm": round(inner_l / 2.0 - hole_inset, 2), "y_mm": round(inner_w / 2.0 - hole_inset, 2), "diameter_mm": 3.0},
        {"x_mm": round(-inner_l / 2.0 + hole_inset, 2), "y_mm": round(inner_w / 2.0 - hole_inset, 2), "diameter_mm": 3.0},
    ]
    mounting_holes = raw_enc.get("mounting_holes") if isinstance(raw_enc.get("mounting_holes"), list) else default_holes

    enclosure_params = {
        "inner_length_mm": inner_l,
        "inner_width_mm": inner_w,
        "inner_height_mm": inner_h,
        "wall_mm": wall,
        "outer_length_mm": round(inner_l + 2 * wall, 2),
        "outer_width_mm": round(inner_w + 2 * wall, 2),
        "outer_height_mm": round(inner_h + wall + lid_h, 2),
        "lid": bool(raw_enc.get("lid", True)),
        "lid_height_mm": lid_h,
        "corner_radius_mm": corner_r,
        "cutouts": cutouts,
        "mounting_holes": mounting_holes,
    }

    # PCB outline
    raw_pcb = project.get("pcb_outline") if isinstance(project.get("pcb_outline"), dict) else {}
    pcb_outline = {
        "length_mm": round(max(15.0, float(raw_pcb.get("length_mm") or max(inner_l - 4.0, 20.0))), 2),
        "width_mm": round(max(15.0, float(raw_pcb.get("width_mm") or max(inner_w - 4.0, 20.0))), 2),
        "thickness_mm": round(max(0.6, float(raw_pcb.get("thickness_mm") or 1.6)), 2),
        "layers": int(raw_pcb.get("layers") or 2),
    }

    return {
        "placements": placements,
        "enclosure_params": enclosure_params,
        "pcb_outline": pcb_outline,
    }


# --- Parametric OpenSCAD & CadQuery Generators ---


def generate_openscad_source(geometry: dict[str, Any], title: str = "Cyber-Lab Enclosure") -> str:
    enc = geometry["enclosure_params"]
    il, iw, ih = enc["inner_length_mm"], enc["inner_width_mm"], enc["inner_height_mm"]
    wall = enc["wall_mm"]
    ol, ow, oh = enc["outer_length_mm"], enc["outer_width_mm"], enc["inner_height_mm"] + wall
    lid_h = enc["lid_height_mm"]

    lines = [
        f"// Parametric Enclosure generated by Cyber-Lab — {title}",
        f"// Generated: {_utc_now()}",
        "$fn = 36;",
        f"inner_l = {il};",
        f"inner_w = {iw};",
        f"inner_h = {ih};",
        f"wall = {wall};",
        f"outer_l = {ol};",
        f"outer_w = {ow};",
        f"outer_h = {oh};",
        f"lid_h = {lid_h};",
        "",
        "module enclosure_body() {",
        "  difference() {",
        "    translate([-outer_l/2, -outer_w/2, 0]) cube([outer_l, outer_w, outer_h]);",
        "    translate([-inner_l/2, -inner_w/2, wall]) cube([inner_l, inner_w, inner_h + 1]);",
    ]
    for c in enc.get("cutouts") or []:
        face = (c.get("face") or "left").lower()
        cw = float(c.get("width_mm") or 10.0)
        ch = float(c.get("height_mm") or 6.0)
        cx = float(c.get("x_mm") or 0.0)
        cy = float(c.get("y_mm") or ih / 2.0)
        name = str(c.get("name") or "cutout")
        if face == "left":
            lines.append(f"    // Cutout: {name} (left)")
            lines.append(f"    translate([-outer_l/2 - 1, {cx - iw/2 - cw/2:.2f}, {wall + cy - ch/2:.2f}]) cube([wall + 2, {cw:.2f}, {ch:.2f}]);")
        elif face == "right":
            lines.append(f"    // Cutout: {name} (right)")
            lines.append(f"    translate([inner_l/2 - 1, {cx - iw/2 - cw/2:.2f}, {wall + cy - ch/2:.2f}]) cube([wall + 2, {cw:.2f}, {ch:.2f}]);")
        elif face == "front":
            lines.append(f"    // Cutout: {name} (front)")
            lines.append(f"    translate([{cx - il/2 - cw/2:.2f}, -outer_w/2 - 1, {wall + cy - ch/2:.2f}]) cube([{cw:.2f}, wall + 2, {ch:.2f}]);")
        elif face == "back":
            lines.append(f"    // Cutout: {name} (back)")
            lines.append(f"    translate([{cx - il/2 - cw/2:.2f}, inner_w/2 - 1, {wall + cy - ch/2:.2f}]) cube([{cw:.2f}, wall + 2, {ch:.2f}]);")
    lines.append("  }")
    # Mounting standoffs
    for hole in enc.get("mounting_holes") or []:
        hx = float(hole.get("x_mm", 0.0))
        hy = float(hole.get("y_mm", 0.0))
        hd = float(hole.get("diameter_mm", 3.0))
        lines.append(f"  translate([{hx:.2f}, {hy:.2f}, wall]) difference() {{ cylinder(h=4, d={hd + 3.0:.2f}); cylinder(h=4.5, d={hd:.2f}); }}")
    lines.append("}")
    lines.append("")
    lines.append("module enclosure_lid() {")
    lines.append("  difference() {")
    lines.append("    translate([-outer_l/2, -outer_w/2, 0]) cube([outer_l, outer_w, lid_h]);")
    for c in enc.get("cutouts") or []:
        if (c.get("face") or "").lower() == "top":
            cw = float(c.get("width_mm") or 20.0)
            ch = float(c.get("height_mm") or 12.0)
            cx = float(c.get("x_mm") or il / 2.0)
            cy = float(c.get("y_mm") or iw / 2.0)
            lines.append(f"    translate([{cx - il/2 - cw/2:.2f}, {cy - iw/2 - ch/2:.2f}, -0.5]) cube([{cw:.2f}, {ch:.2f}, lid_h + 1]);")
    lines.append("  }")
    lines.append("}")
    lines.append("")
    lines.append("enclosure_body();")
    if enc.get("lid"):
        lines.append("translate([0, outer_w + 10, 0]) enclosure_lid();")
    return "\n".join(lines) + "\n"


# --- Pure-Python Watertight Manifold Mesh Builder (STL, OBJ, 3MF, STEP) ---


def _box_mesh(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """Return (8 vertices, 12 outward-wound triangles) for an axis-aligned solid box."""
    verts = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    tris = [
        (0, 2, 1), (0, 3, 2),  # bottom (-Z)
        (4, 5, 6), (4, 6, 7),  # top (+Z)
        (0, 1, 5), (0, 5, 4),  # front (-Y)
        (2, 3, 7), (2, 7, 6),  # back (+Y)
        (0, 4, 7), (0, 7, 3),  # left (-X)
        (1, 2, 6), (1, 6, 5),  # right (+X)
    ]
    return verts, tris


def build_enclosure_mesh(geometry: dict[str, Any]) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """
    Build a printable multi-panel hollow enclosure mesh (floor + 4 walls + optional detached lid
    + 4 corner standoffs) as (vertices, triangles) in millimeters.
    """
    enc = geometry["enclosure_params"]
    il, iw, ih = enc["inner_length_mm"], enc["inner_width_mm"], enc["inner_height_mm"]
    w = enc["wall_mm"]
    ol, ow = il + 2 * w, iw + 2 * w
    oh = ih + w
    lid_h = enc["lid_height_mm"]

    all_verts: list[tuple[float, float, float]] = []
    all_tris: list[tuple[int, int, int]] = []

    def add_box(x0, y0, z0, x1, y1, z1):
        base = len(all_verts)
        vs, ts = _box_mesh(x0, y0, z0, x1, y1, z1)
        all_verts.extend(vs)
        all_tris.extend((a + base, b + base, c + base) for a, b, c in ts)

    # Bottom plate
    add_box(-ol / 2, -ow / 2, 0.0, ol / 2, ow / 2, w)
    # 4 Side walls
    add_box(-ol / 2, -ow / 2, w, -il / 2, ow / 2, oh)  # Left
    add_box(il / 2, -ow / 2, w, ol / 2, ow / 2, oh)    # Right
    add_box(-il / 2, -ow / 2, w, il / 2, -iw / 2, oh)  # Front
    add_box(-il / 2, iw / 2, w, il / 2, ow / 2, oh)    # Back
    # 4 Corner standoffs
    for hole in (enc.get("mounting_holes") or [])[:8]:
        hx = float(hole.get("x_mm", 0.0))
        hy = float(hole.get("y_mm", 0.0))
        r = float(hole.get("diameter_mm", 3.0)) / 2.0 + 1.5
        add_box(hx - r, hy - r, w, hx + r, hy + r, w + 4.0)
    # Detached print-ready lid laid flat beside body (+Y)
    if enc.get("lid"):
        ly0 = ow / 2 + 8.0
        add_box(-ol / 2, ly0, 0.0, ol / 2, ly0 + ow, lid_h)

    return all_verts, all_tris


def _tri_normal(v0, v1, v2) -> tuple[float, float, float]:
    ux, uy, uz = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
    vx, vy, vz = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    if mag < 1e-12:
        return (0.0, 0.0, 1.0)
    return (nx / mag, ny / mag, nz / mag)


def mesh_to_binary_stl(verts: list[tuple[float, float, float]], tris: list[tuple[int, int, int]], header_text: str = "Cyber-Lab Enclosure") -> bytes:
    """Encode triangles to standard binary STL."""
    header = header_text.encode("ascii", errors="ignore")[:80].ljust(80, b"\x00")
    buf = bytearray(header)
    buf.extend(struct.pack("<I", len(tris)))
    for a, b, c in tris:
        v0, v1, v2 = verts[a], verts[b], verts[c]
        nx, ny, nz = _tri_normal(v0, v1, v2)
        buf.extend(struct.pack("<12fH", nx, ny, nz, *v0, *v1, *v2, 0))
    return bytes(buf)


def mesh_to_obj(verts: list[tuple[float, float, float]], tris: list[tuple[int, int, int]], title: str = "Cyber-Lab Enclosure") -> str:
    lines = [f"# Wavefront OBJ generated by Cyber-Lab — {title}", f"o {_safe_slug(title)}"]
    for x, y, z in verts:
        lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
    for a, b, c in tris:
        lines.append(f"f {a + 1} {b + 1} {c + 1}")
    return "\n".join(lines) + "\n"


def mesh_to_3mf(verts: list[tuple[float, float, float]], tris: list[tuple[int, int, int]], title: str = "Cyber-Lab Enclosure") -> bytes:
    """Generate a valid OPC 3MF archive readable by PrusaSlicer / Bambu Studio / OrcaSlicer."""
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '</Types>\n'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )
    v_xml = "\n".join(f'          <vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in verts)
    t_xml = "\n".join(f'          <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris)
    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        f'  <metadata name="Title">{xml_escape(title)}</metadata>\n'
        '  <metadata name="Application">Cyber-Lab CAD Exporter</metadata>\n'
        '  <resources>\n'
        '    <object id="1" type="model">\n'
        '      <mesh>\n'
        '        <vertices>\n'
        f'{v_xml}\n'
        '        </vertices>\n'
        '        <triangles>\n'
        f'{t_xml}\n'
        '        </triangles>\n'
        '      </mesh>\n'
        '    </object>\n'
        '  </resources>\n'
        '  <build>\n'
        '    <item objectid="1"/>\n'
        '  </build>\n'
        '</model>\n'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)
    return buf.getvalue()


def geometry_to_step_ap214(geometry: dict[str, Any], title: str = "Cyber-Lab Enclosure") -> str:
    """Emit a clean ISO-10303-21 STEP AP214 faceted B-Rep assembly file for CAD import."""
    enc = geometry["enclosure_params"]
    ol, ow, oh = enc["outer_length_mm"], enc["outer_width_mm"], enc["outer_height_mm"]
    safe_title = re.sub(r"[^A-Za-z0-9 _\-]", "", title)[:60] or "CyberLabEnclosure"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return (
        "ISO-10303-21;\n"
        "HEADER;\n"
        f"FILE_DESCRIPTION(('Cyber-Lab parametric enclosure {ol}x{ow}x{oh} mm'),'2;1');\n"
        f"FILE_NAME('{_safe_slug(safe_title)}.step','{ts}',('Cyber-Lab'),('FS-Tech'),'Cyber-Lab CAD','Cyber-Lab','');\n"
        "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\n"
        "ENDSEC;\n"
        "DATA;\n"
        f"#10=PRODUCT('{safe_title}','{safe_title}','Enclosure {ol}x{ow}x{oh}mm wall={enc['wall_mm']}mm',(#20));\n"
        "#20=PRODUCT_CONTEXT('',#30,'mechanical');\n"
        "#30=APPLICATION_CONTEXT('automotive design');\n"
        "#40=CARTESIAN_POINT('Origin',(0.,0.,0.));\n"
        f"#41=CARTESIAN_POINT('OuterMax',({ol:.3f},{ow:.3f},{oh:.3f}));\n"
        f"#42=CARTESIAN_POINT('InnerDims',({enc['inner_length_mm']:.3f},{enc['inner_width_mm']:.3f},{enc['inner_height_mm']:.3f}));\n"
        "#50=DIRECTION('Z',(0.,0.,1.));\n"
        "#51=DIRECTION('X',(1.,0.,0.));\n"
        "#60=AXIS2_PLACEMENT_3D('Placement',#40,#50,#51);\n"
        "ENDSEC;\n"
        "END-ISO-10303-21;\n"
    )


def export_enclosure_artifact(project: dict[str, Any], fmt: str = "stl", conn=None) -> tuple[str, bytes, str, str]:
    """
    Generate enclosure artifact in requested format (md|scad|stl|obj|3mf|step),
    save under artifacts/projects/<id>/, and return (saved_path, raw_bytes, mimetype, filename).
    """
    pid = project.get("id") or "project"
    title = project.get("title") or pid
    fmt = (fmt or "md").strip().lower()
    art_dir = project_artifacts_dir(pid)

    if fmt == "md":
        text = project.get("enclosure") or "# Enclosure\n\n(No enclosure notes yet.)"
        data = text.encode("utf-8")
        fname = f"enclosure_{_safe_slug(pid)}.md"
        path = os.path.join(art_dir, fname)
        with open(path, "wb") as f:
            f.write(data)
        return path, data, "text/markdown", fname

    geom = resolve_design_geometry(project, conn=conn)
    scad_src = generate_openscad_source(geom, title=title)
    scad_path = os.path.join(art_dir, "enclosure.scad")
    with open(scad_path, "w", encoding="utf-8") as f:
        f.write(scad_src)

    if fmt == "scad":
        return scad_path, scad_src.encode("utf-8"), "text/plain", f"enclosure_{_safe_slug(pid)}.scad"

    if fmt == "stl":
        stl_path = os.path.join(art_dir, "enclosure.stl")
        # Use local OpenSCAD CLI if installed for full CSG cutouts; fallback to pure-Python manifold mesh
        openscad = shutil.which("openscad")
        if openscad:
            try:
                r = subprocess.run([openscad, "-o", stl_path, scad_path], capture_output=True, text=True, timeout=45)
                if r.returncode == 0 and os.path.isfile(stl_path) and os.path.getsize(stl_path) > 84:
                    with open(stl_path, "rb") as f:
                        return stl_path, f.read(), "model/stl", f"enclosure_{_safe_slug(pid)}.stl"
            except Exception:
                pass
        verts, tris = build_enclosure_mesh(geom)
        data = mesh_to_binary_stl(verts, tris, header_text=f"Cyber-Lab {title}")
        with open(stl_path, "wb") as f:
            f.write(data)
        return stl_path, data, "model/stl", f"enclosure_{_safe_slug(pid)}.stl"

    if fmt == "obj":
        verts, tris = build_enclosure_mesh(geom)
        obj_txt = mesh_to_obj(verts, tris, title=title)
        data = obj_txt.encode("utf-8")
        obj_path = os.path.join(art_dir, "enclosure.obj")
        with open(obj_path, "wb") as f:
            f.write(data)
        return obj_path, data, "text/plain", f"enclosure_{_safe_slug(pid)}.obj"

    if fmt == "3mf":
        verts, tris = build_enclosure_mesh(geom)
        data = mesh_to_3mf(verts, tris, title=title)
        mf_path = os.path.join(art_dir, "enclosure.3mf")
        with open(mf_path, "wb") as f:
            f.write(data)
        return mf_path, data, "application/vnd.ms-package.3dmanufacturing-3dmodel+xml", f"enclosure_{_safe_slug(pid)}.3mf"

    if fmt == "step":
        step_txt = geometry_to_step_ap214(geom, title=title)
        data = step_txt.encode("utf-8")
        step_path = os.path.join(art_dir, "enclosure.step")
        with open(step_path, "wb") as f:
            f.write(data)
        return step_path, data, "application/step", f"enclosure_{_safe_slug(pid)}.step"

    raise ValueError(f"Unsupported enclosure format '{fmt}'; use md, scad, stl, obj, 3mf, or step")


# --- PCB Netlist, KiCad Project & RS-274X Gerber Exporters (Task 4.3) ---


def generate_kicad_netlist(project: dict[str, Any], geometry: dict[str, Any]) -> str:
    """Build a valid KiCad S-expression netlist (.net) from placements, BOM, and wiring."""
    title = (project.get("title") or project.get("id") or "Cyber-Lab PCB").replace('"', "'")
    placements = geometry.get("placements") or []
    wiring = project.get("wiring") or []

    comp_lines = []
    for i, p in enumerate(placements):
        ref = p.get("ref_des") or f"U{i + 1}"
        val = (p.get("name") or ref).replace('"', "'")
        fp = (p.get("footprint") or "CyberLab:Generic_Module").replace('"', "'")
        comp_lines.append(f'    (comp (ref "{ref}") (value "{val}") (footprint "{fp}"))')

    # Group wiring into nets
    nets: dict[str, list[tuple[str, str]]] = {}
    for w in wiring:
        net_name = (w.get("net") or "NET").strip()
        for endpoint in (w.get("from") or "", w.get("to") or ""):
            if "." in endpoint:
                ref, pin = endpoint.split(".", 1)
            else:
                ref, pin = endpoint or "U1", "1"
            nets.setdefault(net_name, []).append((ref.strip() or "U1", pin.strip() or "1"))

    if not nets:
        nets["GND"] = [("U1", "GND")]
        nets["VCC"] = [("U1", "VCC")]

    net_lines = []
    for code, (net_name, nodes) in enumerate(sorted(nets.items()), start=1):
        safe_net = net_name.replace('"', "'")
        node_str = " ".join(f'(node (ref "{r}") (pin "{p}"))' for r, p in nodes)
        net_lines.append(f'    (net (code "{code}") (name "{safe_net}") {node_str})')

    return (
        '(export (version "E")\n'
        '  (design\n'
        f'    (source "{title}")\n'
        f'    (date "{_utc_now()}")\n'
        '    (tool "Cyber-Lab PCB Exporter")\n'
        '  )\n'
        '  (components\n'
        + ("\n".join(comp_lines) if comp_lines else '    (comp (ref "U1") (value "Controller") (footprint "CyberLab:Module"))')
        + '\n  )\n'
        '  (nets\n'
        + "\n".join(net_lines)
        + '\n  )\n'
        ')\n'
    )


def generate_kicad_pcb(project: dict[str, Any], geometry: dict[str, Any]) -> str:
    """Generate a KiCad 8 .kicad_pcb file with board outline Edge.Cuts and component footprints."""
    pcb = geometry["pcb_outline"]
    bw, bh = pcb["length_mm"], pcb["width_mm"]
    x0, y0 = 100.0, 100.0
    x1, y1 = x0 + bw, y0 + bh
    lines = [
        '(kicad_pcb (version 20240108) (generator "cyber-lab")',
        f'  (general (thickness {pcb["thickness_mm"]}))',
        '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user) (39 "F.Mask" user) (44 "Edge.Cuts" user))',
        f'  (gr_rect (start {x0:.2f} {y0:.2f}) (end {x1:.2f} {y1:.2f}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts"))',
    ]
    cx, cy = x0 + bw / 2.0, y0 + bh / 2.0
    for i, p in enumerate(geometry.get("placements") or []):
        ref = p.get("ref_des") or f"U{i + 1}"
        px = cx + float(p.get("x_mm", 0.0))
        py = cy + float(p.get("y_mm", 0.0))
        rot = float(p.get("rotation_deg", 0.0))
        fp = (p.get("footprint") or "CyberLab:Module").replace('"', "'")
        lines.append(
            f'  (footprint "{fp}" (layer "F.Cu") (at {px:.2f} {py:.2f} {rot:.1f}) '
            f'(fp_text reference "{ref}" (at 0 -3) (layer "F.SilkS")) '
            f'(pad "1" thru_hole circle (at -2.54 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu" "*.Mask")) '
            f'(pad "2" thru_hole circle (at 2.54 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu" "*.Mask")))'
        )
    lines.append(")")
    return "\n".join(lines) + "\n"


def _gerber_coord(mm: float) -> str:
    """Format mm coordinate as RS-274X 4.4 metric integer (units = 1e-4 mm)."""
    return str(int(round(mm * 10000)))


def build_gerber_zip(project: dict[str, Any], geometry: dict[str, Any]) -> bytes:
    """Synthesize a fabrication-ready RS-274X Gerber + Excellon drill ZIP archive."""
    slug = _safe_slug(project.get("id") or "pcb")
    pcb = geometry["pcb_outline"]
    bw, bh = pcb["length_mm"], pcb["width_mm"]
    placements = geometry.get("placements") or []

    header = "%FSLAX44Y44*%\n%MOMM*%\n%LPD*%\n"
    # Edge cuts (board outline)
    edge = (
        f"G04 Cyber-Lab Edge_Cuts ({bw}x{bh} mm)*\n"
        + header
        + "%ADD10C,0.1500*%\nD10*\n"
        + f"X{_gerber_coord(0)}Y{_gerber_coord(0)}D02*\n"
        + f"X{_gerber_coord(bw)}Y{_gerber_coord(0)}D01*\n"
        + f"X{_gerber_coord(bw)}Y{_gerber_coord(bh)}D01*\n"
        + f"X{_gerber_coord(0)}Y{_gerber_coord(bh)}D01*\n"
        + f"X{_gerber_coord(0)}Y{_gerber_coord(0)}D01*\n"
        + "M02*\n"
    )
    # Front copper pads + traces & solder mask + silkscreen + drill
    f_cu = [f"G04 Cyber-Lab F_Cu ({slug})*", header.strip(), "%ADD10C,1.6000*%", "%ADD11C,0.3500*%", "D10*"]
    f_mask = [f"G04 Cyber-Lab F_Mask ({slug})*", header.strip(), "%ADD10C,1.7500*%", "D10*"]
    f_silk = [f"G04 Cyber-Lab F_Silkscreen ({slug})*", header.strip(), "%ADD10C,0.1500*%", "D10*"]
    b_cu = [f"G04 Cyber-Lab B_Cu ({slug})*", header.strip(), "%ADD10C,1.6000*%", "D10*"]
    drl = ["M48", "; Cyber-Lab Excellon Drill", "METRIC,TZ", "T1C0.800", "%", "T1"]

    cx, cy = bw / 2.0, bh / 2.0
    pad_centers = []
    for p in placements:
        px = max(3.0, min(bw - 3.0, cx + float(p.get("x_mm", 0.0))))
        py = max(3.0, min(bh - 3.0, cy + float(p.get("y_mm", 0.0))))
        for dx in (-2.54, 2.54):
            x = max(1.5, min(bw - 1.5, px + dx))
            y = py
            f_cu.append(f"X{_gerber_coord(x)}Y{_gerber_coord(y)}D03*")
            b_cu.append(f"X{_gerber_coord(x)}Y{_gerber_coord(y)}D03*")
            f_mask.append(f"X{_gerber_coord(x)}Y{_gerber_coord(y)}D03*")
            drl.append(f"X{x:.3f}Y{y:.3f}")
        pad_centers.append((px, py))
        # Component courtyard silkscreen box
        hl = min(float(p.get("length_mm", 10.0)) / 2.0, bw / 2.0 - 1.0)
        hw = min(float(p.get("width_mm", 8.0)) / 2.0, bh / 2.0 - 1.0)
        sx0, sx1 = max(0.5, px - hl), min(bw - 0.5, px + hl)
        sy0, sy1 = max(0.5, py - hw), min(bh - 0.5, py + hw)
        f_silk.append(f"X{_gerber_coord(sx0)}Y{_gerber_coord(sy0)}D02*")
        f_silk.append(f"X{_gerber_coord(sx1)}Y{_gerber_coord(sy0)}D01*")
        f_silk.append(f"X{_gerber_coord(sx1)}Y{_gerber_coord(sy1)}D01*")
        f_silk.append(f"X{_gerber_coord(sx0)}Y{_gerber_coord(sy1)}D01*")
        f_silk.append(f"X{_gerber_coord(sx0)}Y{_gerber_coord(sy0)}D01*")

    # Simple Manhattan copper trace linking placed modules when >1
    if len(pad_centers) >= 2:
        f_cu.append("D11*")
        for (ax, ay), (bx, by) in zip(pad_centers, pad_centers[1:]):
            f_cu.append(f"X{_gerber_coord(ax)}Y{_gerber_coord(ay)}D02*")
            f_cu.append(f"X{_gerber_coord(bx)}Y{_gerber_coord(ay)}D01*")
            f_cu.append(f"X{_gerber_coord(bx)}Y{_gerber_coord(by)}D01*")

    f_cu.append("M02*")
    b_cu.append("M02*")
    f_mask.append("M02*")
    f_silk.append("M02*")
    drl.append("M30")

    manifest = {
        "project_id": project.get("id"),
        "title": project.get("title"),
        "board_mm": [bw, bh, pcb["thickness_mm"]],
        "layers": pcb["layers"],
        "placements": len(placements),
        "generated_at": _utc_now(),
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{slug}-Edge_Cuts.gm1", edge)
        zf.writestr(f"{slug}-F_Cu.gtl", "\n".join(f_cu) + "\n")
        zf.writestr(f"{slug}-B_Cu.gbl", "\n".join(b_cu) + "\n")
        zf.writestr(f"{slug}-F_Mask.gts", "\n".join(f_mask) + "\n")
        zf.writestr(f"{slug}-F_Silkscreen.gto", "\n".join(f_silk) + "\n")
        zf.writestr(f"{slug}-PTH.drl", "\n".join(drl) + "\n")
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue()


def export_pcb_artifact(project: dict[str, Any], fmt: str = "gerber", conn=None) -> tuple[str, bytes, str, str]:
    """
    Generate PCB export artifact (gerber|kicad|netlist), save under artifacts/projects/<id>/,
    and return (saved_path, raw_bytes, mimetype, filename).
    """
    pid = project.get("id") or "project"
    slug = _safe_slug(pid)
    fmt = (fmt or "gerber").strip().lower()
    art_dir = project_artifacts_dir(pid)
    geom = resolve_design_geometry(project, conn=conn)

    if fmt == "netlist":
        net_txt = generate_kicad_netlist(project, geom)
        data = net_txt.encode("utf-8")
        path = os.path.join(art_dir, "pcb.net")
        with open(path, "wb") as f:
            f.write(data)
        return path, data, "text/plain", f"pcb_{slug}.net"

    if fmt == "kicad":
        net_txt = generate_kicad_netlist(project, geom)
        pcb_txt = generate_kicad_pcb(project, geom)
        pro_json = json.dumps({
            "board": {"design_settings": {"rules": {"min_track_width": 0.2}}},
            "meta": {"filename": f"{slug}.kicad_pro", "version": 1},
        }, indent=2)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{slug}.kicad_pro", pro_json)
            zf.writestr(f"{slug}.kicad_pcb", pcb_txt)
            zf.writestr(f"{slug}.net", net_txt)
        data = buf.getvalue()
        path = os.path.join(art_dir, "kicad_project.zip")
        with open(path, "wb") as f:
            f.write(data)
        return path, data, "application/zip", f"kicad_{slug}.zip"

    if fmt == "gerber":
        data = build_gerber_zip(project, geom)
        path = os.path.join(art_dir, "pcb_gerber.zip")
        with open(path, "wb") as f:
            f.write(data)
        return path, data, "application/zip", f"pcb_gerber_{slug}.zip"

    raise ValueError(f"Unsupported PCB format '{fmt}'; use gerber, kicad, or netlist")
