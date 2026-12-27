"""
Camera-to-Projector Homography Calibration & Desk Projection Overlay Service (L17 Phase 2 — Task 3.5).

Pure-Python 3x3 projective homography solver (DLT with Gaussian elimination & partial pivoting)
so calibration and projection coordinate transforms work identically with or without OpenCV/NumPy.
Persists calibration and manual desk annotations in artifacts/projection_calibration.json.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import config as config_module

_proj_lock = threading.Lock()

IDENTITY_H = [
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0],
]

DEFAULT_CORNERS = [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.1, 0.9],
]

ALLOWED_THEMES = ("cyber-green", "amber", "high-contrast")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _calibration_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "projection_calibration.json")


def _solve_linear_system(A: list[list[float]], b: list[float]) -> list[float] | None:
    """Solve Ax = b for an n x n system via Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [list(map(float, A[i])) + [float(b[i])] for i in range(n)]

    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[pivot_row][col]) < 1e-10:
            return None
        M[col], M[pivot_row] = M[pivot_row], M[col]
        pivot = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pivot
        for r in range(n):
            if r == col:
                continue
            factor = M[r][col]
            if factor == 0.0:
                continue
            for j in range(col, n + 1):
                M[r][j] -= factor * M[col][j]

    return [M[i][n] for i in range(n)]


def _det_3x3(H: list[list[float]]) -> float:
    return (
        H[0][0] * (H[1][1] * H[2][2] - H[1][2] * H[2][1])
        - H[0][1] * (H[1][0] * H[2][2] - H[1][2] * H[2][0])
        + H[0][2] * (H[1][0] * H[2][1] - H[1][1] * H[2][0])
    )


def compute_homography(
    src_points: list[list[float]],
    dst_points: list[list[float]],
) -> list[list[float]] | None:
    """
    Compute 3x3 projective homography H mapping 4 src_points [(x, y), ...] -> 4 dst_points [(u, v), ...].
    Returns None if points are invalid or collinear/degenerate.
    """
    if not src_points or not dst_points or len(src_points) != 4 or len(dst_points) != 4:
        return None
    A: list[list[float]] = []
    b: list[float] = []
    for (x, y), (u, v) in zip(src_points, dst_points):
        x, y, u, v = float(x), float(y), float(u), float(v)
        A.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b.append(u)
        A.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b.append(v)

    h = _solve_linear_system(A, b)
    if h is None:
        return None
    H = [
        [h[0], h[1], h[2]],
        [h[3], h[4], h[5]],
        [h[6], h[7], 1.0],
    ]
    if abs(_det_3x3(H)) < 1e-9:
        return None
    return H


def transform_point(H: list[list[float]], x: float, y: float) -> tuple[float, float]:
    """Apply 3x3 homography H to point (x, y)."""
    w = H[2][0] * x + H[2][1] * y + H[2][2]
    if abs(w) < 1e-9:
        return float(x), float(y)
    u = (H[0][0] * x + H[0][1] * y + H[0][2]) / w
    v = (H[1][0] * x + H[1][1] * y + H[1][2]) / w
    return round(u, 5), round(v, 5)


def _default_state() -> dict[str, Any]:
    return {
        "calibrated": False,
        "enabled": True,
        "theme": "cyber-green",
        "projector_resolution": [1920, 1080],
        "camera_points": [list(p) for p in DEFAULT_CORNERS],
        "projector_points": [list(p) for p in DEFAULT_CORNERS],
        "homography": [list(r) for r in IDENTITY_H],
        "homography_inv": [list(r) for r in IDENTITY_H],
        "highlight_keyword": "",
        "annotations": [],
        "updated_at": None,
    }


def _load_state() -> dict[str, Any]:
    state = _default_state()
    path = _calibration_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                state.update(saved)
        except (json.JSONDecodeError, OSError):
            pass
    return state


def _save_state(state: dict[str, Any]) -> None:
    path = _calibration_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    state["updated_at"] = _utc_now()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def get_calibration() -> dict[str, Any]:
    with _proj_lock:
        return _load_state()


def save_calibration(
    *,
    camera_points: list[list[float]],
    projector_points: list[list[float]],
    projector_resolution: list[int] | None = None,
) -> tuple[bool, dict[str, Any] | str]:
    """Compute and persist camera -> projector homography from 4 normalized corner pairs."""
    H = compute_homography(camera_points, projector_points)
    H_inv = compute_homography(projector_points, camera_points)
    if H is None or H_inv is None:
        return False, "Points are degenerate or collinear — provide 4 distinct non-collinear corner points"

    with _proj_lock:
        state = _load_state()
        state["calibrated"] = True
        state["camera_points"] = [[float(p[0]), float(p[1])] for p in camera_points]
        state["projector_points"] = [[float(p[0]), float(p[1])] for p in projector_points]
        state["homography"] = H
        state["homography_inv"] = H_inv
        if projector_resolution and len(projector_resolution) == 2:
            state["projector_resolution"] = [max(320, int(projector_resolution[0])), max(240, int(projector_resolution[1]))]
        _save_state(state)
        return True, state


def reset_calibration() -> dict[str, Any]:
    with _proj_lock:
        state = _default_state()
        _save_state(state)
        return state


def update_projection_options(
    *,
    enabled: bool | None = None,
    theme: str | None = None,
    highlight_keyword: str | None = None,
) -> dict[str, Any]:
    with _proj_lock:
        state = _load_state()
        if enabled is not None:
            state["enabled"] = bool(enabled)
        if theme and theme in ALLOWED_THEMES:
            state["theme"] = theme
        if highlight_keyword is not None:
            state["highlight_keyword"] = str(highlight_keyword).strip()[:80]
        _save_state(state)
        return state


def add_annotation(label: str, x: float, y: float, color: str = "#00ff88", space: str = "projector") -> dict[str, Any]:
    """Add a manual desk pin/label annotation (normalized 0..1 in projector or camera space)."""
    with _proj_lock:
        state = _load_state()
        px, py = float(x), float(y)
        if space == "camera":
            px, py = transform_point(state["homography"], px, py)
        ann = {
            "id": f"ann-{uuid.uuid4().hex[:8]}",
            "label": (label or "Marker").strip()[:80],
            "x": round(max(0.0, min(1.0, px)), 5),
            "y": round(max(0.0, min(1.0, py)), 5),
            "color": color if str(color).startswith("#") and len(str(color)) in (4, 7) else "#00ff88",
            "created_at": _utc_now(),
        }
        anns = list(state.get("annotations") or [])
        anns.append(ann)
        state["annotations"] = anns[-50:]
        _save_state(state)
        return ann


def clear_annotations(ann_id: str | None = None) -> list[dict[str, Any]]:
    with _proj_lock:
        state = _load_state()
        if ann_id:
            state["annotations"] = [a for a in (state.get("annotations") or []) if a.get("id") != ann_id]
        else:
            state["annotations"] = []
        _save_state(state)
        return list(state["annotations"])


def project_detections(
    detections: list[dict[str, Any]],
    frame_size: tuple[int, int] | list[int] = (640, 480),
) -> list[dict[str, Any]]:
    """Map normalized camera detections & contours into projector normalized coordinates (0..1)."""
    state = get_calibration()
    H = state.get("homography") or IDENTITY_H
    w = max(1, int(frame_size[0] or 640))
    h = max(1, int(frame_size[1] or 480))
    out: list[dict[str, Any]] = []

    for det in detections or []:
        bbox_norm = det.get("bbox_norm")
        if not bbox_norm:
            bbox = det.get("bbox")
            if not bbox or len(bbox) != 4:
                continue
            bbox_norm = [bbox[0] / w, bbox[1] / h, bbox[2] / w, bbox[3] / h]
        x1, y1, x2, y2 = bbox_norm
        corners = [
            transform_point(H, x1, y1),
            transform_point(H, x2, y1),
            transform_point(H, x2, y2),
            transform_point(H, x1, y2),
        ]
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        proj_det: dict[str, Any] = {
            "id": det.get("id"),
            "class": det.get("class", "object"),
            "confidence": det.get("confidence", 0.0),
            "inventory_matches": det.get("inventory_matches") or [],
            "quad": [[c[0], c[1]] for c in corners],
            "bbox_proj": [round(min(xs), 5), round(min(ys), 5), round(max(xs), 5), round(max(ys), 5)],
            "center_proj": [round(sum(xs) / 4.0, 5), round(sum(ys) / 4.0, 5)],
        }
        contour = det.get("contour")
        if contour and len(contour) >= 3:
            # Downsample dense contours for smooth SVG rendering on projector
            step = max(1, len(contour) // 40)
            proj_det["contour_proj"] = [
                list(transform_point(H, pt[0] / w, pt[1] / h))
                for pt in contour[::step]
            ]
        out.append(proj_det)
    return out


def get_projection_snapshot() -> dict[str, Any]:
    """Return full live state for /projection view and /api/projection/state."""
    from services import workspace_state as ws

    cal = get_calibration()
    det_snap = ws.get_detection_snapshot()
    proc = ws.get_active_procedure()
    projected = project_detections(det_snap["detections"], det_snap["frame_size"])

    active_step = None
    focus_keyword = (cal.get("highlight_keyword") or "").strip()
    if proc and proc.get("steps"):
        idx = int(proc.get("current_index") or 0)
        if 0 <= idx < len(proc["steps"]):
            active_step = {
                "title": proc.get("title") or "Procedure",
                "index": idx,
                "total": len(proc["steps"]),
                "step": proc["steps"][idx],
            }
            if not focus_keyword:
                focus_keyword = (proc["steps"][idx].get("focus_keyword") or "").strip()

    for p in projected:
        cls_low = (p.get("class") or "").lower()
        inv_names = " ".join((m.get("name") or "").lower() for m in p.get("inventory_matches") or [])
        p["highlighted"] = bool(focus_keyword and (focus_keyword.lower() in cls_low or focus_keyword.lower() in inv_names))

    return {
        "enabled": bool(cal.get("enabled", True)),
        "calibrated": bool(cal.get("calibrated", False)),
        "theme": cal.get("theme", "cyber-green"),
        "projector_resolution": cal.get("projector_resolution", [1920, 1080]),
        "camera_points": cal.get("camera_points", DEFAULT_CORNERS),
        "projector_points": cal.get("projector_points", DEFAULT_CORNERS),
        "highlight_keyword": focus_keyword,
        "annotations": cal.get("annotations") or [],
        "detections": projected,
        "active_step": active_step,
        "updated_at": det_snap.get("updated_at") or cal.get("updated_at"),
    }
