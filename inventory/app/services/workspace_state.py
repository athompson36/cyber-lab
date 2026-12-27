"""
Workspace AI v2 State & Multi-Client VisionBroadcaster (Phase 3.1–3.3).

Features:
- Single background VisionBroadcaster thread fanning out raw & overlay JPEGs to any
  number of concurrent MJPEG clients (Workspace UI, /projection, LAN tablets).
- Persisted camera & detection settings (rotation 0/90/180/270, device, FPS, model, confidence).
- Visual inventory matching enriching each detection with bbox_norm + matched SQLite items.
- Persisted step-by-step procedures (artifacts/workspace_procedures.json) surviving restarts.
- Optional Redis pub/sub broadcast on 'cyberlab:vision:detections' for voice-service & projection.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import config as config_module
from services.ai_client import get_openai_client

# Single long-lived camera handle owned exclusively by VisionBroadcaster / calibrate.
_workspace_cap = None
_workspace_cap_device: int | None = None
_workspace_cap_lock = threading.Lock()

# Latest enriched YOLO detections + frame dimensions.
_workspace_latest_detections: list[dict[str, Any]] = []
_workspace_frame_size: tuple[int, int] = (640, 480)
_workspace_detections_updated_at: str | None = None
_workspace_detection_lock = threading.Lock()

# Procedure state lock (persisted to artifacts/workspace_procedures.json).
_workspace_procedure_lock = threading.Lock()

# Vision API async refinement cache
WORKSPACE_SUSPICIOUS_CLASSES = frozenset({
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "skateboard",
})

_workspace_vision_labels: dict = {}
_workspace_vision_inflight: set = set()
_workspace_refined_lock = threading.Lock()

# Bench hardware synonyms to improve visual -> inventory matching
_HARDWARE_SYNONYMS: dict[str, list[str]] = {
    "cell phone": ["lilygo", "t-deck", "pinephone", "flipper", "handheld", "watch"],
    "remote": ["flipper", "t-deck", "controller", "remote"],
    "clock": ["watch", "lumari", "pinetime", "amoled"],
    "circuit board": ["esp32", "t-beam", "heltec", "raspberry", "arduino", "teensy", "board", "mcu"],
    "pcb": ["esp32", "t-beam", "heltec", "raspberry", "arduino", "teensy", "board"],
    "microcontroller": ["esp32", "arduino", "teensy", "nrf52", "stm32"],
    "board": ["esp32", "t-beam", "heltec", "raspberry", "arduino", "teensy"],
    "antenna": ["lora", "sx1262", "915", "gps", "antenna"],
    "cable": ["usb", "pogo", "cable", "wire"],
    "battery": ["lipo", "18650", "battery", "power"],
    "sensor": ["gps", "bme", "imu", "sensor"],
    "display": ["oled", "amoled", "lcd", "screen", "display"],
    "screwdriver": ["screwdriver", "tool", "driver"],
    "wrench": ["wrench", "tool"],
    "multimeter": ["multimeter", "meter", "probe"],
}

DEFAULT_WORKSPACE_SETTINGS = {
    "device": 0,
    "rotation_deg": 180,  # Logitech Brio mounted upside down by default
    "target_fps": 15,
    "detect_every_n": 3,
    "model_path": "yolov8n-seg.pt",
    "confidence": 0.15,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _baseline_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "workspace_baseline.json")


def _vision_labels_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "workspace_vision_labels.json")


def _settings_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "workspace_settings.json")


def _procedures_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "workspace_procedures.json")


# --- Persisted Workspace Camera & Model Settings (Task 3.1 / 3.3) ---


def get_workspace_settings() -> dict[str, Any]:
    out = dict(DEFAULT_WORKSPACE_SETTINGS)
    path = _settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                out.update(saved)
        except (json.JSONDecodeError, OSError):
            pass
    if out.get("rotation_deg") not in (0, 90, 180, 270):
        out["rotation_deg"] = 180
    return out


def save_workspace_settings(updates: dict[str, Any]) -> tuple[bool, dict[str, Any] | str]:
    current = get_workspace_settings()
    if "device" in updates and updates["device"] is not None:
        try:
            current["device"] = max(0, min(16, int(updates["device"])))
        except (TypeError, ValueError):
            return False, "device must be an integer 0..16"
    if "rotation_deg" in updates and updates["rotation_deg"] is not None:
        try:
            rot = int(updates["rotation_deg"]) % 360
        except (TypeError, ValueError):
            return False, "rotation_deg must be one of 0, 90, 180, 270"
        if rot not in (0, 90, 180, 270):
            return False, "rotation_deg must be one of 0, 90, 180, 270"
        current["rotation_deg"] = rot
    if "target_fps" in updates and updates["target_fps"] is not None:
        try:
            current["target_fps"] = max(1, min(30, int(updates["target_fps"])))
        except (TypeError, ValueError):
            return False, "target_fps must be 1..30"
    if "detect_every_n" in updates and updates["detect_every_n"] is not None:
        try:
            current["detect_every_n"] = max(1, min(15, int(updates["detect_every_n"])))
        except (TypeError, ValueError):
            return False, "detect_every_n must be 1..15"
    if "confidence" in updates and updates["confidence"] is not None:
        try:
            current["confidence"] = round(max(0.05, min(0.95, float(updates["confidence"]))), 3)
        except (TypeError, ValueError):
            return False, "confidence must be between 0.05 and 0.95"
    if "model_path" in updates and updates["model_path"]:
        import vision_ops
        ok, res = vision_ops.set_yolo_model(str(updates["model_path"]))
        if not ok:
            return False, res
        current["model_path"] = res

    path = _settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)
    os.replace(tmp, path)
    return True, current


def rotate_frame(frame_bgr, rotation_deg: int):
    """Rotate a BGR frame by 0, 90, 180, or 270 degrees clockwise."""
    import cv2

    deg = int(rotation_deg or 0) % 360
    if deg == 90:
        return cv2.rotate(frame_bgr, cv2.ROTATE_90_CLOCKWISE)
    if deg == 180:
        return cv2.rotate(frame_bgr, cv2.ROTATE_180)
    if deg == 270:
        return cv2.rotate(frame_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame_bgr


# --- Visual Inventory Matching & Hotspot Enrichment (Task 3.2) ---


def _extract_search_tokens(label: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9\s\-_]", " ", (label or "").lower()).strip()
    tokens = [t for t in re.split(r"[\s_\-]+", clean) if len(t) >= 2]
    expanded = list(tokens)
    for phrase, syns in _HARDWARE_SYNONYMS.items():
        if phrase in clean or any(t == phrase for t in tokens):
            expanded.extend(syns)
    # Deduplicate preserving order
    seen = set()
    out = []
    for tok in expanded:
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out[:10]


def match_detections_to_inventory(
    detections: list[dict[str, Any]],
    frame_size: tuple[int, int] = (640, 480),
    conn=None,
) -> list[dict[str, Any]]:
    """
    Enrich each detection with stable id, normalized bbox_norm [x1,y1,x2,y2] (0..1),
    and top 3 matching SQLite inventory items based on class/vision label & hardware synonyms.
    """
    w = max(1, int(frame_size[0] or 640))
    h = max(1, int(frame_size[1] or 480))
    owned_conn = False
    if conn is None:
        try:
            from services.db import open_db_connection
            conn = open_db_connection()
            owned_conn = conn is not None
        except Exception:
            conn = None

    items_cache: list[dict[str, Any]] = []
    if conn is not None:
        try:
            rows = conn.execute(
                "SELECT id, name, category, part_number, manufacturer, location, quantity, notes FROM items"
            ).fetchall()
            items_cache = [dict(r) for r in rows]
        except Exception:
            items_cache = []
        finally:
            if owned_conn:
                try:
                    conn.close()
                except Exception:
                    pass

    enriched: list[dict[str, Any]] = []
    for idx, det in enumerate(detections):
        d = dict(det)
        d["id"] = d.get("id") or f"det-{idx}"
        bbox = d.get("bbox")
        if bbox and len(bbox) == 4:
            x1, y1, x2, y2 = bbox
            d["bbox_norm"] = [
                round(max(0.0, min(1.0, x1 / w)), 4),
                round(max(0.0, min(1.0, y1 / h)), 4),
                round(max(0.0, min(1.0, x2 / w)), 4),
                round(max(0.0, min(1.0, y2 / h)), 4),
            ]
        tokens = _extract_search_tokens(d.get("class") or "")
        matches = []
        if tokens and items_cache:
            for it in items_cache:
                hay = " ".join(
                    str(it.get(k) or "") for k in ("id", "name", "category", "part_number", "manufacturer", "notes")
                ).lower()
                score = 0
                for tok in tokens:
                    if tok in (it.get("name") or "").lower():
                        score += 3
                    elif tok in (it.get("part_number") or "").lower() or tok in (it.get("category") or "").lower():
                        score += 2
                    elif tok in hay:
                        score += 1
                if score > 0:
                    matches.append({
                        "id": it["id"],
                        "name": it["name"],
                        "category": it.get("category") or "",
                        "location": it.get("location") or "",
                        "quantity": it.get("quantity"),
                        "score": score,
                    })
            matches.sort(key=lambda m: (-m["score"], m["name"]))
        d["inventory_matches"] = matches[:3]
        enriched.append(d)
    return enriched


def get_latest_detections() -> list[dict[str, Any]]:
    with _workspace_detection_lock:
        return [dict(d) for d in _workspace_latest_detections]


def get_detection_snapshot() -> dict[str, Any]:
    with _workspace_detection_lock:
        return {
            "detections": [dict(d) for d in _workspace_latest_detections],
            "frame_size": list(_workspace_frame_size),
            "updated_at": _workspace_detections_updated_at,
        }


def set_latest_detections(detections: list[dict[str, Any]], frame_size: tuple[int, int] = (640, 480)) -> list[dict[str, Any]]:
    """Update cached detections (running inventory matching) and optionally publish to Redis."""
    global _workspace_frame_size, _workspace_detections_updated_at
    enriched = match_detections_to_inventory(detections, frame_size=frame_size)
    now = _utc_now()
    with _workspace_detection_lock:
        _workspace_latest_detections[:] = enriched
        _workspace_frame_size = (int(frame_size[0]), int(frame_size[1]))
        _workspace_detections_updated_at = now
    _publish_redis_event("cyberlab:vision:detections", {
        "detections": enriched,
        "frame_size": list(frame_size),
        "updated_at": now,
    })
    return enriched


def _publish_redis_event(channel: str, payload: dict[str, Any]) -> None:
    """Best-effort publish to Redis when REDIS_URL is configured. Never raises."""
    url = (os.environ.get("REDIS_URL") or "").strip()
    if not url:
        return
    try:
        import redis as redis_lib
        client = redis_lib.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.publish(channel, json.dumps(payload, ensure_ascii=False))
    except Exception:
        pass


# --- Persisted Step-by-Step Procedures (Task 3.2) ---


def _load_procedures_store() -> dict[str, Any]:
    path = _procedures_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("active_id", None)
                data.setdefault("procedures", {})
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {"active_id": None, "procedures": {}}


def _save_procedures_store(store: dict[str, Any]) -> None:
    path = _procedures_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _normalize_steps(steps: list) -> list[dict[str, Any]]:
    out = []
    for i, s in enumerate(steps or []):
        if isinstance(s, str):
            out.append({"step_index": i + 1, "text": s.strip(), "focus_keyword": None})
        elif isinstance(s, dict):
            out.append({
                "step_index": int(s.get("step_index", i + 1)),
                "text": str(s.get("text") or "").strip(),
                "focus_keyword": (str(s.get("focus_keyword") or "").strip() or None),
            })
    return [s for s in out if s["text"]]


def save_procedure(
    steps: list,
    title: str = "",
    proc_id: str | None = None,
    activate: bool = True,
) -> dict[str, Any]:
    """Create or update a persisted Workspace procedure and optionally make it active."""
    norm_steps = _normalize_steps(steps)
    now = _utc_now()
    pid = re.sub(r"[^a-zA-Z0-9_\-]", "", (proc_id or "").strip()) or f"proc-{uuid.uuid4().hex[:8]}"
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        existing = store["procedures"].get(pid) or {}
        record = {
            "id": pid,
            "title": (title or existing.get("title") or (norm_steps[0]["text"][:48] if norm_steps else "Procedure")).strip(),
            "steps": norm_steps,
            "current_index": 0,
            "completed_steps": [],
            "created_at": existing.get("created_at") or now,
            "updated_at": now,
        }
        store["procedures"][pid] = record
        if activate:
            store["active_id"] = pid
        _save_procedures_store(store)
        return dict(record)


def list_procedures() -> dict[str, Any]:
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        procs = sorted(
            store["procedures"].values(),
            key=lambda p: p.get("updated_at") or "",
            reverse=True,
        )
        return {"active_id": store.get("active_id"), "procedures": procs}


def get_active_procedure() -> dict[str, Any] | None:
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        aid = store.get("active_id")
        if aid and aid in store["procedures"]:
            return dict(store["procedures"][aid])
        return None


def activate_procedure(proc_id: str) -> dict[str, Any] | None:
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        if proc_id not in store["procedures"]:
            return None
        store["active_id"] = proc_id
        _save_procedures_store(store)
        return dict(store["procedures"][proc_id])


def delete_procedure(proc_id: str) -> bool:
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        if proc_id not in store["procedures"]:
            return False
        del store["procedures"][proc_id]
        if store.get("active_id") == proc_id:
            remaining = list(store["procedures"].keys())
            store["active_id"] = remaining[0] if remaining else None
        _save_procedures_store(store)
        return True


def get_procedure_state() -> tuple[list, int]:
    proc = get_active_procedure()
    if not proc:
        return [], 0
    return list(proc.get("steps") or []), int(proc.get("current_index") or 0)


def set_procedure_steps(steps: list, title: str = "") -> dict[str, Any]:
    return save_procedure(steps, title=title, activate=True)


def set_current_step_index(index: int, mark_completed: bool | None = None) -> int:
    with _workspace_procedure_lock:
        store = _load_procedures_store()
        aid = store.get("active_id")
        if not aid or aid not in store["procedures"]:
            return 0
        proc = store["procedures"][aid]
        steps = proc.get("steps") or []
        if not steps:
            return 0
        clamped = max(0, min(len(steps) - 1, int(index)))
        prev = int(proc.get("current_index") or 0)
        completed = set(proc.get("completed_steps") or [])
        if mark_completed is True:
            completed.add(prev)
        elif mark_completed is False:
            completed.discard(clamped)
        proc["current_index"] = clamped
        proc["completed_steps"] = sorted(completed)
        proc["updated_at"] = _utc_now()
        _save_procedures_store(store)
        return clamped


# --- Vision API Async Refinement & Baseline ---


def _vision_cache_key(d: dict) -> tuple | None:
    bbox = d.get("bbox")
    if not bbox or len(bbox) != 4:
        return None
    x1, y1, x2, y2 = bbox
    cx = (x1 + x2) // 2
    cy = (y1 + y2) // 2
    area = (x2 - x1) * (y2 - y1)
    return (cx // 25, cy // 25, min(area // 500, 999))


def _load_vision_labels() -> dict:
    try:
        path = _vision_labels_path()
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            raw = data.get("labels") or data
            out = {}
            for k, v in raw.items():
                if not v:
                    continue
                try:
                    key = tuple(json.loads(k)) if isinstance(k, str) and k.startswith("[") else (k if isinstance(k, tuple) else tuple(k))
                    out[key] = (v or "").strip()
                except Exception:
                    pass
            return out
    except Exception:
        pass
    return {}


def _save_vision_label(key: tuple, label: str) -> None:
    try:
        path = _vision_labels_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with _workspace_refined_lock:
            _workspace_vision_labels[key] = label
            labels_dict = {json.dumps(k): v for k, v in _workspace_vision_labels.items()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"labels": labels_dict}, f, indent=2)
    except Exception:
        pass


def _refine_detection_with_vision(frame_bgr, detection) -> str | None:
    try:
        import cv2
    except ImportError:
        return None
    if not config_module.get_openai_api_key():
        return None
    bbox = detection.get("bbox")
    if not bbox or len(bbox) != 4:
        return None
    x1, y1, x2, y2 = bbox
    h, w = frame_bgr.shape[:2]
    pad = 10
    x1 = max(0, x1 - pad)
    y1 = max(0, y1 - pad)
    x2 = min(w, x2 + pad)
    y2 = min(h, y2 + pad)
    if x2 <= x1 or y2 <= y1:
        return None
    crop = frame_bgr[y1:y2, x1:x2]
    _, jpeg = cv2.imencode(".jpg", crop)
    if jpeg is None:
        return None
    b64 = base64.b64encode(jpeg.tobytes()).decode("ascii")
    try:
        client = get_openai_client()
        resp = client.chat.completions.create(
            model=config_module.get_openai_model(),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "What is this object? Reply with only one word or a short phrase (e.g. 'crescent wrench', 'screwdriver', 'multimeter'). No punctuation."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }
            ],
            max_tokens=30,
        )
        text = (resp.choices[0].message.content or "").strip()
        return text[:50] if text else None
    except Exception:
        return None


def _enqueue_vision_label(key: tuple, frame_bgr, detection: dict) -> None:
    """Run Vision API labeling off the capture thread so live video never stalls."""
    with _workspace_refined_lock:
        if key in _workspace_vision_labels or key in _workspace_vision_inflight:
            return
        _workspace_vision_inflight.add(key)
    frame_copy = frame_bgr.copy()
    det_copy = dict(detection)

    def _worker():
        try:
            label = _refine_detection_with_vision(frame_copy, det_copy)
            if label:
                _save_vision_label(key, label)
        finally:
            with _workspace_refined_lock:
                _workspace_vision_inflight.discard(key)

    threading.Thread(target=_worker, daemon=True).start()


def baseline_classes() -> set:
    try:
        path = _baseline_path()
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            classes = data.get("classes") or []
            return {
                (c or "").strip().lower()
                for c in classes
                if (c or "").strip() and (c or "").strip().lower() not in WORKSPACE_SUSPICIOUS_CLASSES
            }
    except Exception:
        pass
    return set()


def apply_baseline_filter(detections: list) -> list:
    baseline = baseline_classes()
    if not baseline:
        return detections
    return [d for d in detections if (d.get("class") or "").strip().lower() not in baseline]


# --- Camera Management & Async Multi-Client VisionBroadcaster (Task 3.1) ---


def ensure_camera(device: int = 0):
    global _workspace_cap, _workspace_cap_device
    try:
        import cv2
    except ImportError:
        return False, None
    with _workspace_cap_lock:
        if _workspace_cap is not None and _workspace_cap_device == device and _workspace_cap.isOpened():
            return True, _workspace_cap
        if _workspace_cap is not None:
            try:
                _workspace_cap.release()
            except Exception:
                pass
            _workspace_cap = None
            _workspace_cap_device = None
        cap = cv2.VideoCapture(device)
        if not cap.isOpened():
            return False, None
        _workspace_cap = cap
        _workspace_cap_device = device
        return True, _workspace_cap


def list_cameras() -> dict:
    result: dict = {"cameras": [], "error": None}
    try:
        import cv2

        with _workspace_cap_lock:
            if _workspace_cap is not None and _workspace_cap_device is not None and _workspace_cap.isOpened():
                result["cameras"].append({"id": _workspace_cap_device, "name": f"Camera {_workspace_cap_device}"})
        for i in range(3):
            if _workspace_cap is not None and _workspace_cap_device == i:
                continue
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                result["cameras"].append({"id": i, "name": f"Camera {i}"})
                cap.release()
        if not result["cameras"]:
            result["cameras"] = [{"id": 0, "name": "Camera 0"}]
    except ImportError:
        result["error"] = "opencv not installed (pip install opencv-python-headless)"
    except Exception as e:
        result["error"] = str(e)[:200]
    return result


def calibrate_baseline(device: int | None = None) -> tuple[bool, list | str, int]:
    try:
        import cv2
    except ImportError:
        return False, "opencv not installed", 503
    settings = get_workspace_settings()
    dev = settings["device"] if device is None else device
    ok, cap = ensure_camera(dev)
    if not ok or cap is None:
        return False, "No camera available", 503
    with _workspace_cap_lock:
        ret, frame = _workspace_cap.read() if _workspace_cap else (False, None)
    if not ret or frame is None:
        return False, "Could not read frame", 503
    frame = rotate_frame(frame, settings.get("rotation_deg", 180))
    try:
        from vision_ops import run_detection

        raw = run_detection(frame.copy(), confidence=settings.get("confidence", 0.15), model_name=settings.get("model_path"))
    except Exception as e:
        return False, str(e)[:200], 500
    classes = sorted(
        c
        for c in {(d.get("class") or "").strip() for d in raw if (d.get("class") or "").strip()}
        if c.lower() not in WORKSPACE_SUSPICIOUS_CLASSES
    )
    try:
        path = _baseline_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"classes": classes}, f, indent=2)
    except Exception as e:
        return False, "Could not save baseline: " + str(e)[:150], 500
    return True, classes, 200


class VisionBroadcaster:
    """
    Single background capture + YOLO inference hub fanning frames out to unlimited MJPEG subscribers.
    Prevents multiple browser tabs or LAN devices from contending on VideoCapture.read().
    """

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._running = False
        self._thread: threading.Thread | None = None
        self._subscribers = 0
        self._frame_seq = 0
        self._latest_raw_jpeg: bytes | None = None
        self._latest_overlay_jpeg: bytes | None = None
        self._device = 0
        self._rotation_deg = 180
        self._last_fps = 0.0
        self._last_error: str | None = None

    def ensure_running(self, device: int = 0, rotation_deg: int = 180) -> bool:
        ok, _ = ensure_camera(device)
        if not ok:
            return False
        with self._cond:
            self._device = device
            self._rotation_deg = int(rotation_deg) % 360
            if not self._running or self._thread is None or not self._thread.is_alive():
                self._running = True
                self._last_error = None
                self._thread = threading.Thread(target=self._loop, name="VisionBroadcaster", daemon=True)
                self._thread.start()
        return True

    def stop(self) -> None:
        with self._cond:
            self._running = False
            self._cond.notify_all()

    def status(self) -> dict[str, Any]:
        import vision_ops
        with self._cond:
            return {
                "running": self._running and (self._thread is not None and self._thread.is_alive()),
                "subscribers": self._subscribers,
                "frame_seq": self._frame_seq,
                "device": self._device,
                "rotation_deg": self._rotation_deg,
                "fps": round(self._last_fps, 1),
                "last_error": self._last_error,
                "model": vision_ops.get_model_info(),
            }

    def subscribe(self, overlay: bool = False):
        """Generator yielding MJPEG chunks from the shared broadcaster."""
        with self._cond:
            self._subscribers += 1
        last_seq = -1
        try:
            while True:
                with self._cond:
                    if not self._running:
                        break
                    if self._frame_seq == last_seq:
                        self._cond.wait(timeout=3.0)
                    if not self._running:
                        break
                    if self._frame_seq == last_seq:
                        continue
                    last_seq = self._frame_seq
                    jpeg = self._latest_overlay_jpeg if overlay else self._latest_raw_jpeg
                if jpeg:
                    chunk = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                    try:
                        yield chunk
                    except (GeneratorExit, BrokenPipeError, ConnectionResetError, OSError):
                        break
        finally:
            with self._cond:
                self._subscribers = max(0, self._subscribers - 1)

    def _loop(self) -> None:
        import cv2
        import vision_ops

        frame_count = 0
        fps_t0 = time.monotonic()
        fps_frames = 0
        idle_since: float | None = None

        while True:
            with self._cond:
                if not self._running:
                    break
                subs = self._subscribers
                rot_override = self._rotation_deg
            if subs <= 0:
                if idle_since is None:
                    idle_since = time.monotonic()
                elif time.monotonic() - idle_since > 20.0:
                    # Gracefully pause capture loop when no clients are viewing
                    with self._cond:
                        self._running = False
                        self._cond.notify_all()
                    break
                time.sleep(0.2)
                continue
            idle_since = None

            settings = get_workspace_settings()
            target_fps = max(1, min(30, int(settings.get("target_fps", 15))))
            detect_every = max(1, int(settings.get("detect_every_n", 3)))
            t_start = time.monotonic()

            with _workspace_cap_lock:
                cap = _workspace_cap
                if cap is None or not cap.isOpened():
                    with self._cond:
                        self._last_error = "Camera closed"
                        self._running = False
                        self._cond.notify_all()
                    break
                ret, frame = cap.read()

            if not ret or frame is None:
                time.sleep(0.05)
                continue

            frame = rotate_frame(frame, rot_override)
            frame_count += 1
            h, w = frame.shape[:2]

            if frame_count % detect_every == 0:
                try:
                    quad = vision_ops.get_workmat_quad(frame)
                    if quad is not None:
                        rect = vision_ops.rectify_frame(frame, quad)
                        if rect is not None:
                            warped, H_inv = rect
                            detections = vision_ops.run_detection(
                                warped,
                                confidence=settings.get("confidence", 0.15),
                                model_name=settings.get("model_path"),
                            )
                            detections = vision_ops.map_detections_to_original(detections, H_inv, h, w)
                        else:
                            detections = vision_ops.run_detection(
                                frame.copy(),
                                confidence=settings.get("confidence", 0.15),
                                model_name=settings.get("model_path"),
                            )
                    else:
                        detections = vision_ops.run_detection(
                            frame.copy(),
                            confidence=settings.get("confidence", 0.15),
                            model_name=settings.get("model_path"),
                        )
                    detections = apply_baseline_filter(detections)
                    with _workspace_refined_lock:
                        if not _workspace_vision_labels:
                            _workspace_vision_labels.update(_load_vision_labels())
                        vision_snapshot = dict(_workspace_vision_labels)
                    to_ask_vision = None
                    for d in detections:
                        key = _vision_cache_key(d)
                        if key is not None and key in vision_snapshot:
                            d["class"] = vision_snapshot[key]
                            continue
                        cl = (d.get("class") or "").strip().lower()
                        if cl in WORKSPACE_SUSPICIOUS_CLASSES:
                            d["class"] = "object"
                            if to_ask_vision is None and key is not None:
                                to_ask_vision = (key, d)
                    if to_ask_vision is not None:
                        key, d = to_ask_vision
                        _enqueue_vision_label(key, frame, d)
                    set_latest_detections(detections, frame_size=(w, h))
                except Exception:
                    pass

            ok_raw, raw_buf = cv2.imencode(".jpg", frame)
            raw_bytes = raw_buf.tobytes() if ok_raw and raw_buf is not None else None

            overlay_frame = frame.copy()
            detections = get_latest_detections()
            steps, current_index = get_procedure_state()
            focus_keyword = None
            if steps and 0 <= current_index < len(steps):
                focus_keyword = steps[current_index].get("focus_keyword")
            try:
                vision_ops.draw_overlay(
                    overlay_frame,
                    detections,
                    current_step_index=current_index if focus_keyword else None,
                    focus_keyword=focus_keyword,
                )
            except Exception:
                pass
            ok_ov, ov_buf = cv2.imencode(".jpg", overlay_frame)
            ov_bytes = ov_buf.tobytes() if ok_ov and ov_buf is not None else raw_bytes

            fps_frames += 1
            now = time.monotonic()
            if now - fps_t0 >= 1.0:
                measured_fps = fps_frames / (now - fps_t0)
                fps_t0 = now
                fps_frames = 0
            else:
                measured_fps = self._last_fps

            with self._cond:
                self._latest_raw_jpeg = raw_bytes
                self._latest_overlay_jpeg = ov_bytes
                self._frame_seq += 1
                self._last_fps = measured_fps
                self._cond.notify_all()

            elapsed = time.monotonic() - t_start
            sleep_for = (1.0 / target_fps) - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)


_broadcaster = VisionBroadcaster()


def get_broadcaster_status() -> dict[str, Any]:
    return _broadcaster.status()


def gen_workspace_frames(overlay: bool = False, flip_video: bool = True, device: int | None = None, rotation_deg: int | None = None):
    """Yield MJPEG frames from the shared async VisionBroadcaster."""
    settings = get_workspace_settings()
    dev = settings["device"] if device is None else device
    if rotation_deg is None:
        rot = settings.get("rotation_deg", 180) if flip_video else 0
    else:
        rot = int(rotation_deg) % 360
    if not _broadcaster.ensure_running(device=dev, rotation_deg=rot):
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
        return
    yield from _broadcaster.subscribe(overlay=overlay)
