"""
EDU Compliant Submission & Assignment Archival Storage (Master Plan §5).

Directory layout under <edu_root>/assignments/<assignment_id>/:
  assignment.json
  submissions/<submission_id>/
    original.jpg
    graded_overlay.png
    grading.json
"""
from __future__ import annotations

import json
import os
import re
import struct
import uuid
import zlib
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def safe_id(raw: str, prefix: str = "item") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "_", (raw or "").strip()).strip("_")[:64]
    return cleaned or f"{prefix}_{uuid.uuid4().hex[:8]}"


def _default_edu_root() -> str:
    env_root = (os.environ.get("CYBER_LAB_EDU_ROOT") or "").strip()
    if env_root:
        return env_root
    try:
        import config as config_module
        return os.path.join(config_module.ARTIFACTS_DIR, "edu")
    except ImportError:
        return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "artifacts", "edu"))


def get_edu_root(edu_root: str | None = None) -> str:
    root = edu_root or _default_edu_root()
    os.makedirs(root, exist_ok=True)
    return root


def _assignments_dir(edu_root: str | None = None) -> str:
    d = os.path.join(get_edu_root(edu_root), "assignments")
    os.makedirs(d, exist_ok=True)
    return d


def _assignment_dir(assignment_id: str, edu_root: str | None = None) -> str | None:
    if not assignment_id or not re.match(r"^[A-Za-z0-9_\-]+$", assignment_id):
        return None
    base = os.path.realpath(_assignments_dir(edu_root))
    target = os.path.realpath(os.path.join(base, assignment_id))
    if not target.startswith(base + os.sep):
        return None
    return target


def _submission_dir(assignment_id: str, submission_id: str, edu_root: str | None = None) -> str | None:
    adir = _assignment_dir(assignment_id, edu_root)
    if not adir or not submission_id or not re.match(r"^[A-Za-z0-9_\-]+$", submission_id):
        return None
    subs_root = os.path.realpath(os.path.join(adir, "submissions"))
    target = os.path.realpath(os.path.join(subs_root, submission_id))
    if not target.startswith(subs_root + os.sep):
        return None
    return target


def _write_json_atomic(path: str, data: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _minimal_png_bytes(width: int = 32, height: int = 32, rgb: tuple[int, int, int] = (24, 140, 72)) -> bytes:
    """Create a valid minimal RGB PNG without requiring PIL/OpenCV (headless fallback)."""
    def chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows))
        + chunk(b"IEND", b"")
    )


def render_graded_overlay_png(
    original_bytes: bytes | None,
    grading_doc: dict[str, Any],
) -> bytes:
    """
    Generate graded_overlay.png with score banner & per-question marks.
    Uses OpenCV when installed; falls back to a valid color-coded PNG cleanly.
    """
    score = float(grading_doc.get("total_score") or 0.0)
    max_score = float(grading_doc.get("max_score") or 100.0)
    pct = (score / max_score * 100.0) if max_score > 0 else 0.0
    status = str(grading_doc.get("status") or "pending").upper()
    banner = f"{status} | {score:.1f}/{max_score:.1f} ({pct:.0f}%)"

    try:
        import cv2
        import numpy as np

        img = None
        if original_bytes:
            arr = np.frombuffer(original_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            img = np.full((600, 800, 3), 248, dtype=np.uint8)

        h, w = img.shape[:2]
        color = (40, 175, 70) if pct >= 70.0 else (30, 80, 220)
        cv2.rectangle(img, (0, 0), (w, 54), color, -1)
        cv2.putText(img, banner, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

        y = 90
        for q in (grading_doc.get("questions") or [])[:15]:
            q_id = q.get("question_id") or "?"
            q_sc = float(q.get("points_awarded") or 0.0)
            q_mx = float(q.get("max_points") or 1.0)
            q_ok = q_sc >= q_mx * 0.8
            q_col = (30, 160, 60) if q_ok else (25, 45, 215)
            mark = f"{q_id}: {q_sc:.1f}/{q_mx:.1f} {'OK' if q_ok else 'REVIEW'}"
            cv2.putText(img, mark, (20, min(h - 15, y)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, q_col, 2)
            y += 32
        ok, buf = cv2.imencode(".png", img)
        if ok and buf is not None:
            return buf.tobytes()
    except Exception:
        pass

    rgb = (34, 150, 74) if pct >= 70.0 else (196, 62, 54)
    return _minimal_png_bytes(64, 64, rgb=rgb)


# --- Assignment CRUD ---


def create_assignment(
    *,
    title: str,
    subject: str = "",
    class_name: str = "",
    rubric: list[dict[str, Any]] | None = None,
    assignment_id: str | None = None,
    edu_root: str | None = None,
) -> dict[str, Any]:
    aid = safe_id(assignment_id or f"{title}_{uuid.uuid4().hex[:6]}", prefix="asgn")
    adir = _assignment_dir(aid, edu_root)
    assert adir is not None
    os.makedirs(os.path.join(adir, "submissions"), exist_ok=True)

    norm_rubric = []
    for i, q in enumerate(rubric or []):
        if not isinstance(q, dict):
            continue
        norm_rubric.append({
            "question_id": str(q.get("question_id") or f"Q{i + 1}"),
            "prompt": str(q.get("prompt") or "").strip(),
            "expected_answer": str(q.get("expected_answer") or "").strip(),
            "keywords": [str(k).strip() for k in (q.get("keywords") or []) if str(k).strip()],
            "max_points": max(0.5, float(q.get("max_points") or 10.0)),
            "topic": str(q.get("topic") or subject or "general").strip(),
        })
    max_score = sum(q["max_points"] for q in norm_rubric) or 100.0
    now = utc_now()
    doc = {
        "id": aid,
        "title": (title or aid).strip(),
        "subject": (subject or "").strip(),
        "class_name": (class_name or "").strip(),
        "rubric": norm_rubric,
        "max_score": round(max_score, 2),
        "created_at": now,
        "updated_at": now,
    }
    _write_json_atomic(os.path.join(adir, "assignment.json"), doc)
    return doc


def load_assignment(assignment_id: str, edu_root: str | None = None) -> dict[str, Any] | None:
    adir = _assignment_dir(assignment_id, edu_root)
    if not adir:
        return None
    path = os.path.join(adir, "assignment.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def list_assignments(edu_root: str | None = None) -> list[dict[str, Any]]:
    root = _assignments_dir(edu_root)
    out = []
    for name in sorted(os.listdir(root)):
        doc = load_assignment(name, edu_root)
        if doc:
            subs = list_submissions(name, edu_root)
            doc["submission_count"] = len(subs)
            doc["pending_review_count"] = sum(1 for s in subs if s.get("status") == "pending")
            out.append(doc)
    out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return out


# --- Submission Archive CRUD ---


def save_submission_archive(
    *,
    assignment_id: str,
    grading_doc: dict[str, Any],
    original_image_bytes: bytes | None = None,
    submission_id: str | None = None,
    edu_root: str | None = None,
) -> dict[str, Any]:
    """Persist original.jpg, graded_overlay.png, and grading.json in the archival layout."""
    sid = safe_id(submission_id or grading_doc.get("id") or f"sub_{uuid.uuid4().hex[:8]}", prefix="sub")
    sdir = _submission_dir(assignment_id, sid, edu_root)
    if not sdir:
        raise ValueError("Invalid assignment_id or submission_id")
    os.makedirs(sdir, exist_ok=True)

    orig_path = os.path.join(sdir, "original.jpg")
    if original_image_bytes is not None:
        with open(orig_path, "wb") as f:
            f.write(original_image_bytes)
    elif not os.path.isfile(orig_path):
        # Write placeholder JPEG header marker when text-only submission is archived
        with open(orig_path, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9")

    with open(orig_path, "rb") as f:
        stored_orig = f.read()

    overlay_path = os.path.join(sdir, "graded_overlay.png")
    overlay_bytes = render_graded_overlay_png(stored_orig, grading_doc)
    with open(overlay_path, "wb") as f:
        f.write(overlay_bytes)

    doc = dict(grading_doc)
    doc["id"] = sid
    doc["assignment_id"] = assignment_id
    doc.setdefault("created_at", utc_now())
    doc["updated_at"] = utc_now()
    doc["archive_files"] = {
        "original": "original.jpg",
        "graded_overlay": "graded_overlay.png",
        "grading": "grading.json",
    }
    _write_json_atomic(os.path.join(sdir, "grading.json"), doc)
    return doc


def load_submission(assignment_id: str, submission_id: str, edu_root: str | None = None) -> dict[str, Any] | None:
    sdir = _submission_dir(assignment_id, submission_id, edu_root)
    if not sdir:
        return None
    path = os.path.join(sdir, "grading.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def get_submission_file_path(assignment_id: str, submission_id: str, filename: str, edu_root: str | None = None) -> str | None:
    if filename not in ("original.jpg", "graded_overlay.png", "grading.json"):
        return None
    sdir = _submission_dir(assignment_id, submission_id, edu_root)
    if not sdir:
        return None
    full = os.path.join(sdir, filename)
    return full if os.path.isfile(full) else None


def list_submissions(assignment_id: str, edu_root: str | None = None) -> list[dict[str, Any]]:
    adir = _assignment_dir(assignment_id, edu_root)
    if not adir:
        return []
    subs_dir = os.path.join(adir, "submissions")
    if not os.path.isdir(subs_dir):
        return []
    out = []
    for name in sorted(os.listdir(subs_dir)):
        doc = load_submission(assignment_id, name, edu_root)
        if doc:
            out.append(doc)
    out.sort(key=lambda s: s.get("updated_at") or "", reverse=True)
    return out
