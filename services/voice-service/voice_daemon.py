#!/usr/bin/env python3
"""
Cyber-Lab Voice Copilot Daemon (Master Plan §3 — Task 3.4).

Pipeline:
  1. Wake Word ("Computer") via openwakeword (or Redis text channel 'cyberlab:voice:commands')
  2. Speech-to-Text via faster-whisper (local CPU/CUDA)
  3. Intent dispatch to Cyber-Lab Web API (POST /api/voice/command)
  4. Text-to-Speech via Piper CLI (when TTS enabled and audio output available)

Runs cleanly in headless/Redis-bridge mode when no microphone or Piper binary is attached,
so the container stays healthy on fs-dev and responds to Redis/API triggers immediately.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request

CYBERLAB_API_URL = os.environ.get("CYBERLAB_API_URL", "http://web:5050").rstrip("/")
CYBERLAB_API_TOKEN = os.environ.get("CYBER_LAB_API_TOKEN", "").strip()
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0").strip()
WAKE_WORD = os.environ.get("VOICE_WAKE_WORD", "computer").strip().lower()
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "base.en").strip()
PIPER_MODEL = os.environ.get("PIPER_MODEL", "/models/en_US-lessac-medium.onnx").strip()
AUDIO_ENABLED = os.environ.get("VOICE_AUDIO_ENABLED", "0") == "1"


def dispatch_to_api(transcript: str, require_wake_word: bool = True, source: str = "voice-service") -> dict:
    payload = json.dumps({
        "transcript": transcript,
        "require_wake_word": require_wake_word,
        "source": source,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if CYBERLAB_API_TOKEN:
        headers["Authorization"] = f"Bearer {CYBERLAB_API_TOKEN}"
    req = urllib.request.Request(f"{CYBERLAB_API_URL}/api/voice/command", data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def speak_with_piper(text: str) -> bool:
    """Synthesize speech locally using Piper CLI + aplay when installed and audio is enabled."""
    if not text or not AUDIO_ENABLED:
        return False
    piper_bin = shutil.which("piper")
    aplay_bin = shutil.which("aplay")
    if not piper_bin or not aplay_bin or not os.path.isfile(PIPER_MODEL):
        return False
    try:
        p1 = subprocess.Popen([piper_bin, "--model", PIPER_MODEL, "--output-raw"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p2 = subprocess.Popen([aplay_bin, "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"], stdin=p1.stdout)
        assert p1.stdin is not None
        p1.stdin.write(text.encode("utf-8"))
        p1.stdin.close()
        if p1.stdout is not None:
            p1.stdout.close()
        p2.wait(timeout=20)
        p1.wait(timeout=5)
        return p2.returncode == 0
    except Exception as e:
        print(f"[voice-service] Piper TTS error: {e}", flush=True)
        return False


def transcribe_audio_file(wav_path: str) -> str:
    """Transcribe a WAV file using faster-whisper when installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(wav_path, language="en")
    return " ".join(s.text.strip() for s in segments).strip()


def run_redis_bridge() -> None:
    """Subscribe to 'cyberlab:voice:commands' (text or wav_path) and dispatch through intent router."""
    import redis

    print(f"[voice-service] Connecting to Redis at {REDIS_URL} (wake_word='{WAKE_WORD}')...", flush=True)
    while True:
        try:
            r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
            pubsub = r.pubsub()
            pubsub.subscribe("cyberlab:voice:commands")
            print("[voice-service] Listening on Redis channel 'cyberlab:voice:commands'.", flush=True)
            for msg in pubsub.listen():
                if msg.get("type") != "message":
                    continue
                raw = msg.get("data") or ""
                try:
                    data = json.loads(raw) if raw.startswith("{") else {"transcript": raw}
                except json.JSONDecodeError:
                    data = {"transcript": raw}
                transcript = (data.get("transcript") or "").strip()
                if not transcript and data.get("wav_path") and os.path.isfile(data["wav_path"]):
                    transcript = transcribe_audio_file(data["wav_path"])
                if not transcript:
                    continue
                result = dispatch_to_api(
                    transcript,
                    require_wake_word=bool(data.get("require_wake_word", True)),
                    source=str(data.get("source") or "voice-redis"),
                )
                spoken = (result.get("spoken_reply") or "").strip()
                if spoken and result.get("tts_enabled"):
                    speak_with_piper(spoken)
                print(f"[voice-service] intent={result.get('intent')} reply={spoken[:100]}", flush=True)
        except Exception as e:
            print(f"[voice-service] Redis loop error: {e}; retrying in 5s...", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    run_redis_bridge()
