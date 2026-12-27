# Systematic Development Plan — Cyber-Lab

**Purpose:** Achieve [FEATURE_ROADMAP.md](FEATURE_ROADMAP.md) and [docs/FS-Tech_Cyber-Lab_Master_Plan.md](docs/FS-Tech_Cyber-Lab_Master_Plan.md) in ordered phases. Stay on task via [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) and the lab MCP server.  
**Last updated:** 2026-12-27

---

## Completed Foundation (Historical Phases 0–4)

| Phase | Goal | Roadmap IDs | Status |
|-------|------|-------------|--------|
| **Foundations 0** | Repo hygiene, README, `.gitignore`, MIT license, no secrets | G2, G3, G4, G5 | ✅ Done |
| **Foundations 1** | Lab structure, `t_beam_1w` contract, `shared/`, `artifacts/`, MeshCore configs | L1, L2, L3, L10, L12, T8–T10 | ✅ Done |
| **Foundations 2** | Meshtastic T-Beam 1W build, runtime test (M11), `flash.sh`, `platformio-lab` | M1–M11, L5 | ✅ Done |
| **Foundations 3** | Orchestrator (`lab-build.sh`), scripts, toolchain detection, `esp-idf-lab` | L6, L9, L13, L14 | ✅ Done |
| **Foundations 4** | GitHub Actions CI (`build-tbeam1w.yml`, `ci.yml`), `CHANGELOG.md`, PWA, Cyberdeck CLI, Workspace AI MVP | G8–G11, L15, L17 MVP, §16 | ✅ Done |

---

## Roadmap Phase 0: Stabilization, Security & Hygiene (P0) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 0.1 | Update Git remote to `athompson36/cyber-lab`, cherry-pick `AGENTS.md`, untrack `mcp-server/node_modules/` | ✅ |
| 0.2 | Extract dirty MeshCore & Meshtastic submodule edits into tracked overlay patches & idempotent apply scripts | ✅ |
| 0.3 | Fix `deploy-cyber-lab-to-fs-dev.sh` `rsync --delete` excludes (preserve `artifacts/`, `inventory.db`, `design_context/`) | ✅ |
| 0.4 | Fix `inventory/app/Dockerfile` missing `datasheet_ops.py`, `BUILD_CONFIG` env `t-beam-1w`, `lab-build.sh` error handling, `flash.sh` QIO/DIO & Linux ports, `flash_ops.py` `esp32c6`, `mcp-server` boolean `rebuild`, `install_wizard.py` port `5050` | ✅ |
| 0.5 | Harden LAN security: API key exfil guard, Docker lab-container allowlist, path traversal checks, SSRF/streaming cap, JS `safeUrl`/escaping, optional `CYBER_LAB_API_TOKEN`, 64 MB upload limit | ✅ |
| 0.6 | Fix Workspace blocking Vision API thread, rotated quad corner ordering, AI serial-probe resets, SQLite leaks, `DELETE /api/projects/<id>`, `serial.log` rotation | ✅ |
| 0.7 | Reconcile `registry/` (`t_beam_1w`, `meshcore`, `ht_mesh_pocket_10000`), missing `DEVICE_CONTEXT.md` files, CI submodules + `ci.yml`, and baseline `tests/` suite | ✅ |

---

## Roadmap Phase 1: Modular Architecture, Persistence & Testing (P1) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 1.1 | Split `inventory/app/app.py` into Flask Blueprints (`create_app()` factory + request-scoped DB) | ✅ |
| 1.2 | Replace Werkzeug dev server with Gunicorn/WSGI in `inventory/app/Dockerfile` (`gunicorn.conf.py`) | ✅ |
| 1.3 | Resolve YAML ↔ SQLite split-brain persistence via single `services/inventory_store.py` write path | ✅ |
| 1.4 | Stream containerized build jobs asynchronously (SSE) from the Web UI via `services/build_jobs.py` | ✅ |
| 1.5 | Split `inventory/app/static/js/app.js` into 11 ES modules and modularize `style.css` into 4 partials | ✅ |
| 1.6 | Expand automated `tests/` coverage (Blueprints, store, SSE builds, `cyberdeck_cli`, wizards) and consolidate `pyproject.toml` | ✅ |

---

## Roadmap Phase 2: Production `fs-dev` Fleet & Multi-Device Core (P1–P2) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 2.1 | Dynamic USB passthrough on `fs-dev` (`scripts/generate-fs-dev-override.sh`, `docker/udev/99-cyber-lab.rules`) + `dfu-util`/`openocd` | ✅ |
| 2.2 | Add PostgreSQL 16 + Redis 7 to `docker/cyber-lab-compose.yml` + dual-backend `services/fleet_store.py` (`cyberdeck_schema.sql`) | ✅ |
| 2.3 | Unify `devices/`, `registry/` (20 devices, 5 firmware JSONs), `FLASH_DEVICES`, and validation via `services/registry_service.py` | ✅ |
| 2.4 | Hardware Inspector API/UI (`POST /api/fleet/inspect`, `flash_ops.inspect_connected_device`) + auto-recorded `flash_history` & `hardware_snapshots` | ✅ |
| 2.5 | Create `ota/` staging channels (L11 — `services/ota_service.py`, `routes/ota.py`) and automated upstream tracker (`scripts/check-meshcore-upstream.py`, MC1–MC7) | ✅ |

---

## Roadmap Phase 3: Workspace AI v2, Voice Copilot & Projection (P2) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 3.1 | Dedicated async `VisionBroadcaster` frame hub + pre-baked `yolov8n-seg.pt` (`Dockerfile`) + persisted camera rotation/FPS/model settings | ✅ |
| 3.2 | Visual inventory matching (`bbox_norm` + SQLite scoring), clickable overlay hotspots, and persisted step-by-step procedures (`workspace_procedures.json`) | ✅ |
| 3.3 | Custom local YOLOv8-seg workflow (`models/vision/lab_classes.yaml`, `scripts/train-lab-yolo.py`, dynamic model selector in Workspace UI & `vision_ops.py`) | ✅ |
| 3.4 | `voice-service` (`services/voice-service/` + Compose `voice` profile) + `"Computer"` wake-word intent router (`services/voice_router.py`, `routes/voice.py`, Workspace PTT bar) | ✅ |
| 3.5 | Pure-Python 3×3 camera-to-projector homography solver (`services/projection_service.py`), `/projection` fullscreen desk overlay & interactive 4-corner calibrator (L17 Phase 2) | ✅ |

---

## Roadmap Phase 4: PCB & 3D Design Stack (P2–P3) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 4.1 | Part dimensions (`length_mm`/`width_mm`/`height_mm`/`footprint`/`mounting`) in `controllers.yaml`/`sbcs.yaml` + `design_context/` injection into AI `DESIGN:` (`placements`, `enclosure_params`, `pcb_outline`) | ✅ |
| 4.2 | Three.js interactive primitive 3D assembly & enclosure mockup viewer (walls, lid, cutouts, standoffs, green PCB, BOM parts, Wireframe/Lid/Explode/Reset controls) | ✅ |
| 4.3 | Pure-Python + containerized (`Dockerfile.cad-lab`, `Dockerfile.kicad-lab`) OpenSCAD/STL/3MF/OBJ/STEP and KiCad/Netlist/RS-274X Gerber exporters (`services/cad_exporter.py`) | ✅ |
| 4.4 | Maker-site links, masked account credentials, & upload packaging workflow for JLCPCB, PCBWay, OSHPark, Printables, Thingiverse, Thangs (`services/maker_sites.py`) | ✅ |

---

## Roadmap Phase 5: EDU Teacher Module, Specialized Toolchains & Native Clients (P3–P4) — ✅ DONE (2026-12-27)

| # | Task | Status |
|---|------|--------|
| 5.1 | Modular `modules/edu/` (`capture`, `grading`, `review`, `storage`): 4K document deskew, OCR/handwriting, rubric pre-grading, teacher review workflow (`pending`/`approved`/`modified`/`rejected`), compliant archive (`original.jpg`, `graded_overlay.png`, `grading.json`), and EDU Grading UI tab | ✅ |
| 5.2 | EDU assignment/student analytics + CSV/JSON/PDF exports (`modules/edu/reporting.py`) + `GradebookAdapter` (`modules/edu/integration.py`: Google Classroom, Canvas, PowerSchool, Skyward with mandatory manual confirmation) | ✅ |
| 5.3 | Add `rust-embedded-lab` (L7 — `Dockerfile.rust-embedded-lab`) and `rf-lab` (L8 — `Dockerfile.rf-lab`) containers + extended `detect-toolchain.sh` (`platformio`/`idf`/`cargo`/`fbt`/`rf`) & `lab-build.sh` Cargo path | ✅ |
| 5.4 | Versioned `/api/v1` + OpenAPI 3.1 contract (`routes/api_v1.py`) + native iOS/watchOS Swift Package SDK (`clients/ios-watchos/` — `CyberLabKit`, L16) | ✅ |

---

## Dependency Graph

```
Phase 0 (Done) ──► Phase 1 ──► Phase 2 ──┬──► Phase 3 ──┐
                                         └──► Phase 4 ──┴──► Phase 5
```

---

## How to Use This Plan

1. **Current focus:** See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for current phase and next actions.
2. **Track progress:** Mark tasks ✅ as completed and keep [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) in sync.
3. **Verify before advancing:** Run `python -m unittest discover -s tests -v` (or `pytest`) and `cd mcp-server && npx tsc --noEmit`.
