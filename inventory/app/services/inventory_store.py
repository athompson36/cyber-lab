"""
Unified YAML <-> SQLite inventory store.

Eliminates split-brain drift between inventory/items/*.yaml and inventory/inventory.db:
- UI edits (PUT /api/items/<id>) atomically update BOTH SQLite and the corresponding YAML file
  (moving the item across category YAML files if category changes).
- Additions from Device Wizard or BOM rows append to YAML AND upsert directly into SQLite
  so new items appear immediately in search without manual build_db.py runs.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

import config as config_module

_store_lock = threading.Lock()

CATEGORY_FILES: dict[str, str] = {
    "sbc": "sbcs.yaml",
    "controller": "controllers.yaml",
    "sensor": "sensors.yaml",
    "accessory": "accessories.yaml",
    "component": "components.yaml",
}

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    manufacturer TEXT,
    part_number TEXT,
    model TEXT,
    quantity INTEGER DEFAULT 1,
    location TEXT,
    specs TEXT,
    datasheet_url TEXT,
    datasheet_file TEXT,
    notes TEXT,
    used_in TEXT,
    tags TEXT
)
"""


def _items_dir() -> str:
    if getattr(config_module, "DATA_DIR", "") or (os.environ.get("CYBER_LAB_INVENTORY_DIR") or "").strip():
        return os.path.join(config_module.INVENTORY_DIR, "items")
    return os.path.join(config_module.REPO_ROOT, "inventory", "items")


def _yaml_path_for_category(category: str) -> str | None:
    cat = (category or "").strip().lower()
    fname = CATEGORY_FILES.get(cat)
    if not fname:
        return None
    return os.path.join(_items_dir(), fname)


def _normalize_yaml_entry(item: dict[str, Any]) -> dict[str, Any]:
    """Build a clean YAML-serializable item dictionary (excluding derived category key)."""
    specs = item.get("specs")
    if isinstance(specs, str):
        try:
            specs = json.loads(specs)
        except json.JSONDecodeError:
            specs = {}
    used_in = item.get("used_in")
    if isinstance(used_in, str):
        try:
            used_in = json.loads(used_in)
        except json.JSONDecodeError:
            used_in = []
    tags = item.get("tags")
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except json.JSONDecodeError:
            tags = []

    return {
        "id": item.get("id", ""),
        "name": item.get("name", ""),
        "manufacturer": item.get("manufacturer") or None,
        "part_number": item.get("part_number") or None,
        "model": item.get("model") or None,
        "quantity": int(item.get("quantity")) if item.get("quantity") is not None else 1,
        "location": item.get("location") or "",
        "specs": specs if isinstance(specs, dict) else {},
        "datasheet_url": item.get("datasheet_url") or None,
        "datasheet_file": item.get("datasheet_file") or None,
        "notes": item.get("notes") or "",
        "used_in": used_in if isinstance(used_in, list) else [],
        "tags": tags if isinstance(tags, list) else [],
    }


def _row_tuple(item: dict[str, Any], category: str) -> tuple:
    norm = _normalize_yaml_entry(item)
    return (
        norm["id"],
        norm["name"],
        category,
        norm["manufacturer"] or "",
        norm["part_number"] or "",
        norm["model"] or "",
        norm["quantity"],
        norm["location"] or "",
        json.dumps(norm["specs"], ensure_ascii=False),
        norm["datasheet_url"] or "",
        norm["datasheet_file"] or "",
        norm["notes"] or "",
        json.dumps(norm["used_in"], ensure_ascii=False),
        json.dumps(norm["tags"], ensure_ascii=False),
    )


def _extract_leading_comments(path: str) -> str:
    """Preserve top-of-file YAML header comments when rewriting a category file."""
    if not os.path.isfile(path):
        return ""
    header_lines = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped == "" or stripped.startswith("#"):
                    header_lines.append(line)
                else:
                    break
    except OSError:
        return ""
    return "".join(header_lines)


def _write_category_yaml(path: str, items: list[dict[str, Any]]) -> None:
    """Atomically write category YAML while keeping any leading file header comments."""
    if yaml is None:
        raise RuntimeError("PyYAML required to write inventory YAML")
    header = _extract_leading_comments(path)
    body = yaml.safe_dump(
        {"items": items},
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        if header:
            f.write(header)
            if not header.endswith("\n"):
                f.write("\n")
        f.write(body)
    os.replace(tmp_path, path)


def _read_category_yaml(path: str) -> list[dict[str, Any]]:
    if yaml is None or not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return list(data.get("items") or [])


def upsert_item_in_db(item: dict[str, Any], category: str, conn: sqlite3.Connection | None = None) -> bool:
    """Insert or update a single item in SQLite. Returns True if DB existed and was updated."""
    close_after = False
    if conn is None:
        db_path = config_module.get_database_path()
        if not os.path.isfile(db_path):
            return False
        conn = sqlite3.connect(db_path)
        close_after = True
    try:
        conn.execute(_SCHEMA_SQL)
        conn.execute(
            """
            INSERT INTO items (
                id, name, category, manufacturer, part_number, model,
                quantity, location, specs, datasheet_url, datasheet_file,
                notes, used_in, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                category=excluded.category,
                manufacturer=excluded.manufacturer,
                part_number=excluded.part_number,
                model=excluded.model,
                quantity=excluded.quantity,
                location=excluded.location,
                specs=excluded.specs,
                datasheet_url=excluded.datasheet_url,
                datasheet_file=excluded.datasheet_file,
                notes=excluded.notes,
                used_in=excluded.used_in,
                tags=excluded.tags
            """,
            _row_tuple(item, category),
        )
        conn.commit()
        return True
    finally:
        if close_after:
            conn.close()


def sync_item_to_yaml(item: dict[str, Any], old_category: str | None = None) -> tuple[bool, str]:
    """Update or insert an item inside inventory/items/<category>.yaml (handling category moves)."""
    if yaml is None:
        return False, "PyYAML not installed"
    item_id = (item.get("id") or "").strip()
    new_cat = (item.get("category") or old_category or "").strip().lower()
    if not item_id or new_cat not in CATEGORY_FILES:
        return False, f"Unknown category: {new_cat}"
    target_path = _yaml_path_for_category(new_cat)
    if not target_path or not os.path.isdir(_items_dir()):
        return False, "Inventory items directory not found"

    entry = _normalize_yaml_entry(item)
    with _store_lock:
        # Remove from old category file if category changed
        old_cat = (old_category or "").strip().lower()
        if old_cat and old_cat != new_cat and old_cat in CATEGORY_FILES:
            old_path = _yaml_path_for_category(old_cat)
            if old_path and os.path.isfile(old_path):
                old_items = _read_category_yaml(old_path)
                filtered = [it for it in old_items if (it.get("id") or "") != item_id]
                if len(filtered) != len(old_items):
                    _write_category_yaml(old_path, filtered)

        # Update in place or append in target category file
        target_items = _read_category_yaml(target_path) if os.path.isfile(target_path) else []
        replaced = False
        for idx, existing in enumerate(target_items):
            if (existing.get("id") or "") == item_id:
                merged = dict(existing)
                merged.update(entry)
                target_items[idx] = merged
                replaced = True
                break
        if not replaced:
            target_items.append(entry)
        _write_category_yaml(target_path, target_items)
    return True, f"Synced {item_id} to inventory/items/{CATEGORY_FILES[new_cat]}"


def add_item_to_yaml_and_db(
    *,
    item_id: str | None,
    name: str,
    category: str = "component",
    manufacturer: str | None = None,
    part_number: str | None = None,
    model: str | None = None,
    quantity: int = 1,
    location: str = "",
    specs: dict[str, Any] | None = None,
    datasheet_url: str | None = None,
    datasheet_file: str | None = None,
    notes: str = "",
    used_in: list[str] | None = None,
    tags: list[str] | None = None,
    unique_suffix: bool = False,
) -> tuple[bool, str, str | None]:
    """
    Append an item to inventory/items/<category>.yaml AND immediately upsert it in SQLite.
    If unique_suffix=False and item_id already exists in that category YAML, returns idempotent success.
    Returns (success, message, final_item_id).
    """
    if yaml is None:
        return False, "PyYAML required to add to inventory", None
    cat = (category or "component").strip().lower()
    if cat not in CATEGORY_FILES:
        return False, f"Invalid inventory category: {cat}", None
    path = _yaml_path_for_category(cat)
    if not path or not os.path.isfile(path):
        return False, f"Inventory file not found: inventory/items/{CATEGORY_FILES[cat]}", None

    slug = (item_id or "").strip() or re.sub(r"[^a-z0-9_]", "_", (name or "").strip().lower()).strip("_") or "item"

    with _store_lock:
        try:
            items = _read_category_yaml(path)
        except (yaml.YAMLError, OSError) as e:
            return False, f"Cannot read inventory file: {e}", None

        existing_ids = {(it.get("id") or "") for it in items}
        if not unique_suffix and slug in existing_ids:
            return True, "Already in inventory", slug
        if unique_suffix:
            base_id = slug
            n = 0
            while slug in existing_ids:
                n += 1
                slug = f"{base_id}_{n}"

        entry = {
            "id": slug,
            "name": (name or slug).strip() or slug,
            "manufacturer": (manufacturer or "").strip() or None,
            "part_number": (part_number or "").strip() or None,
            "model": (model or "").strip() or None,
            "quantity": int(quantity) if quantity is not None else 1,
            "location": (location or "").strip(),
            "specs": specs if isinstance(specs, dict) else {},
            "datasheet_url": (datasheet_url or "").strip() or None,
            "datasheet_file": (datasheet_file or "").strip() or None,
            "notes": notes or "",
            "used_in": list(used_in) if used_in else [],
            "tags": list(tags) if tags else [],
        }

        items.append(entry)
        try:
            _write_category_yaml(path, items)
        except OSError as e:
            return False, f"Cannot write inventory file: {e}", None

    # Immediately mirror into SQLite so UI search sees the new item right away
    db_synced = False
    try:
        db_synced = upsert_item_in_db(entry, cat)
    except Exception:
        db_synced = False

    msg = f"Added to inventory/items/{CATEGORY_FILES[cat]}" + (" and synced to database." if db_synced else ".")
    return True, msg, slug


def add_or_increment_item_in_yaml_and_db(
    *,
    name: str,
    category: str = "component",
    part_number: str | None = None,
    quantity: int = 1,
    notes: str = "",
) -> tuple[bool, str, str | None, bool]:
    """
    Raise the quantity of a matching existing part (by part_number or name across all categories)
    instead of creating a duplicate row; otherwise create a new item.
    Returns (success, message, item_id, merged_existing).
    """
    if yaml is None:
        return False, "PyYAML required to add to inventory", None, False

    clean_name = (name or "").strip() or "item"
    clean_pn = (part_number or "").strip()
    add_qty = max(1, int(quantity) if quantity is not None else 1)
    name_low = clean_name.lower()
    pn_low = clean_pn.lower()

    matched_entry: dict[str, Any] | None = None
    matched_cat: str | None = None

    with _store_lock:
        # 1. Exact part_number match across all category files (strongest match), then exact name match
        for pass_mode in ("part_number", "name"):
            if pass_mode == "part_number" and not pn_low:
                continue
            for cat_key, fname in CATEGORY_FILES.items():
                path = os.path.join(_items_dir(), fname)
                if not os.path.isfile(path):
                    continue
                try:
                    items = _read_category_yaml(path)
                except (yaml.YAMLError, OSError):
                    continue
                for idx, it in enumerate(items):
                    it_pn = str(it.get("part_number") or "").strip().lower()
                    it_name = str(it.get("name") or "").strip().lower()
                    is_match = (pass_mode == "part_number" and it_pn == pn_low) or (
                        pass_mode == "name" and it_name == name_low
                    )
                    if is_match:
                        old_qty = int(it.get("quantity") or 0)
                        new_qty = old_qty + add_qty
                        updated = dict(it)
                        updated["quantity"] = new_qty
                        items[idx] = updated
                        try:
                            _write_category_yaml(path, items)
                        except OSError as e:
                            return False, f"Cannot write inventory file: {e}", None, False
                        matched_entry = updated
                        matched_cat = cat_key
                        break
                if matched_entry is not None:
                    break
            if matched_entry is not None:
                break

    if matched_entry is not None and matched_cat is not None:
        db_synced = False
        try:
            db_synced = upsert_item_in_db(matched_entry, matched_cat)
        except Exception:
            db_synced = False
        item_id = str(matched_entry.get("id") or "")
        msg = (
            f"Updated '{matched_entry.get('name', clean_name)}' quantity to {matched_entry['quantity']} (+{add_qty})"
            + (" and synced to database." if db_synced else ".")
        )
        return True, msg, item_id, True

    ok, msg, slug = add_item_to_yaml_and_db(
        item_id=None,
        name=clean_name,
        category=category or "component",
        part_number=clean_pn or None,
        quantity=add_qty,
        notes=notes,
        unique_suffix=True,
    )
    return ok, msg, slug, False


def sync_db_from_yaml(db_path: str | None = None) -> int:
    """Rebuild SQLite inventory DB from all inventory/items/*.yaml files. Returns row count."""
    if yaml is None:
        raise RuntimeError("PyYAML required to build inventory DB")
    target_db = db_path or config_module.get_database_path()
    os.makedirs(os.path.dirname(target_db), exist_ok=True)
    rows: list[tuple] = []
    with _store_lock:
        for cat, fname in CATEGORY_FILES.items():
            path = os.path.join(_items_dir(), fname)
            if not os.path.isfile(path):
                continue
            for it in _read_category_yaml(path):
                rows.append(_row_tuple(it, cat))

    conn = sqlite3.connect(target_db)
    try:
        conn.execute(_SCHEMA_SQL)
        conn.execute("DELETE FROM items")
        conn.executemany(
            """
            INSERT INTO items (
                id, name, category, manufacturer, part_number, model,
                quantity, location, specs, datasheet_url, datasheet_file,
                notes, used_in, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return len(rows)
