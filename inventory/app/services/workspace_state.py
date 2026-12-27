"""Workspace webcam capture, YOLOv8-seg detection, async Vision labeling, baseline, and procedure state."""
from __future__ import annotations

import base64
import json
import os
import threading

from config import ARTIFACTS_DIR, get_openai_api_key, get_openai_model
from services.ai_client import get_openai_client

# Single long-lived camera: open once on first stream, keep open for detection availability.
_workspace_cap = None
_workspace_cap_device = None
_workspace_cap_lock = threading.Lock()

# Latest YOLO detections (updated from stream); used by overlay and chat.
_workspace_latest_detections: list = []
_workspace_detection_lock = threading.Lock()
_workspace_frame_count = 0

# Procedure steps from chat (AI-generated); current step index for overlay highlight.
_workspace_procedure_steps: list = []
_workspace_current_step_index = 0
_workspace_procedure_lock = threading.Lock()

WORKSPACE_BASELINE_PATH = os.path.join(ARTIFACTS_DIR, "workspace_baseline.json")
WORKSPACE_REFINED_LABELS_PATH = os.path.join(ARTIFACTS_DIR, "workspace_refined_labels.json")
WORKSPACE_VISION_LABELS_PATH = os.path.join(ARTIFACTS_DIR, "workspace_vision_labels.json")

# YOLO (COCO) has no "wrench"/"tool"; use vision API as primary label for suspicious classes.
WORKSPACE_SUSPICIOUS_CLASSES = frozenset({
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "skateboard",
})

_workspace_vision_labels: dict = {}
_workspace_vision_inflight: set = set()
_workspace_refined_lock = threading.Lock()


def get_latest_detections() -> list:
    with _workspace_detection_lock:
        return list(_workspace_latest_detections)


def get_procedure_state() -> tuple[list, int]:
    with _workspace_procedure_lock:
        return list(_workspace_procedure_steps), _workspace_current_step_index


def set_procedure_steps(steps: list) -> None:
    global _workspace_procedure_steps, _workspace_current_step_index
    with _workspace_procedure_lock:
        _workspace_procedure_steps = list(steps)
        _workspace_current_step_index = 0


def set_current_step_index(index: int) -> int:
    global _workspace_current_step_index
    with _workspace_procedure_lock:
        if 0 <= index < len(_workspace_procedure_steps):
            _workspace_current_step_index = index
        return _workspace_current_step_index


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
        if os.path.isfile(WORKSPACE_VISION_LABELS_PATH):
            with open(WORKSPACE_VISION_LABELS_PATH, encoding="utf-8") as f:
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
        os.makedirs(os.path.dirname(WORKSPACE_VISION_LABELS_PATH), exist_ok=True)
        with _workspace_refined_lock:
            _workspace_vision_labels[key] = label
            labels_dict = {json.dumps(k): v for k, v in _workspace_vision_labels.items()}
        with open(WORKSPACE_VISION_LABELS_PATH, "w", encoding="utf-8") as f:
            json.dump({"labels": labels_dict}, f, indent=2)
    except Exception:
        pass


def _refine_detection_with_vision(frame_bgr, detection) -> str | None:
    try:
        import cv2
    except ImportError:
        return None
    if not get_openai_api_key():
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
            model=get_openai_model(),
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
    """Run Vision API labeling off the MJPEG stream thread so live video never stalls."""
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
        if os.path.isfile(WORKSPACE_BASELINE_PATH):
            with open(WORKSPACE_BASELINE_PATH, encoding="utf-8") as f:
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


def calibrate_baseline(device: int = 0) -> tuple[bool, list | str, int]:
    try:
        import cv2
    except ImportError:
        return False, "opencv not installed", 503
    ok, cap = ensure_camera(device)
    if not ok or cap is None:
        return False, "No camera available", 503
    with _workspace_cap_lock:
        ret, frame = _workspace_cap.read() if _workspace_cap else (False, None)
    if not ret or frame is None:
        return False, "Could not read frame", 503
    frame = cv2.rotate(frame, cv2.ROTATE_180)
    try:
        from vision_ops import run_detection

        raw = run_detection(frame.copy())
    except Exception as e:
        return False, str(e)[:200], 500
    classes = sorted(
        c
        for c in {(d.get("class") or "").strip() for d in raw if (d.get("class") or "").strip()}
        if c.lower() not in WORKSPACE_SUSPICIOUS_CLASSES
    )
    try:
        os.makedirs(os.path.dirname(WORKSPACE_BASELINE_PATH), exist_ok=True)
        with open(WORKSPACE_BASELINE_PATH, "w", encoding="utf-8") as f:
            json.dump({"classes": classes}, f, indent=2)
    except Exception as e:
        return False, "Could not save baseline: " + str(e)[:150], 500
    return True, classes, 200


def gen_workspace_frames(overlay: bool = False, flip_video: bool = True):
    """Yield MJPEG frames from the global camera with optional YOLOv8-seg overlay."""
    import cv2

    global _workspace_frame_count
    while True:
        with _workspace_cap_lock:
            cap = _workspace_cap
            if cap is None or not cap.isOpened():
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                return
            ret, frame = cap.read()
        if not ret:
            break
        if flip_video:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        _workspace_frame_count += 1
        if _workspace_frame_count % 3 == 0:
            try:
                from vision_ops import (
                    get_workmat_quad,
                    map_detections_to_original,
                    rectify_frame,
                    run_detection,
                )

                h, w = frame.shape[:2]
                quad = get_workmat_quad(frame)
                if quad is not None:
                    rect = rectify_frame(frame, quad)
                    if rect is not None:
                        warped, H_inv = rect
                        detections = run_detection(warped)
                        detections = map_detections_to_original(detections, H_inv, h, w)
                    else:
                        detections = run_detection(frame.copy())
                else:
                    detections = run_detection(frame.copy())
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
                with _workspace_detection_lock:
                    _workspace_latest_detections[:] = detections
            except Exception:
                pass
        if overlay:
            detections = get_latest_detections()
            steps, current_index = get_procedure_state()
            focus_keyword = None
            if steps and 0 <= current_index < len(steps):
                focus_keyword = steps[current_index].get("focus_keyword")
            try:
                from vision_ops import draw_overlay

                draw_overlay(
                    frame,
                    detections,
                    current_step_index=current_index if focus_keyword else None,
                    focus_keyword=focus_keyword,
                )
            except Exception:
                pass
        _, jpeg = cv2.imencode(".jpg", frame)
        if jpeg is not None:
            chunk = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n"
            try:
                yield chunk
            except (GeneratorExit, BrokenPipeError, ConnectionResetError, OSError):
                break
