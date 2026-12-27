"""Shared OpenAI client, SSE encoding, and AI device-context block helpers."""
from __future__ import annotations

import json

from config import get_openai_api_key, get_openai_base_url
from debug_ops import get_debug_context


def get_openai_client():
    """Build OpenAI client from config (key, optional base_url)."""
    import openai

    key = get_openai_api_key()
    base_url = get_openai_base_url()
    if base_url:
        return openai.OpenAI(api_key=key, base_url=base_url)
    return openai.OpenAI(api_key=key)


def sse_event(data: dict) -> str:
    """Encode a dict as a single SSE data event."""
    return "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"


def device_context_block_for_ai() -> str:
    """Build a compact device context block (logs + live status) for injection into AI prompts.
    Uses probe_chip=False so AI chat never disrupts or resets connected boards."""
    try:
        ctx = get_debug_context(probe_chip=False)
        parts = []
        if ctx.get("serial_active"):
            parts.append("Live status: serial active on " + (ctx.get("serial_port") or ""))
        else:
            parts.append("Live status: serial inactive")
        parts.extend([
            "Ports: " + ctx.get("ports_summary", "unknown"),
            "esptool: " + ("ok" if ctx.get("esptool_ok") else "missing/failed"),
        ])
        if ctx.get("serial_tail"):
            parts.append("Live device log (last 80 lines):\n" + (ctx["serial_tail"][-2500:] or ""))
        if ctx.get("historical_log"):
            parts.append("Historical device log:\n" + (ctx["historical_log"][-3000:] or ""))
        if ctx.get("health_problems"):
            parts.append("Problems: " + ", ".join(ctx["health_problems"]))
        return "\n\n".join(parts)
    except Exception:
        return ""
