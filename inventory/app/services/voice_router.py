"""
Voice Copilot Intent Router & State Service (Master Plan §3 — Task 3.4).

Handles "Computer, ..." wake-word commands from:
- Standalone voice-service (OpenWakeWord -> Whisper STT -> HTTP/Redis -> Piper TTS)
- Browser Web Speech API / Push-to-Talk in the Workspace tab
- Automated CLI/API requests

Supports hybrid, voice-only, and text-only modes; publishes responses to Redis
channel 'cyberlab:voice:responses' when REDIS_URL is configured.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any

import config as config_module

_voice_lock = threading.Lock()
_voice_history: list[dict[str, Any]] = []
MAX_VOICE_HISTORY = 50

DEFAULT_VOICE_CONFIG = {
    "wake_word": "computer",
    "mode": "hybrid",  # hybrid | text | voice
    "tts_enabled": True,
    "stt_model": "base.en",
    "tts_voice": "en_US-lessac-medium",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _voice_config_path() -> str:
    return os.path.join(config_module.ARTIFACTS_DIR, "voice_settings.json")


def get_voice_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_VOICE_CONFIG)
    path = _voice_config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save_voice_config(updates: dict[str, Any]) -> dict[str, Any]:
    with _voice_lock:
        cfg = get_voice_config()
        if "wake_word" in updates and str(updates["wake_word"]).strip():
            cfg["wake_word"] = re.sub(r"[^a-zA-Z0-9\s]", "", str(updates["wake_word"]).strip()).lower()[:32] or "computer"
        if "mode" in updates and updates["mode"] in ("hybrid", "text", "voice"):
            cfg["mode"] = updates["mode"]
        if "tts_enabled" in updates and updates["tts_enabled"] is not None:
            cfg["tts_enabled"] = bool(updates["tts_enabled"])
        if "stt_model" in updates and str(updates["stt_model"]).strip():
            cfg["stt_model"] = str(updates["stt_model"]).strip()[:40]
        if "tts_voice" in updates and str(updates["tts_voice"]).strip():
            cfg["tts_voice"] = str(updates["tts_voice"]).strip()[:60]
        path = _voice_config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, path)
        return cfg


def strip_wake_word(transcript: str, wake_word: str | None = None) -> tuple[bool, str]:
    """Strip leading wake word (e.g. 'Computer, ...') and return (matched, command_text)."""
    ww = (wake_word or get_voice_config().get("wake_word") or "computer").strip().lower()
    raw = (transcript or "").strip()
    if not raw:
        return False, ""
    pattern = rf"^(?:hey\s+|ok\s+)?{re.escape(ww)}[\s,:\-!]*(.*)$"
    m = re.match(pattern, raw, re.IGNORECASE)
    if m:
        return True, (m.group(1) or "").strip()
    return False, raw


def _publish_voice_response(entry: dict[str, Any]) -> None:
    url = (os.environ.get("REDIS_URL") or "").strip()
    if not url:
        return
    try:
        import redis as redis_lib
        client = redis_lib.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.publish("cyberlab:voice:responses", json.dumps(entry, ensure_ascii=False))
    except Exception:
        pass


def get_voice_history(limit: int = 20) -> list[dict[str, Any]]:
    with _voice_lock:
        return list(_voice_history[-max(1, min(limit, MAX_VOICE_HISTORY)):])[::-1]


def get_voice_status() -> dict[str, Any]:
    from services import fleet_store
    cfg = get_voice_config()
    return {
        "config": cfg,
        "redis": fleet_store.check_redis_status(),
        "history_count": len(_voice_history),
        "supported_intents": [
            "vision_describe",
            "procedure_next",
            "procedure_prev",
            "procedure_status",
            "inventory_search",
            "projection_control",
            "hardware_ports",
            "fleet_status",
            "ota_status",
            "edu_summary",
            "ai_fallback",
        ],
    }


def route_voice_command(
    transcript: str,
    *,
    require_wake_word: bool = False,
    source: str = "web",
    conn=None,
) -> dict[str, Any]:
    """
    Parse a spoken or typed command, execute the matching Cyber-Lab module intent,
    record history, publish to Redis if configured, and return structured response.
    """
    from services import fleet_store, ota_service, projection_service, workspace_state as ws
    import flash_ops

    cfg = get_voice_config()
    matched_ww, command = strip_wake_word(transcript, cfg["wake_word"])
    if require_wake_word and not matched_ww:
        return {
            "ok": True,
            "ignored": True,
            "wake_word_matched": False,
            "intent": "ignored",
            "command": command,
            "spoken_reply": "",
            "data": {},
            "mode": cfg["mode"],
        }

    low = command.lower().strip()
    intent = "ai_fallback"
    reply = ""
    data: dict[str, Any] = {}

    # 1. Vision: what is on the bench?
    if any(p in low for p in ("what do you see", "what components", "on the bench", "on the desk", "on the mat", "see on")):
        intent = "vision_describe"
        dets = ws.get_latest_detections()
        data["detections"] = dets
        if not dets:
            reply = "I don't see any detected objects on the workspace right now."
        else:
            parts = []
            for d in dets[:6]:
                cls = d.get("class", "object")
                matches = d.get("inventory_matches") or []
                if matches:
                    parts.append(f"{cls} matching {matches[0]['name']}")
                else:
                    parts.append(cls)
            reply = f"I see {len(dets)} object{'s' if len(dets) != 1 else ''} on the bench: {', '.join(parts)}."

    # 2. Procedure navigation
    elif any(p in low for p in ("next step", "advance step", "step forward")):
        intent = "procedure_next"
        steps, idx = ws.get_procedure_state()
        if not steps:
            reply = "There is no active procedure loaded."
        elif idx + 1 >= len(steps):
            ws.set_current_step_index(idx, mark_completed=True)
            reply = f"You are already on the final step, step {len(steps)}: {steps[-1]['text']}"
            data = {"current_index": idx, "total": len(steps), "step": steps[-1]}
        else:
            new_idx = ws.set_current_step_index(idx + 1, mark_completed=True)
            reply = f"Step {new_idx + 1} of {len(steps)}: {steps[new_idx]['text']}"
            data = {"current_index": new_idx, "total": len(steps), "step": steps[new_idx]}

    elif any(p in low for p in ("previous step", "prev step", "go back", "step back")):
        intent = "procedure_prev"
        steps, idx = ws.get_procedure_state()
        if not steps:
            reply = "There is no active procedure loaded."
        else:
            new_idx = ws.set_current_step_index(max(0, idx - 1))
            reply = f"Back to step {new_idx + 1} of {len(steps)}: {steps[new_idx]['text']}"
            data = {"current_index": new_idx, "total": len(steps), "step": steps[new_idx]}

    elif any(p in low for p in ("repeat step", "current step", "what step")):
        intent = "procedure_status"
        steps, idx = ws.get_procedure_state()
        if not steps:
            reply = "There is no active procedure loaded."
        else:
            reply = f"Current step, {idx + 1} of {len(steps)}: {steps[idx]['text']}"
            data = {"current_index": idx, "total": len(steps), "step": steps[idx]}

    # 3. Projection control & desk highlighting
    elif low.startswith("highlight ") or "projection" in low:
        intent = "projection_control"
        if "off" in low or "disable" in low or "clear highlight" in low:
            cal = projection_service.update_projection_options(
                enabled=False if "projection" in low else None,
                highlight_keyword="" if "clear" in low else None,
            )
            reply = "Projection highlight cleared." if "clear" in low else "Projection overlay disabled."
            data = {"calibration": cal}
        elif "on" in low or "enable" in low:
            cal = projection_service.update_projection_options(enabled=True)
            reply = "Projection overlay enabled."
            data = {"calibration": cal}
        else:
            m = re.search(r"highlight\s+(?:the\s+)?(.+)", low)
            kw = (m.group(1).strip().rstrip(".!?") if m else "").strip()
            cal = projection_service.update_projection_options(enabled=True, highlight_keyword=kw)
            reply = f"Highlighting {kw} on the workspace projection." if kw else "Projection overlay ready."
            data = {"highlight_keyword": kw, "calibration": cal}

    # 4. Inventory lookup
    elif any(p in low for p in ("find ", "do i have", "where is", "inventory ", "how many ")):
        intent = "inventory_search"
        m = re.search(r"(?:find|do i have(?: any| a| an)?|where is(?: the| my)?|how many|inventory)\s+(.+)", low)
        query = (m.group(1).strip().rstrip("?.!") if m else low).strip()
        owned = False
        if conn is None:
            from services.db import open_db_connection
            conn = open_db_connection()
            owned = conn is not None
        matches = []
        if conn is not None and query:
            try:
                pat = f"%{query}%"
                rows = conn.execute(
                    "SELECT id, name, category, quantity, location FROM items WHERE name LIKE ? OR part_number LIKE ? OR notes LIKE ? OR category LIKE ? LIMIT 5",
                    [pat, pat, pat, pat],
                ).fetchall()
                matches = [dict(r) for r in rows]
            finally:
                if owned:
                    try:
                        conn.close()
                    except Exception:
                        pass
        data = {"query": query, "matches": matches}
        if matches:
            top = matches[0]
            loc = f" in {top['location']}" if top.get("location") else ""
            qty = f" (qty {top['quantity']})" if top.get("quantity") is not None else ""
            reply = f"Found {len(matches)} match{'es' if len(matches) != 1 else ''}: {top['name']}{qty}{loc}."
        else:
            reply = f"I could not find '{query}' in your hardware inventory."

    # 5. Hardware serial ports / flash readiness
    elif any(p in low for p in ("list ports", "serial ports", "connected board", "connected device", "flash this board", "inspect board")):
        intent = "hardware_ports"
        ports = flash_ops.list_serial_ports()
        data = {"ports": ports}
        if not ports:
            reply = "No USB serial boards are currently detected. Connect a board via USB and try again."
        else:
            port_names = ", ".join(p.get("port", "") for p in ports[:3])
            reply = f"Detected {len(ports)} serial port{'s' if len(ports) != 1 else ''}: {port_names}. Open the Flash tab or run Inspect to verify the chip."

    # 6. OTA channels
    elif "ota" in low or "release channel" in low or "stable firmware" in low:
        intent = "ota_status"
        ch = ota_service.list_channels()
        stable = ch.get("channels", {}).get("stable") or {}
        beta = ch.get("channels", {}).get("beta") or {}
        data = ch
        reply = f"OTA channels have {len(stable)} stable and {len(beta)} beta release{'s' if len(beta) != 1 else ''} staged."

    # 7. EDU Teacher Grading & Test Summary (Master Plan §3)
    elif any(p in low for p in ("grade this assignment", "summarize this test", "edu status", "pending grades", "pending reviews", "assignment summary")):
        intent = "edu_summary"
        import sys
        if config_module.REPO_ROOT not in sys.path:
            sys.path.insert(0, config_module.REPO_ROOT)
        from modules.edu import reporting as edu_reporting, storage as edu_storage
        assignments = edu_storage.list_assignments()
        pending_total = sum(int(a.get("pending_review_count") or 0) for a in assignments)
        latest_analytics = edu_reporting.compute_assignment_analytics(assignments[0]["id"]) if assignments else None
        data = {"assignment_count": len(assignments), "pending_reviews": pending_total, "latest_analytics": latest_analytics}
        if not assignments:
            reply = "No EDU assignments are created yet. Open the EDU Grading tab to create an assignment and scan submissions."
        elif latest_analytics:
            reply = (
                f"Latest assignment '{latest_analytics['title']}' has {latest_analytics['submission_count']} submissions "
                f"averaging {latest_analytics['class_average_pct']} percent, with {pending_total} total submissions pending teacher review."
            )
        else:
            reply = f"You have {len(assignments)} EDU assignments with {pending_total} submissions awaiting review."

    # 8. Fleet status
    elif "fleet" in low or "system status" in low or "health" in low:
        intent = "fleet_status"
        st = fleet_store.get_fleet_status()
        data = st
        counts = st.get("counts") or {}
        reply = (
            f"Fleet database is online using {st.get('backend')} with "
            f"{counts.get('devices', 0)} devices, {counts.get('flash_history', 0)} flash records, "
            f"and {counts.get('hardware_snapshots', 0)} hardware snapshots."
        )

    # 8. General fallback (OpenAI when configured, else helpful offline response)
    else:
        intent = "ai_fallback"
        if config_module.get_openai_api_key() and command:
            try:
                from services.ai_client import get_openai_client
                client = get_openai_client()
                resp = client.chat.completions.create(
                    model=config_module.get_openai_model(),
                    messages=[
                        {"role": "system", "content": "You are Cyber-Lab's concise voice copilot. Reply in 1-2 spoken sentences."},
                        {"role": "user", "content": command},
                    ],
                    max_tokens=150,
                )
                reply = (resp.choices[0].message.content or "").strip()
            except Exception as e:
                reply = f"Voice AI lookup failed: {str(e)[:120]}"
        else:
            reply = (
                "I heard: " + (command or transcript) + ". "
                "Try asking what components I see, next step, find a part in inventory, highlight an object, list ports, or fleet status."
            )

    entry = {
        "ok": True,
        "ignored": False,
        "wake_word_matched": matched_ww,
        "transcript": transcript,
        "command": command,
        "intent": intent,
        "spoken_reply": reply,
        "data": data,
        "mode": cfg["mode"],
        "tts_enabled": bool(cfg.get("tts_enabled")) and cfg["mode"] != "text",
        "source": source,
        "timestamp": _utc_now(),
    }
    with _voice_lock:
        _voice_history.append(entry)
        if len(_voice_history) > MAX_VOICE_HISTORY:
            _voice_history.pop(0)
    _publish_voice_response(entry)
    return entry
