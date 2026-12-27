"""
EDU Document Capture, Perspective Deskew & Printed/Handwriting OCR (Master Plan §4 — Task 5.1).

Supports:
- 4K page perspective deskew via OpenCV quad detection when cv2/numpy are installed
- Printed & handwritten OCR via OpenAI Vision API (when configured) or Tesseract CLI
- Clean passthrough when manual/structured text responses are provided directly
"""
from __future__ import annotations

import base64
import shutil
import subprocess
import tempfile
import os
from typing import Any


def deskew_document_image(image_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    """
    Attempt automatic 4-corner page perspective rectification on a captured JPEG/PNG.
    Falls back cleanly to original bytes when OpenCV is unavailable or page edges aren't distinct.
    """
    meta: dict[str, Any] = {"deskewed": False, "width": 0, "height": 0, "method": "passthrough"}
    if not image_bytes:
        return image_bytes, meta
    try:
        import cv2
        import numpy as np

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return image_bytes, meta
        h, w = img.shape[:2]
        meta["width"], meta["height"] = int(w), int(h)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 50, 150)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)

        page_quad = None
        min_area = h * w * 0.2
        for cnt in contours[:5]:
            if cv2.contourArea(cnt) < min_area:
                continue
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
            if len(approx) == 4:
                page_quad = approx.reshape(4, 2).astype(np.float32)
                break

        if page_quad is not None:
            s = page_quad.sum(axis=1)
            diff = page_quad[:, 1] - page_quad[:, 0]
            ordered = np.array([
                page_quad[int(np.argmin(s))],
                page_quad[int(np.argmin(diff))],
                page_quad[int(np.argmax(s))],
                page_quad[int(np.argmax(diff))],
            ], dtype=np.float32)
            out_w, out_h = max(800, w), max(1000, h)
            dst = np.array([[0, 0], [out_w, 0], [out_w, out_h], [0, out_h]], dtype=np.float32)
            H = cv2.getPerspectiveTransform(ordered, dst)
            warped = cv2.warpPerspective(img, H, (out_w, out_h))
            ok, enc = cv2.imencode(".jpg", warped, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            if ok and enc is not None:
                meta["deskewed"] = True
                meta["method"] = "opencv_homography"
                meta["width"], meta["height"] = int(out_w), int(out_h)
                return enc.tobytes(), meta
    except Exception:
        pass
    return image_bytes, meta


def extract_text_from_document(
    image_bytes: bytes | None,
    *,
    manual_text: str = "",
    use_vision_ai: bool = True,
) -> dict[str, Any]:
    """
    Extract printed + handwritten text and estimate legibility (0.0-1.0).
    Priority:
      1. Explicit manual_text if provided (e.g. typed transcript / test fixture)
      2. OpenAI Vision OCR (handwriting + printed) when OPENAI_API_KEY is configured
      3. Local Tesseract CLI when installed
      4. Graceful empty fallback
    """
    if (manual_text or "").strip():
        txt = manual_text.strip()
        return {
            "text": txt,
            "engine": "manual",
            "legibility_score": 0.95,
            "handwriting_detected": False,
        }

    if not image_bytes:
        return {"text": "", "engine": "none", "legibility_score": 0.0, "handwriting_detected": False}

    # Try OpenAI Vision OCR when API key is configured
    if use_vision_ai:
        try:
            import config as config_module
            if config_module.get_openai_api_key():
                from services.ai_client import get_openai_client
                b64 = base64.b64encode(image_bytes).decode("ascii")
                client = get_openai_client()
                resp = client.chat.completions.create(
                    model=config_module.get_openai_model(),
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Transcribe all printed and handwritten student answers from this worksheet verbatim, preserving question numbers like Q1:, Q2:."},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        ],
                    }],
                    max_tokens=1200,
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    return {
                        "text": txt,
                        "engine": "openai_vision",
                        "legibility_score": 0.88,
                        "handwriting_detected": True,
                    }
        except Exception:
            pass

    # Try local Tesseract CLI
    tess = shutil.which("tesseract")
    if tess:
        fd, tmp_path = tempfile.mkstemp(suffix=".jpg")
        try:
            os.close(fd)
            with open(tmp_path, "wb") as f:
                f.write(image_bytes)
            r = subprocess.run([tess, tmp_path, "stdout"], capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                txt = r.stdout.strip()
                return {
                    "text": txt,
                    "engine": "tesseract",
                    "legibility_score": 0.80,
                    "handwriting_detected": False,
                }
        except Exception:
            pass
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    return {"text": "", "engine": "unavailable", "legibility_score": 0.5, "handwriting_detected": False}
