# FS-Tech Cyber-Lab -- Vision + Voice + EDU Expansion Plan

## Overview

Today's planning session defined the evolution of Cyber-Lab into a
unified AI-powered engineering and teacher-assist platform running on
fs-dev.

Cyber-Lab will function as:

-   Embedded firmware management system
-   Hardware lifecycle tracker
-   AI vision-enabled lab assistant
-   Voice-interactive workspace copilot
-   Teacher-grade document scanning and grading system
-   Future projection-based augmented workspace

All components are modular and designed for future product separation.

------------------------------------------------------------------------

# 1. Core Migration to fs-dev (Dockerized)

## Goals

-   Run full Cyber-Lab stack on fs-dev
-   USB passthrough for flashing devices
-   4K webcam access
-   Web-based control interface
-   Postgres-backed data layer

## Services

-   cyberlab-api (FastAPI backend)
-   cyberlab-ui (Web frontend)
-   postgres (database)
-   redis (event messaging)
-   vision-service
-   voice-service
-   flash-service
-   edu-module

## USB Integration

Support: - esptool - platformio - dfu-util - openocd - pyserial

Devices plug directly into fs-dev.

------------------------------------------------------------------------

# 2. Vision System (Workspace AI)

## Capabilities

-   Live 4K camera feed
-   Object detection (YOLOv8)
-   Inventory-aware recognition
-   Project-aware context
-   Overlay rendering (bounding boxes, instructions)

## Future

-   Projection-mapped overlay onto desk
-   Pin highlighting
-   PCB trace projection
-   Real-world augmented workspace

------------------------------------------------------------------------

# 3. Voice Interaction System

## Trigger Phrase

"Computer"

## Pipeline

Wake Word → STT (Whisper) → Intent Engine → System Modules → Text or
Voice Response (Coqui/Piper TTS)

## Example Commands

-   "Computer, what components do you see?"
-   "Computer, flash this board."
-   "Computer, grade this assignment."
-   "Computer, summarize this test."

Supports text-only, voice-only, or hybrid mode.

------------------------------------------------------------------------

# 4. EDU Module (Teacher Edition)

This module is designed for teacher productivity, not student tutoring.

## Core Features

-   High-resolution 4K document capture
-   Perspective correction
-   Printed OCR
-   Handwriting recognition
-   AI-assisted pre-grading
-   Human verification workflow
-   Annotated overlay storage
-   Structured analytics

------------------------------------------------------------------------

# 5. Image Archival Structure

Each submission stores:

original.jpg\
graded_overlay.png\
grading.json

All preserved for review and compliance.

------------------------------------------------------------------------

# 6. Review Workflow

Status states:

-   pending
-   approved
-   modified
-   rejected

Teacher confirms or edits all grades before finalization.

------------------------------------------------------------------------

# 7. Reporting & Analytics

## Per Assignment

-   Class average
-   Most missed questions
-   Error trends

## Per Student

-   Performance trends
-   Subject strengths/weaknesses
-   Legibility insights

Export formats:

-   PDF
-   CSV
-   JSON

------------------------------------------------------------------------

# 8. Gradebook API Integration (Future)

Modular adapter system:

class GradebookAdapter: authenticate() push_grade() sync_assignment()

Supports integration with: - Google Classroom - PowerSchool - Canvas -
Skyward

Manual confirmation required before grade push.

------------------------------------------------------------------------

# 9. Modular Architecture

cyber-lab/ ├── core/ │ ├── vision/ │ ├── voice/ │ ├── overlay/ │ ├──
flash/ │ └── api/ │ ├── modules/ │ └── edu/ │ ├── capture/ │ ├──
grading/ │ ├── review/ │ ├── reporting/ │ ├── integration/ │ └──
storage/

EDU module can be forked into standalone product later.

------------------------------------------------------------------------

# 10. Long-Term Vision

Cyber-Lab becomes:

-   AI engineering copilot
-   Firmware fleet manager
-   Hardware lifecycle tracker
-   Augmented physical workspace
-   Teacher productivity platform

All running locally on fs-dev.

------------------------------------------------------------------------

# Next Steps

1.  **Migration and rename:** See [CYBER-LAB_MIGRATION_AND_RENAME_PLAN.md](CYBER-LAB_MIGRATION_AND_RENAME_PLAN.md) for the systematic plan to (a) migrate the full stack to a single cyber-lab Docker container on fs-dev (192.168.4.100) with USB and webcam, and (b) rename the project and repo from esp32 to cyber-lab.
2.  Finalize Docker architecture (single compose on fs-dev).
3.  Implement vision MVP
4.  Add wake-word + voice MVP
5.  Build EDU capture + grading MVP
6.  Integrate review dashboard
7.  Add projection mapping (future phase)

------------------------------------------------------------------------

End of planning summary.
