"""
Maker-Site Export Preparation, Account Linking & Revision Sync Service (Phase 4.4 / PCB_3D_DESIGN_STACK_SPEC.md §6).

Supports PCB fabrication houses (JLCPCB, PCBWay, OSHPark) and 3D sharing/printing sites
(Printables, Thingiverse, Thangs):
- Masked per-site token/account config stored in artifacts/maker_sites.json (never exposed raw).
- Project upload packaging: generates the site's native artifact (Gerber ZIP or 3MF/STL),
  records revision metadata in artifacts/projects/<id>/maker_links.json, and provides direct
  download + maker site upload URLs.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import config as config_module
from services import cad_exporter

MAKER_SITES: dict[str, dict[str, Any]] = {
    "jlcpcb": {
        "id": "jlcpcb",
        "name": "JLCPCB",
        "kind": "pcb",
        "export_type": "pcb",
        "export_format": "gerber",
        "upload_url": "https://cart.jlcpcb.com/quote",
        "instructions": "Download the Gerber ZIP (and optional Digi-Key/BOM CSV) and drop into JLCPCB Quote.",
    },
    "pcbway": {
        "id": "pcbway",
        "name": "PCBWay",
        "kind": "pcb",
        "export_type": "pcb",
        "export_format": "gerber",
        "upload_url": "https://www.pcbway.com/QuickOrderOnline.aspx",
        "instructions": "Upload the Gerber ZIP directly to PCBWay Quick Order.",
    },
    "oshpark": {
        "id": "oshpark",
        "name": "OSH Park",
        "kind": "pcb",
        "export_type": "pcb",
        "export_format": "gerber",
        "upload_url": "https://oshpark.com/",
        "instructions": "Drop the Gerber ZIP or KiCad .kicad_pcb file onto OSH Park to preview purple boards.",
    },
    "printables": {
        "id": "printables",
        "name": "Printables",
        "kind": "3d",
        "export_type": "enclosure",
        "export_format": "3mf",
        "upload_url": "https://www.printables.com/model/create",
        "instructions": "Upload the generated .3mf or .stl enclosure to Printables and paste the project URL back to sync.",
    },
    "thingiverse": {
        "id": "thingiverse",
        "name": "Thingiverse",
        "kind": "3d",
        "export_type": "enclosure",
        "export_format": "stl",
        "upload_url": "https://www.thingiverse.com/create",
        "instructions": "Upload the generated .stl enclosure to Thingiverse and save the Thing link below.",
    },
    "thangs": {
        "id": "thangs",
        "name": "Thangs",
        "kind": "3d",
        "export_type": "enclosure",
        "export_format": "stl",
        "upload_url": "https://thangs.com/upload",
        "instructions": "Upload the .stl or .step file to Thangs for versioned 3D sharing.",
    },
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _maker_config_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "maker_sites.json")


def _project_links_path(project_id: str) -> str:
    return os.path.join(cad_exporter.project_artifacts_dir(project_id), "maker_links.json")


def _load_maker_config() -> dict[str, Any]:
    path = _maker_config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def list_maker_sites_public() -> list[dict[str, Any]]:
    """Return maker site catalog with masked account/token status (never exposes secret tokens)."""
    saved = _load_maker_config()
    out = []
    for sid, meta in MAKER_SITES.items():
        cfg = saved.get(sid) or {}
        out.append({
            **meta,
            "username": cfg.get("username") or "",
            "token_set": bool((cfg.get("api_token") or "").strip()),
            "updated_at": cfg.get("updated_at"),
        })
    return out


def save_maker_site_config(site_id: str, *, username: str | None = None, api_token: str | None = None) -> tuple[bool, dict[str, Any] | str]:
    sid = (site_id or "").strip().lower()
    if sid not in MAKER_SITES:
        return False, f"Unknown maker site '{site_id}'"
    cfg = _load_maker_config()
    entry = dict(cfg.get(sid) or {})
    if username is not None:
        entry["username"] = str(username).strip()[:80]
    if api_token is not None:
        entry["api_token"] = str(api_token).strip()
    entry["updated_at"] = _utc_now()
    cfg[sid] = entry

    path = _maker_config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, path)
    return True, {
        "site_id": sid,
        "username": entry.get("username") or "",
        "token_set": bool((entry.get("api_token") or "").strip()),
        "updated_at": entry["updated_at"],
    }


def _validate_http_url(url: str) -> bool:
    try:
        parsed = urlparse((url or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def get_project_maker_links(project_id: str) -> list[dict[str, Any]]:
    path = _project_links_path(project_id)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return list(data.get("links") or [])
    except (json.JSONDecodeError, OSError):
        return []


def _save_project_maker_links(project_id: str, links: list[dict[str, Any]]) -> None:
    path = _project_links_path(project_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"project_id": project_id, "links": links, "updated_at": _utc_now()}, f, indent=2)
    os.replace(tmp, path)


def add_project_maker_link(
    project_id: str,
    *,
    site_id: str,
    url: str,
    external_id: str = "",
    revision: str = "",
    notes: str = "",
) -> tuple[bool, dict[str, Any] | str]:
    sid = (site_id or "").strip().lower()
    if sid not in MAKER_SITES:
        return False, f"Unknown maker site '{site_id}'"
    clean_url = (url or "").strip()
    if not _validate_http_url(clean_url):
        return False, "A valid http(s):// project URL is required"
    links = get_project_maker_links(project_id)
    record = {
        "id": f"mk-{uuid.uuid4().hex[:8]}",
        "site_id": sid,
        "site_name": MAKER_SITES[sid]["name"],
        "kind": MAKER_SITES[sid]["kind"],
        "url": clean_url,
        "external_id": (external_id or "").strip()[:80],
        "revision": (revision or "rev-1").strip()[:40],
        "notes": (notes or "").strip()[:240],
        "linked_at": _utc_now(),
    }
    links.insert(0, record)
    _save_project_maker_links(project_id, links[:50])
    return True, record


def delete_project_maker_link(project_id: str, link_id: str) -> bool:
    links = get_project_maker_links(project_id)
    filtered = [ln for ln in links if ln.get("id") != link_id]
    if len(filtered) == len(links):
        return False
    _save_project_maker_links(project_id, filtered)
    return True


def prepare_upload_package(project: dict[str, Any], site_id: str, conn=None) -> tuple[bool, dict[str, Any] | str]:
    """
    Build the appropriate CAD/PCB export artifact for the chosen maker site,
    store a packaged revision entry, and return download + upload URLs.
    """
    sid = (site_id or "").strip().lower()
    if sid not in MAKER_SITES:
        return False, f"Unknown maker site '{site_id}'; valid: {', '.join(MAKER_SITES.keys())}"
    site = MAKER_SITES[sid]
    pid = project.get("id") or "project"
    fmt = site["export_format"]

    if site["export_type"] == "pcb":
        saved_path, data, _, fname = cad_exporter.export_pcb_artifact(project, fmt=fmt, conn=conn)
        download_url = f"/api/projects/{pid}/export/pcb?format={fmt}"
    else:
        saved_path, data, _, fname = cad_exporter.export_enclosure_artifact(project, fmt=fmt, conn=conn)
        download_url = f"/api/projects/{pid}/export/enclosure?format={fmt}"

    saved_cfg = _load_maker_config().get(sid) or {}
    rev_tag = datetime.now(timezone.utc).strftime("rev-%Y%m%d-%H%M%S")
    rel_path = os.path.relpath(saved_path, config_module.REPO_ROOT).replace("\\", "/")

    # Track prepared upload in maker_links.json
    links = get_project_maker_links(pid)
    entry = {
        "id": f"mk-{uuid.uuid4().hex[:8]}",
        "site_id": sid,
        "site_name": site["name"],
        "kind": site["kind"],
        "url": site["upload_url"],
        "artifact_path": rel_path,
        "filename": fname,
        "size_bytes": len(data),
        "revision": rev_tag,
        "status": "prepared",
        "linked_at": _utc_now(),
    }
    links.insert(0, entry)
    _save_project_maker_links(pid, links[:50])

    return True, {
        "site": site,
        "token_configured": bool((saved_cfg.get("api_token") or "").strip()),
        "revision": rev_tag,
        "artifact_path": rel_path,
        "filename": fname,
        "size_bytes": len(data),
        "download_url": download_url,
        "upload_url": site["upload_url"],
        "instructions": site["instructions"],
        "link_entry": entry,
    }
