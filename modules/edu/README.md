# Cyber-Lab EDU Teacher Module (`modules/edu/`)

Modular teacher-productivity document capture, AI pre-grading, human verification, analytics, and gradebook integration stack (see [docs/FS-Tech_Cyber-Lab_Master_Plan.md](../../docs/FS-Tech_Cyber-Lab_Master_Plan.md) §§4–9).

## Package Layout

```
modules/edu/
├── storage.py      # Archival store: original.jpg, graded_overlay.png, grading.json
├── capture.py      # 4K page capture, quad perspective deskew, printed & handwriting OCR
├── grading.py      # Deterministic rubric + OpenAI Vision/text pre-grading
├── review.py       # Teacher verification state machine (pending | approved | modified | rejected)
├── reporting.py    # Class & student analytics + CSV, JSON, and PDF reports
└── integration.py  # GradebookAdapter base class + Google Classroom, Canvas, PowerSchool, Skyward
```

## Compliance & Teacher Safeguards

1. Every graded submission preserves `original.jpg`, `graded_overlay.png`, and `grading.json` under `artifacts/edu/assignments/<assignment_id>/submissions/<submission_id>/`.
2. Grades **never** push automatically to any external gradebook — every push requires both teacher review (`approved` or `modified`) and explicit `confirmed=true`.
