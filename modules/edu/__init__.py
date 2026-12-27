"""
Cyber-Lab EDU Teacher Module (Master Plan §§4-9 — Phase 5.1 & 5.2).

Designed as a clean, standalone-forkable package under modules/edu/:
  - storage     : compliant archive (original.jpg, graded_overlay.png, grading.json)
  - capture     : 4K document deskew & OCR / handwriting extraction
  - grading     : rubric-driven & AI-assisted pre-grading
  - review      : human-in-the-loop teacher review workflow (pending/approved/modified/rejected)
  - reporting   : class & student analytics + CSV, JSON, and PDF exports
  - integration : modular GradebookAdapter (Google Classroom, Canvas, PowerSchool, Skyward)
"""
from __future__ import annotations

__all__ = [
    "capture",
    "grading",
    "integration",
    "reporting",
    "review",
    "storage",
]
