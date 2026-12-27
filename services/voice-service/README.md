# Cyber-Lab Voice Copilot Service (`voice-service`)

Implements the Master Plan §3 pipeline:

```
Wake Word ("Computer") → Whisper STT (faster-whisper) → Cyber-Lab Intent Router (/api/voice/command) → Piper TTS / Redis
```

## Starting on `fs-dev`

`voice-service` uses a Docker Compose profile (`voice`) so standard deploys stay lightweight until you enable it:

```bash
docker compose -f docker/cyber-lab-compose.yml -f docker/cyber-lab-fs-dev.override.yml --profile voice up -d --build
```

## Browser Push-to-Talk & Hybrid Mode

Even without running the `voice-service` container, the **Workspace** tab provides a built-in **Voice Copilot** bar (supporting browser Web Speech API microphone input or typed `"Computer, ..."` commands) routed through `POST /api/voice/command`.
