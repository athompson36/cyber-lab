# Project Context — Single Source of Truth

**Role:** Keep development straight and on task. Read this first (and use the lab MCP server) when resuming work or when an assistant needs to align with the roadmap.

---

## 1. What This Repo Is

- **Cyber-Lab** (`https://github.com/athompson36/cyber-lab`) — Unified embedded firmware lab, hardware inventory & lifecycle platform, and Workspace AI bench assistant.
- **Primary production:** Runs containerized on **`fs-dev` (`192.168.4.100:5050`)** via `./scripts/deploy-cyber-lab-to-fs-dev.sh`. Local macOS execution is supported for development and host USB flashing.
- **Non-negotiable contract:** Strict per-device layout under `devices/`, containerized firmware builds (`platformio-lab`, `esp-idf-lab`), overlay-only upstream customization, immutable firmware artifacts ([CONTEXT.md](CONTEXT.md)).

---

## 2. Current Phase

**Completed:** **All Roadmap Phases 0–5 Complete** (2026-12-27)  
**Active / Next:** **Production `fs-dev` Rollout, Hardware Field Validation & Custom Training**

**Next operational actions:**

1. Deploy full stack to `fs-dev` (`./scripts/deploy-cyber-lab-to-fs-dev.sh andrew@192.168.4.100`) and optionally enable voice (`--profile voice`).
2. Run hardware-in-the-loop verification: USB Hardware Inspector snapshot, projector 4-corner homography calibration at `/projection`, and optional custom YOLOv8-seg bench model training (`scripts/train-lab-yolo.py`).
3. Build optional isolated containers on `fs-dev` as needed (`cad-lab`, `kicad-lab`, `rust-embedded-lab`, `rf-lab`) and integrate `clients/ios-watchos` (`CyberLabKit`) in Xcode.

---

## 3. Roadmap Priorities

| Phase | Focus | Status |
|-------|-------|--------|
| **Foundations (P0–P3)** | Repo hygiene, T-Beam 1W MeshCore + Meshtastic (M11), orchestrator, CI, PWA, Cyberdeck CLI, `fs-dev` stack, Workspace AI MVP | ✅ Done |
| **Phase 0 (2026-12-27)** | Remote rename (`cyber-lab`), overlay extraction, `node_modules` cleanup, deploy/Docker/build/flash fixes, LAN security hardening, baseline `tests/` | ✅ Done |
| **Phase 1 (2026-12-27)** | Modular Blueprints/services, Gunicorn WSGI, YAML ↔ SQLite store, SSE container build jobs, ES module JS/CSS, expanded `tests/`, unified `pyproject.toml` | ✅ Done |
| **Phase 2 (2026-12-27)** | `fs-dev` dynamic USB & udev, `dfu-util`/`openocd`, PostgreSQL 16 + Redis 7 + dual-backend `fleet_store`, unified 20-device registry, Hardware Inspector + flash audit trail, `ota/` staging (L11), MeshCore upstream checker (MC1–MC7) | ✅ Done |
| **Phase 3 (2026-12-27)** | Async `VisionBroadcaster` + pre-baked YOLO + rotation settings, inventory matching & clickable hotspots, persisted procedures, custom YOLO pipeline, `voice-service` & `"Computer"` intent router, `/projection` homography overlay | ✅ Done |
| **Phase 4 (2026-12-27)** | Catalog dimensions + `design_context/` AI injection, interactive Three.js assembly viewer, STL/3MF/OBJ/STEP/SCAD & Gerber/KiCad/Netlist exporters, `cad-lab`/`kicad-lab` Dockerfiles, 6-site maker upload workflow | ✅ Done |
| **Phase 5 (2026-12-27)** | Modular `modules/edu/` teacher platform + `GradebookAdapter` (4 providers) + EDU tab, `rust-embedded-lab` (L7) & `rf-lab` (L8), `/api/v1` + OpenAPI 3.1 + `clients/ios-watchos` Swift SDK (L16) | ✅ Done |

---

## 4. Key Documents

| Doc | Use when |
|-----|----------|
| [CONTEXT.md](CONTEXT.md) | Lab rules, device contract, containers, overlay policy. |
| [PROJECT_AUDIT.md](PROJECT_AUDIT.md) | Latest audit report (2026-12-27) & completed Phase 0 items. |
| [FEATURE_ROADMAP.md](FEATURE_ROADMAP.md) | Full feature backlog and status matrix. |
| [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) | Ordered phased tasks (Phase 0 through Phase 5). |
| [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) | Repo layout, conventions, stacks, and dependencies. |
| [docs/FS-Tech_Cyber-Lab_Master_Plan.md](docs/FS-Tech_Cyber-Lab_Master_Plan.md) | Long-term Vision + Voice + EDU platform architecture. |
| [AGENTS.md](AGENTS.md) | Dev commands, test commands, and environment gotchas. |

---

## 5. How to Stay on Task

1. **Start here:** Read "Current Phase" and "Next actions" above (or call MCP `get_project_status` / `get_next_tasks`).
2. **Pick one task:** Take the next uncompleted item from [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md).
3. **Respect the contract:** Keep upstream firmware submodules clean (use overlays in `overlays/` or `patches/`), preserve `artifacts/`, and build firmware in containers.
4. **Verify before moving on:** Run unit tests (`tests/`), `cd mcp-server && npx tsc --noEmit`, and `git submodule status`.
5. **Update when done:** Mark the task ✅ in `DEVELOPMENT_PLAN.md` and refresh this file when the phase advances.

---

## 6. MCP Server (Lab Context)

- **Resources:** `project://context`, `project://roadmap`, `project://development-plan`, `project://lab-context`, `project://setup-context`, `project://database-context`, `project://backend-context`, `project://docker-context`, `project://frontend-context`
- **Tools:** `get_project_status`, `get_next_tasks`, `get_device_context`, `list_devices`, `get_inventory_summary`, `get_setup_help`, `get_lab_guidance`, `ensure_lab_services`

---

## 7. Last Updated

- **2026-12-27:** All Roadmap Phases 0–5 complete (security hardening, modular Blueprints/services, `fs-dev` fleet/registry/OTA, Workspace AI v2/Voice/Projection, PCB & 3D Design Stack, EDU Teacher Module, Rust/RF toolchains, `/api/v1` + iOS/watchOS Swift SDK).
