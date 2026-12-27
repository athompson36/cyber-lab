FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    alsa-utils ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY voice_daemon.py .

ENV CYBERLAB_API_URL=http://web:5050
ENV REDIS_URL=redis://redis:6379/0
ENV VOICE_WAKE_WORD=computer
ENV WHISPER_MODEL=base.en

CMD ["python", "voice_daemon.py"]
