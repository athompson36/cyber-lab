# Project Structure — Layout, Conventions, Stacks & Dependencies

**Role:** Single reference for repo layout, naming conventions, tech stacks, and dependencies. **Keep this file updated** when you add features, change structure, add/remove dependencies, or change conventions (see [.cursor/rules/project-structure.mdc](.cursor/rules/project-structure.mdc)).

---

## 1. Repo purpose

- **Embedded firmware lab** — Multi-device, multi-firmware; deterministic containerized builds; flash/serial from host (macOS) or from fs-dev container when deployed there.
- **Inventory & tooling** — Hardware catalog (YAML → SQLite), Flask web app (search, AI, flash, Docker status, project planning), MCP server for Cursor (context, tools).
- **Local-first** — No required cloud; optional OpenAI for AI query and setup help.
- **Primary production:** Cyber-Lab stack runs on **fs-dev (192.168.4.100)**; open `http://192.168.4.100:5050` in a browser; all hardware (USB, webcam) is attached to fs-dev. Running locally on Mac is a **development** option.

See [CONTEXT.md](CONTEXT.md) for philosophy and rules; [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for current phase and next actions.

---

## 2. Directory structure

```
cyber-lab/                         # repo: athompson36/cyber-lab
├── CONTEXT.md                 # Lab contract, device layout, non‑negotiable rules
├── PROJECT_CONTEXT.md         # Current phase, next actions (keep on task)
├── PROJECT_STRUCTURE.md       # This file — layout, conventions, stacks, deps
├── README.md                  # Quick start, key docs
├── FEATURE_ROADMAP.md         # Backlog and roadmap
├── DEVELOPMENT_PLAN.md        # Phased tasks
├── FIRMWARE_INDEX.md          # Firmware and OS per device
├── REPOS.md                    # Lab repo index (Meshtastic, MeshCore, etc.)
├── current_project.md         # ESP32/SBC project ideas and links
│
├── .cursor/rules/             # Cursor agent rules (deploy fs-dev, setup-context, lab-guidance, docker-and-commit, project-structure)
│
├── artifacts/                 # Generated / persisted at runtime
│   ├── ai_settings.json       # AI API key, model, base_url (from Settings)
│   ├── path_settings.json     # Docker container, paths (DB, frontend, backend, MCP)
│   ├── backups/               # Flash backups (.bin)
│   └── project_proposals/     # Project planning JSON files
│
├── devices/                   # Per-device context (one dir per device)
│   └── <device_id>/
│       ├── DEVICE_CONTEXT.md
│       ├── notes/             # SDK_AND_TOOLS.md, etc.
│       └── firmware/          # Firmware README, overlays
│
├── docs/                      # Specs and agent context
│   ├── AGENT_SETUP_CONTEXT.md
│   ├── AGENT_DATABASE_CONTEXT.md
│   ├── MESHTASTIC_MESHCORE_LAUNCHER_DEVICES.md  # Supported devices & repos (Meshtastic, MeshCore, Launcher, web flashers)
│   ├── AGENT_BACKEND_CONTEXT.md
│   ├── AGENT_DOCKER_CONTEXT.md
│   ├── AGENT_FRONTEND_CONTEXT.md
│   └── CYBERDECK_MANAGER_SPEC.md, cyberdeck_scaffold.md, etc.
│
├── docker/                    # Lab build images and fs-dev stack
│   ├── Dockerfile             # platformio-lab (ESP32, Arduino, Teensy, ARM)
│   ├── Dockerfile.esp-idf-lab # esp-idf-lab (ESP-IDF v5, LVGL — Lumari Watch, custom ESP32)
│   ├── Dockerfile.rust-embedded-lab # rust-embedded-lab (L7: PineTime, nRF52840, Embassy, RISC-V)
│   ├── Dockerfile.rf-lab      # rf-lab (L8: RTL-SDR, HackRF, SoapySDR, GNU Radio)
│   ├── Dockerfile.cad-lab     # cad-lab (headless OpenSCAD for STL/3MF/OBJ)
│   ├── Dockerfile.kicad-lab   # kicad-lab (headless KiCad 8 CLI for Gerber/STEP/BOM)
│   ├── cyber-lab-compose.yml # Canonical stack for fs-dev (web + postgres:16 + redis:7, /workspace, REPO_ROOT)
│   ├── cyber-lab-fs-dev.override.yml # Auto-generated fs-dev device passthrough (video*, ttyUSB*, ttyACM*, udev)
│   ├── udev/                  # 99-cyber-lab.rules + README for stable USB serial symlinks on fs-dev
│   ├── README.md, DEPENDENCIES.md
│   └── TOOLS_AND_SDK.md
│
├── inventory/                 # Hardware catalog and web app
│   ├── README.md
│   ├── SCHEMA.md              # Catalog field reference
│   ├── items/                 # YAML per category (sbcs, controllers, sensors, accessories, components)
│   ├── scripts/
│   │   └── build_db.py        # YAML → SQLite (inventory.db)
│   └── app/                   # Flask web app (Gunicorn WSGI in production)
│       ├── app.py             # Slim create_app() factory + optional API token middleware
│       ├── gunicorn.conf.py   # Production WSGI config (1 worker, 8 gthread threads for hardware lock coherence)
│       ├── config.py          # REPO_ROOT, DB path, path_settings, AI settings, FLASH_DEVICES, BUILD_CONFIG
│       ├── routes/            # 16 domain Flask Blueprints (inventory, settings, docker, workspace, devices, config_wizard, maps, debug, flash, fleet, ota, voice, projection, edu, api_v1, projects)
│       ├── services/          # Shared backend services (db, inventory_store, fleet_store, registry_service, ota_service, voice_router, projection_service, cad_exporter, maker_sites, ai_client, docker_ops, workspace_state, build_jobs)
│       ├── vision_ops.py      # Workspace: YOLOv8-seg detection (masks/contours), overlay, workmat rectification
│       ├── flash_ops.py       # Backup, restore, flash; list_serial_ports, get_flash_devices
│       ├── project_ops.py     # Proposals (list, load, save, delete), BOM check, CSV/md export
│       ├── map_ops.py         # Map regions, tile estimate
│       ├── device_ops.py      # Add device wizard: catalog, scaffold devices/ + registry
│       ├── datasheet_ops.py   # PDF extraction, AI analysis, design_context/<id>.md generation
│       ├── device_catalog.json # Device catalog (LilyGo, Heltec, RPi, Pine64, Arduino, Teensy)
│       ├── updates.py         # GitHub firmware update check
│       ├── requirements.txt
│       ├── Dockerfile
│       ├── docker-compose.yml
│       ├── static/            # 5-room UI (js/app.js + 19 js/modules/*.js, css/style.css + 4 css/partials/*.css, fonts/, vendor/three/, manifest.json, sw.js)
│       └── templates/         # index.html, base.html
│
├── mcp-server/                # MCP server (Cursor)
│   ├── src/index.ts           # Resources, tools (get_project_status, get_setup_help, get_lab_guidance, etc.)
│   ├── package.json
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── clients/ios-watchos/       # Swift Package CyberLabKit (iOS 17+ / watchOS 10+ companion SDK for /api/v1)
├── models/vision/             # Custom YOLOv8-seg lab taxonomy (lab_classes.yaml) & local custom .pt weights
├── modules/edu/               # Forkable EDU Teacher Edition package (capture, grading, review, reporting, integration, storage)
├── ota/                       # OTA staging channels (L11: beta/, stable/, channels.json, SHA-256 manifests)
├── registry/                  # Unified device & firmware registry (JSON)
│   ├── README.md
│   ├── rf_presets.json        # Regional RF compliance presets
│   ├── devices/*.json         # 20 validated device definitions (1:1 with devices/*/)
│   └── firmware/*.json        # meshcore, meshtastic, launcher, lumari_watch, flipper_firmware
│
├── regions/                   # Map tile wizard
│   ├── README.md
│   └── regions.json
│
├── scripts/                   # CLI and automation
│   ├── train-lab-yolo.py      # Scaffold, validate & fine-tune custom YOLOv8-seg bench models
│   ├── generate-fs-dev-override.sh # Auto-detect webcam/USB serial devices & GIDs for fs-dev compose override
│   ├── check-meshcore-upstream.py  # Verify submodule status, overlay patch compatibility & MC1-MC7 roadmap
│   ├── rebuild-containers.sh  # Build inventory + MCP images
│   ├── deploy-cyber-lab-to-fs-dev.sh  # Sync repo to fs-dev, run canonical compose (primary production)
│   ├── deploy-inventory-to-server.sh # Legacy: sync + inventory app compose on server
│   ├── ensure-lab-services.sh # Rebuild + docker compose up -d (auto-start or on demand)
│   ├── com.fstech.ensure-lab-services.plist  # launchd: run ensure-lab-services at login (macOS)
│   ├── README-ensure-lab-services.md          # Auto-start and MCP tool usage
│   ├── map_wizard.py
│   ├── map_tiles/             # meshtastic_tiles.py, README
│   └── sd_validator.py
│
├── services/                  # Optional standalone microservice containers
│   └── voice-service/         # "Computer" wake word -> faster-whisper STT -> API/Redis -> Piper TTS (Compose 'voice' profile)
├── shared/                    # Shared configs, pinmaps (per CONTEXT)
├── toolchains/                # (Optional) pinned toolchains
└── experimental/, legacy/    # Isolated work
```

---

## 3. Conventions

- **Device IDs:** Lowercase, underscores (e.g. `t_beam_1w`, `t_deck_plus`). Match `devices/<id>/` and `registry/devices/<id>.json`.
- **Catalog items:** Unique `id` (slug) across all YAML in `inventory/items/`. Categories: `sbc`, `controller`, `sensor`, `accessory`, `component`. See [inventory/SCHEMA.md](inventory/SCHEMA.md).
- **Paths:** Run Flask app from **repo root**: `python inventory/app/app.py`. DB path overridable in Settings → Paths; stored in `artifacts/path_settings.json`; used on next app start. On fs-dev (REPO_ROOT=/workspace or CYBER_LAB_HOST=fs-dev), path_settings are ignored and all paths are under `/workspace`.
- **Builds:** Firmware builds in container (`platformio-lab` or `esp-idf-lab`). Flash from host (esptool) or from fs-dev container when stack runs there. See [CONTEXT.md](CONTEXT.md).
- **Containers:** Lab images: `cyber-lab-mcp`, `cyber-lab-web`, `platformio-lab`, `esp-idf-lab`. Compose files use `restart: unless-stopped` for auto-restart and start with daemon.
- **Agent context:** Setup and guidance in `docs/AGENT_*.md`. MCP exposes `project://setup-context`, `project://database-context`, etc., and tools `get_setup_help`, `get_lab_guidance`, `ensure_lab_services` (rebuild images and start inventory app).
- **Add board wizard:** Catalog in `inventory/app/device_catalog.json`; scaffold via **Boards → Add a board** (API: GET `/api/devices/catalog`, POST `/api/devices/scaffold`). Creates `devices/<id>/` and `registry/devices/<id>.json` with doc links in DEVICE_CONTEXT.

---

## 4. Stacks and runtimes

| Area | Stack | Entry / build |
|------|--------|----------------|
| **Inventory web app** | Python 3.12, Flask 3.x | `python inventory/app/app.py` (from repo root); or `docker compose -f inventory/app/docker-compose.yml up -d` (local); or on fs-dev: `./scripts/deploy-cyber-lab-to-fs-dev.sh` then open http://192.168.4.100:5050 |
| **MCP server** | Node ≥18, TypeScript 5 | `npm run build` in `mcp-server/`; run via Cursor (stdio) or `node dist/index.js` |
| **Firmware builds** | PlatformIO or ESP-IDF (in container) | `platformio-lab`: `pio run -e <env>`; `esp-idf-lab`: `idf.py build`. Orchestrator: `scripts/lab-build.sh <device> <firmware> [env]`. |
| **Map / scripts** | Python 3, PyYAML | `scripts/map_wizard.py`, `scripts/map_tiles/`, `inventory/scripts/build_db.py` |

---

## 5. Libraries and dependencies

### Inventory app (Python)

- **File:** [inventory/app/requirements.txt](inventory/app/requirements.txt)
- **Contents:** `flask>=3.0`, `pyyaml>=6.0`, `openai>=1.0`, `pyserial>=3.5`, `opencv-python-headless>=4.8`, `ultralytics>=8.0.0` (Workspace object detection and overlay).
- **Host deps (flash):** `esptool` (install on host for backup/restore/flash).

### MCP server (Node)

- **File:** [mcp-server/package.json](mcp-server/package.json)
- **Runtime:** `@modelcontextprotocol/sdk` ^1.0.0, `zod` ^3.23.0
- **Dev:** `typescript` ^5.0, `@types/node` ^20.0.0
- **Engines:** Node ≥18

### PlatformIO / firmware

- Per-project `platformio.ini` and envs; toolchain inside `platformio-lab` image. See [docker/](docker/) and [FIRMWARE_INDEX.md](FIRMWARE_INDEX.md).

---

## 6. Docker images and compose

| Image | Compose file | Purpose |
|-------|----------------|--------|
| **cyber-lab-web** (image; service name: web or inventory) | `inventory/app/docker-compose.yml` (local) or **`docker/cyber-lab-compose.yml`** (fs-dev) | Flask app; port 5050; mount repo at /workspace; `restart: unless-stopped`. On fs-dev use canonical stack with `docker/cyber-lab-fs-dev.override.yml` (webcam, optional USB serial). |
| **cyber-lab-mcp** | `mcp-server/docker-compose.yml` | MCP server (stdio); mount repo; `restart: unless-stopped` |
| **platformio-lab** | `docker/Dockerfile` (built manually) | Firmware builds |

**fs-dev (primary production):** Run the full lab on fs-dev (192.168.4.100) with `./scripts/deploy-cyber-lab-to-fs-dev.sh [user@host]`. Uses `docker/cyber-lab-compose.yml` + `docker/cyber-lab-fs-dev.override.yml`; open http://192.168.4.100:5050. To pass USB serial for flashing, add device lines (e.g. `- /dev/ttyUSB0:/dev/ttyUSB0`) to the override.

Deploy after app/MCP code changes: `./scripts/deploy-cyber-lab-to-fs-dev.sh` (build runs on fs-dev; we do not use local Docker for running the app). Local rebuild optional: `./scripts/rebuild-containers.sh`. At login (optional): `scripts/ensure-lab-services.sh` or launchd plist. See [docs/AGENT_DOCKER_CONTEXT.md](docs/AGENT_DOCKER_CONTEXT.md) for status, start/stop, and restart policy.

---

## 7. Key config and env

- **REPO_ROOT** (env): Used by Flask app (default: parent of `inventory/app`). In Docker set to `/workspace`. On fs-dev the canonical compose sets `REPO_ROOT=/workspace` and `CYBER_LAB_HOST=fs-dev` so path_settings are ignored.
- **CYBER_LAB_HOST** (env): When `fs-dev`, path_settings are ignored and all paths are under REPO_ROOT (for fs-dev deployment).
- **CYBER_LAB_API_TOKEN** (env, optional): When set, requires `Authorization: Bearer <token>` or `X-API-Key: <token>` on mutating (`POST`/`PUT`/`DELETE`/`PATCH`) `/api/*` routes.
- **CYBER_LAB_REPO_ROOT** (env): Used by MCP server (default: `process.cwd()`). Set to `/workspace` when running in Docker.
- **artifacts/ai_settings.json**: API key, model, base_url (env `OPENAI_API_KEY` overrides key).
- **artifacts/path_settings.json**: docker_container, frontend_path, backend_path, database_path, mcp_server_path.

---

## 8. Last updated

- **Structure / stacks / deps:** Document created; update this section and relevant sections when you add features, change layout, or change dependencies.
- **2026-02-23:** L6 esp-idf-lab added (docker/Dockerfile.esp-idf-lab), lab-build.sh IDF path and Lumari Watch, BUILD_CONFIG + FLASH_DEVICES for lumari_watch.
- **2026-02-24:** ensure-lab-services.sh and launchd plist for auto-start; MCP tool ensure_lab_services (rebuild + up).
- **2026-02-25:** Part B rename (esp32 → cyber-lab): docs, scripts, paths (~/cyber-lab), Docker image cyber-lab-web, PROJECT_AUDIT/CONTEXT/FEATURE_ROADMAP/PROJECT_STRUCTURE/AGENT_DOCKER updated. GitHub repo rename and local folder rename remain manual.
- **2026-02-25:** Part A.3.1 fs-dev migration: canonical stack `docker/cyber-lab-compose.yml` + `docker/cyber-lab-fs-dev.override.yml`; deploy script `scripts/deploy-cyber-lab-to-fs-dev.sh`; config forces REPO_ROOT paths when `REPO_ROOT=/workspace` or `CYBER_LAB_HOST=fs-dev`; PROJECT_STRUCTURE and AGENT_DOCKER_CONTEXT updated for fs-dev as primary production.
- **2026-02-25:** Workspace AI overlay and object detection: YOLOv8 (`ultralytics`), `vision_ops.py` (run_detection, draw_overlay), stream with `?overlay=1`, chat panel and `POST /api/workspace/chat`, procedure steps and `GET/POST /api/workspace/procedure`, `GET /api/workspace/detections`. See `docs/plans/2026-02-25-workspace-ai-overlay-object-detection-design.md`.
- **2026-02-26:** Workspace detection: YOLOv8-seg (masks/contours) for irregular shapes; fallback to box-only; filter by contour area; overlay draws contours when present. See `docs/plans/2026-02-26-workspace-segmentation-masks-design.md`.
- **2026-12-27:** Phase 0 Stabilization, Security & Hygiene: remote aligned to `athompson36/cyber-lab`, `AGENTS.md` added, MeshCore/Meshtastic submodule changes moved to tracked overlays (`devices/t_beam_1w/firmware/meshcore/overlays/`, `meshtastic/repo/patches/002-tbeam1w-variant-guard.patch`), `mcp-server/node_modules/` untracked, `datasheet_ops.py` added to `inventory/app/Dockerfile`, `deploy-cyber-lab-to-fs-dev.sh` preserves runtime state, LAN security hardened (`CYBER_LAB_API_TOKEN`, SSRF/path traversal/Docker allowlist/API key guard), `.github/workflows/ci.yml` and `tests/` baseline added.
- **2026-12-27:** Phase 1 Modular Architecture, Persistence & Testing: `app.py` split into `create_app()` + 10 Blueprints (`routes/`) + 6 `services/` modules; Gunicorn WSGI (`gunicorn.conf.py`, `Dockerfile`, `requirements.txt`); unified YAML ↔ SQLite store (`services/inventory_store.py`); async SSE build jobs (`services/build_jobs.py` + `/api/flash/build/start` & `/stream`); frontend modularized into 11 native ES modules (`static/js/modules/*.js`) + 4 CSS partials (`static/css/partials/*.css`, `sw.js` `lab-v2`); expanded 37-test `tests/` suite; consolidated root `pyproject.toml` (removed duplicate `pyproject.cyberdeck.toml`).
- **2026-12-27:** Phase 2 Production `fs-dev` Fleet & Multi-Device Core: added `scripts/generate-fs-dev-override.sh`, `docker/udev/99-cyber-lab.rules`, and `dfu-util`/`openocd` in `Dockerfile`; added PostgreSQL 16 + Redis 7 to `docker/cyber-lab-compose.yml` + dual-backend `services/fleet_store.py`; unified 20-device & 5-firmware registry (`services/registry_service.py`, `/api/registry/*`); added Hardware Inspector (`flash_ops.inspect_connected_device`, `routes/fleet.py`, Debug UI) + auto-recorded `flash_history`; added L11 `ota/` staging (`services/ota_service.py`, `routes/ota.py`) & `scripts/check-meshcore-upstream.py`; bumped `sw.js` to `lab-v3`; expanded tests to 45 (`tests/test_phase2_fleet_registry_ota.py`).
- **2026-12-27:** Phase 3 Workspace AI v2, Voice Copilot & Projection: added async `VisionBroadcaster` + pre-baked `yolov8n-seg.pt` + rotation/model settings; visual inventory matching, clickable hotspots & persisted procedures; custom YOLOv8-seg pipeline (`models/vision/`, `scripts/train-lab-yolo.py`); `services/voice-service/` + `services/voice_router.py` + `routes/voice.py`; pure-Python 3×3 homography solver (`services/projection_service.py`), `routes/projection.py`, and fullscreen `/projection` calibrator (`templates/projection.html`, `static/js/projection.js`, `sw.js` `lab-v4`); expanded tests (`tests/test_phase3_vision_voice_projection.py`).
- **2026-12-27:** Phase 4 PCB & 3D Design Stack: added mechanical dimensions (`length_mm`/`width_mm`/`height_mm`/`footprint`/`mounting`) in `controllers.yaml`/`sbcs.yaml` + `design_context/` AI prompt injection; upgraded Three.js 3D assembly viewer (walls, lid, cutouts, standoffs, green PCB, BOM parts, Wireframe/Lid/Explode); added `services/cad_exporter.py` (SCAD/STL/3MF/OBJ/STEP + KiCad/Netlist/RS-274X Gerber ZIP) and `docker/Dockerfile.{cad-lab,kicad-lab}`; added `services/maker_sites.py` (JLCPCB, PCBWay, OSHPark, Printables, Thingiverse, Thangs); bumped `sw.js` to `lab-v5`; expanded tests (`tests/test_phase4_pcb_3d_design.py`).
- **2026-12-27:** Phase 5 EDU Teacher Module, Specialized Toolchains & Native Companion SDK: added standalone-forkable `modules/edu/` (`capture`, `grading`, `review`, `reporting`, `integration`, `storage`), `routes/edu.py`, EDU Grading tab (`static/js/modules/edu.js`, `sw.js` `lab-v6`), and 4 `GradebookAdapter` integrations; added `docker/Dockerfile.rust-embedded-lab` (L7) & `docker/Dockerfile.rf-lab` (L8) + extended `detect-toolchain.sh` & `lab-build.sh`; added versioned `/api/v1` + OpenAPI 3.1 (`routes/api_v1.py`) & `clients/ios-watchos/` Swift SDK (`CyberLabKit`, L16); expanded tests (`tests/test_phase5_edu_toolchains_v1.py`).
- **2026-12-28:** 5-Room UI Redesign & Safety Hardening: replaced 12 legacy tabs with 5 rooms (**Boards, Bench, Parts, Projects, Class**) + **Settings** + **Find/Ask** + `/projection` (`19` ES modules, `4` CSS partials, self-hosted Inter font, vendored offline `three@0.147.0`, `sw.js` `lab-v9`); added binary-content flash address protection (`flash_addr_from_contents`) and MAC-verified build+flash guard (`expected_mac`), fixed EDU numeric grading (`modules/edu/grading.py`), defaulted local server bind to `127.0.0.1` + added `/api/auth/status` & browser `CYBER_LAB_API_TOKEN` access-key UI, merged arriving BOM counts into existing catalog items (`add_or_increment_item_in_yaml_and_db`), added `POST /api/items`, aligned gradebook/RF messaging, and added `.gitkeep` to empty `devices/*/` contract dirs.
