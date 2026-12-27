"""Gunicorn production WSGI configuration for Cyber-Lab web app.

Uses 1 worker process with multiple threads (gthread) intentionally:
hardware singletons (OpenCV webcam capture, pyserial monitor, chunked backup progress,
and SSE build-job streams) require shared in-process state and exclusive device handles.
"""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '5050')}"
worker_class = "gthread"
workers = 1
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "300"))
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
