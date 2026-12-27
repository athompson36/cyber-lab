"""Request-scoped SQLite helpers for the Cyber-Lab inventory database."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager

from flask import g, has_app_context

import config as config_module


def open_db_connection() -> sqlite3.Connection | None:
    """Open a standalone SQLite connection (caller must close) or return None if DB file missing."""
    db_path = config_module.get_database_path()
    if not os.path.isfile(db_path):
        return None
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def get_db() -> sqlite3.Connection | None:
    """Return request-scoped SQLite connection when inside a Flask app context, else open standalone."""
    if has_app_context():
        conn = g.get("_inventory_db")
        if conn is not None:
            return conn
        conn = open_db_connection()
        if conn is not None:
            g._inventory_db = conn
        return conn
    return open_db_connection()


def close_db(exc=None) -> None:
    """Flask teardown_appcontext handler: always closes the request-scoped SQLite connection."""
    conn = g.pop("_inventory_db", None) if has_app_context() else None
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


@contextmanager
def standalone_db():
    """Context manager for streaming generators or background threads needing an isolated DB handle."""
    conn = open_db_connection()
    try:
        yield conn
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def row_to_item(row):
    """Convert sqlite3.Row to dict with parsed JSON fields (specs, used_in, tags)."""
    if row is None:
        return None
    d = dict(row)
    for key in ("specs", "used_in", "tags"):
        if d.get(key) and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except (json.JSONDecodeError, TypeError):
                pass
    return d


def keyword_match_query(conn, query: str, limit: int = 50):
    """Match items by keywords in name, tags, notes, part_number, model, manufacturer."""
    tokens = re.findall(r"\w+", query.lower())
    if not tokens:
        return []
    one_clause = "(name LIKE ? OR part_number LIKE ? OR model LIKE ? OR notes LIKE ? OR tags LIKE ? OR manufacturer LIKE ?)"
    clause = " OR ".join(one_clause for _ in tokens)
    params: list = []
    for t in tokens:
        p = f"%{t}%"
        params.extend([p] * 6)
    params.append(limit)
    sql = f"SELECT * FROM items WHERE ({clause}) ORDER BY quantity DESC, name LIMIT ?"
    cur = conn.execute(sql, params)
    return [row_to_item(r) for r in cur.fetchall()]
