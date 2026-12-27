# Project Context — Single Source of Truth

**Role:** Keep development straight and on task. Read this first (and use the lab MCP server) when resuming work or when an assistant needs to align with the roadmap.

---

## 1. What This Repo Is

- **Cyber-Lab** (`https://github.com/athompson36/cyber-lab`) — Unified embedded firmware lab, hardware inventory & lifecycle platform, and Workspace AI bench assistant.
- **Primary production:** Runs containerized on **`fs-dev` (`192.168.4.100:5050`)** via `./scripts/deploy-cyber-lab-to-fs-dev.sh`. Local macOS execution is supported for development and host USB flashing.
- **Non-negotiable contract:** Strict per-device layout under `devices/`, containerized firmware builds (`platformio-lab`, `esp-idf-lab`), overlay-only upstream customization, immutable firmware artifacts ([CONTEXT.md](CONTEXT.md)).

---

## 2. Current Phase

**Completed:** **Phase 0 — Stabilization, Security & Hygiene** (2026-12-27)  
**Active / Next:** **Phase 1 — Modular Architecture, Persistence & Testing**

**Next actions (in order):**

1. **Task 1.1:** Decompose `inventory/app/app.py` into Flask Blueprints with an application factory (`create_app()`) and request-scoped DB lifecycle.
2. **Task 1.2:** Run the Flask app under Gunicorn/WSGI in `inventory/app/Dockerfile` for production stability on `fs-dev`.
3. **Task 1.3:** Resolve YAML ↔ SQLite split-brain writes via a unified inventory store.
4. **Tasks 1.4–1.6:** Stream containerized builds via SSE, modularize `app.js`, expand `pytest` coverage, and consolidate `pyproject*.toml`.

---

## 3. Roadmap Priorities

| Phase | Focus | Status |
|-------|-------|--------|
| **Foundations (P0–P3)** | Repo hygiene, T-Beam 1W MeshCore + Meshtastic (M11), orchestrator, CI, PWA, Cyberdeck CLI, `fs-dev` stack, Workspace AI MVP | ✅ Done |
| **Phase 0 (2026-12-27)** | Remote rename (`cyber-lab`), overlay extraction, `node_modules` cleanup, deploy/Docker/build/flash fixes, LAN security hardening, baseline `tests/` | ✅ Done |
| **Phase 1** | Modular Blueprints/JS, Gunicorn WSGI, YAML ↔ SQLite sync, SSE container builds, expanded test suite | ⬜ Next |
| **Phase 2** | `fs-dev` dynamic USB, PostgreSQL + Redis (`cyberdeck_schema.sql`), unified registry, multi-device expansion, `ota/` staging | ⬜ Planned |
| **Phase 3** | Async `vision-service` hub, inventory matching, custom YOLO model, `voice-service`, projection mapping | ⬜ Planned |
| **Phase 4** | PCB & 3D Design Stack (dimensions, Three.js preview, STL/STEP/Gerber export, maker-site sync) | ⬜ Planned |
| **Phase 5** | EDU Teacher module, `rust-embedded-lab` / `rf-lab`, native iOS/watchOS companion | ⬜ Planned |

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

- **2026-12-27:** Phase 0 Stabilization, Security & Hygiene complete; repo aligned to `athompson36/cyber-lab`; advancing to Phase 1.
