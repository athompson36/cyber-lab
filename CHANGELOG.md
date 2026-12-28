# Changelog

Notable changes to the Cyber-Lab repo. Versioned artifacts live under `artifacts/<device>/<firmware>/<date>/`; this file tracks lab infrastructure and device/firmware support.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Lab uses calendar versioning for artifact dirs (e.g. `2026-02-17`).

---

## [Unreleased]

### Changed

- **5-Room UI Redesign (`inventory/app/static/`, `inventory/app/templates/`):** Consolidated the 12 legacy tabs into five calm rooms (**Boards, Bench, Parts, Projects, Class**) plus **Settings** (Assistant, Voice, Bench camera, This server, Updates, Class), global **Find/Ask**, and the fullscreen **`/projection`** desk view. Self-hosted Inter font, modular ES frontend (19 modules), 4 CSS partials (`base.css`, `controls.css`, `phone.css`, `rooms.css`), and PWA cache bumped to `lab-v9`. Rewrote `inventory/app/e2e_playwright.py` and updated `docs/AGENT_FRONTEND_CONTEXT.md` & `docs/AGENT_SETUP_CONTEXT.md`.
- **Server-side flash, inventory & voice updates:** Added binary-content flash address inference (`flash_addr_from_contents`) and cached port MAC tracking (`last_mac`) in `flash_ops.py`, added `POST /api/items` in `routes/inventory.py`, and aligned `voice_router.py` replies with the 5-room UI.

### Fixed

- **Bootloader overwrite protection:** `flash_ops.py`, `routes/flash.py`, and `services/build_jobs.py` no longer fall back to `0x0` when restoring or flashing unknown binaries; unrecognized `.bin` files are refused with HTTP `400` instead of overwriting the bootloader.
- **EDU numeric grading accuracy (`modules/edu/grading.py`):** Numeric expected answers (e.g. `"36 watts"`) now verify numeric values instead of dropping <3-char tokens, preventing wrong numbers (`"12 watts"`) from receiving full marks and flagging numeric mismatches for teacher review.
- **Local bind default & browser API token UI (`app.py`, `utils.js`, `settings.js`):** Local `python inventory/app/app.py` now defaults to `127.0.0.1` (Docker/`fs-dev` keep `0.0.0.0`, overridable via `CYBER_LAB_HOST_BIND`); added `GET /api/auth/status`, automatic `Authorization: Bearer` sending with a 401 access-key prompt modal, and **Settings → This server → Server access key**.
- **Honest gradebook & RF preset messaging (`modules/edu/integration.py`, `classroom.js`, `region.js`):** Gradebook push receipts and UI explicitly record grades locally as ready for manual entry rather than implying live external LMS upload; radio presets state they are saved on the server until applied to the board.
- **BOM arrival quantity merge (`services/inventory_store.py`, `device_ops.py`, `projects.js`):** Marking ordered BOM parts as arrived increments quantity on matching existing catalog entries (by part number or name) instead of creating duplicate inventory lines.
- **100% offline 3D case preview (`static/vendor/three/`, `case3d.js`, `sw.js`):** Vendored `three@0.147.0` (`three.min.js` + `OrbitControls.js`) locally and precached them in `sw.js` so 3D enclosure previews work completely offline.
- **Swapped-board detection on "Install when it's done" (`build.js`, `routes/flash.py`, `services/build_jobs.py`):** Captures the plugged-in board's MAC when a build+flash job starts and re-verifies it before flashing; aborts flashing safely if the board was unplugged or swapped mid-build.
- **Cross-platform repo contract & tests:** Added `.gitkeep` to empty `devices/*/` contract subdirectories (`heltec_meshpocket_10000`, `heltec_t114_v3`, `heltec_t114_v4`) and skipped POSIX-only `.sh` subprocess tests cleanly on Windows.

---

## 2026-12-27 — Phase 5 EDU Teacher Module, Specialized Toolchains & Native Companion SDK

### Added

- **Modular EDU Teacher platform (`modules/edu/`):** Created standalone-forkable package (`storage.py`, `capture.py`, `grading.py`, `review.py`, `reporting.py`, `integration.py`, `README.md`) with 4K perspective deskew, printed/handwriting OCR, rubric pre-grading, compliant per-submission archive (`original.jpg`, `graded_overlay.png`, `grading.json`), teacher review workflow (`pending`/`approved`/`modified`/`rejected`), class & student analytics, CSV/JSON/PDF report exports, and `GradebookAdapter` providers (**Google Classroom, Canvas, PowerSchool, Skyward**) enforcing mandatory manual teacher confirmation. Added `inventory/app/routes/edu.py`, `static/js/modules/edu.js`, EDU Grading UI tab (`sw.js` `lab-v6`), and EDU voice intents in `voice_router.py`.
- **Specialized toolchains (L7 & L8):** Added `docker/Dockerfile.rust-embedded-lab` (Cortex-M4F/nRF52840/RISC-V, `cargo-binutils`, `flip-link`, `elf2uf2-rs`) and `docker/Dockerfile.rf-lab` (RTL-SDR, HackRF, SoapySDR, GNU Radio). Extended `scripts/detect-toolchain.sh` (`platformio`/`idf`/`cargo`/`fbt`/`rf`), `scripts/lab-build.sh` (Cargo builds), and `services/docker_ops.py`.
- **Versioned Companion API & Native iOS/watchOS SDK (L16):** Added `inventory/app/routes/api_v1.py` (`/api/v1/{health,summary,devices,inventory,chat,fleet/status,ota/channels,openapi.json}`) and Swift Package `clients/ios-watchos/` (`Package.swift`, `Sources/CyberLabKit/CyberLabClient.swift`, `README.md`) targeting iOS 17+ / watchOS 10+.
- **Phase 5 tests:** Added `tests/test_phase5_edu_toolchains_v1.py` covering EDU capture/pre-grade/archive/review/analytics/PDF/gradebook confirmation guards, Rust/RF toolchains & detection, `/api/v1` + OpenAPI 3.1, and Swift package verification.

---

## 2026-12-27 — Phase 4 PCB & 3D Design Stack

### Added

- **Catalog dimensions & `design_context/` AI injection:** Added `length_mm`, `width_mm`, `height_mm`, `footprint`, and `mounting` mechanical specs across `inventory/items/controllers.yaml` and `inventory/items/sbcs.yaml`. Extended `routes/projects.py` (`PROJECT_PLANNING_SYSTEM`, `_build_project_ai_prompt`, `parse_design_from_ai_text`, `PUT /api/projects/<id>`) to inject catalog dimensions and matching `design_context/<id>.md` excerpts and persist structured `placements`, `enclosure_params`, and `pcb_outline`.
- **Interactive Three.js 3D assembly & PCB preview:** Upgraded `inventory/app/static/js/modules/projects.js` and `templates/index.html` with a multi-part Three.js assembly viewer (translucent enclosure walls, wireframe edges, toggleable lid, exploded view, cutout markers, corner standoffs, green PCB slab, color-coded placed BOM primitives, camera reset, and dimension summary) plus placement/ratsnest rendering on the 2D PCB canvas (`sw.js` bumped to `lab-v5`).
- **3D CAD & PCB fabrication exporters:** Added `inventory/app/services/cad_exporter.py` and isolated tool Dockerfiles (`docker/Dockerfile.cad-lab` for OpenSCAD, `docker/Dockerfile.kicad-lab` for KiCad 8 CLI). Added `GET /api/projects/<id>/geometry`, `GET /api/projects/<id>/export/enclosure?format=md|scad|stl|obj|3mf|step`, and `GET /api/projects/<id>/export/pcb?format=gerber|kicad|netlist` (watertight binary STL, OBJ, OPC 3MF, ISO-10303-21 STEP, KiCad S-expression `.net`, KiCad 8 project ZIP, and RS-274X Gerber + Excellon drill ZIP).
- **Maker-site upload & link workflow:** Added `inventory/app/services/maker_sites.py` and `/api/maker-sites`, `/api/maker-sites/<site>/config`, `/api/projects/<id>/upload-to`, and `/api/projects/<id>/maker-links` supporting JLCPCB, PCBWay, OSH Park, Printables, Thingiverse, and Thangs with masked credential storage and revision link tracking.
- **Phase 4 tests:** Added `tests/test_phase4_pcb_3d_design.py` verifying catalog dimensions, `design_context/` prompt injection, geometry resolution, all 6 enclosure export formats, all 3 PCB export formats, and maker-site upload/link CRUD.

---

## 2026-12-27 — Phase 3 Workspace AI v2, Voice Copilot & Projection

### Added

- **Async multi-client `VisionBroadcaster` & persisted settings:** Replaced per-request `VideoCapture.read()` loops in `inventory/app/services/workspace_state.py` with a single background `VisionBroadcaster` thread fanning raw & overlay JPEGs out to unlimited MJPEG subscribers (plus Redis `cyberlab:vision:detections` publishing). Added persisted camera rotation (`0°/90°/180°/270°`), FPS, confidence, and model settings (`GET/POST /api/workspace/settings`, `GET /api/workspace/status`) and pre-baked `yolov8n-seg.pt` in `inventory/app/Dockerfile` (`PREBAKE_YOLO=1`).
- **Visual inventory matching, clickable hotspots & persisted procedures:** Enriched detections with normalized `bbox_norm` and ranked SQLite `inventory_matches` (`match_detections_to_inventory`); added clickable overlay hotspot buttons + inspection card in the Workspace UI (`workspace.js`, `panels.css`). Persisted step-by-step procedures to `artifacts/workspace_procedures.json` (`/api/workspace/procedures`, activate, delete, step completion).
- **Custom local YOLOv8-seg workflow:** Added dynamic custom `.pt` discovery/switching in `vision_ops.py` (`/api/workspace/models`), curated 16-class lab taxonomy in `models/vision/lab_classes.yaml`, and `scripts/train-lab-yolo.py` (`--init-dataset`, `--validate`, `--train`).
- **Voice Copilot (`"Computer"` wake word → Whisper → Intent Router → Piper TTS):** Added standalone `services/voice-service/` (`voice_daemon.py`, `Dockerfile`, `requirements.txt`, `README.md`) wired as an optional `voice` Compose profile in `docker/cyber-lab-compose.yml`. Added `services/voice_router.py` + `routes/voice.py` (`/api/voice/{status,config,command,history}`) routing vision, procedure, inventory, projection, port, fleet, and OTA intents, plus a Push-to-Talk / Web Speech bar in the Workspace UI.
- **Desk Projection Overlay & Homography Calibration (L17 Phase 2):** Added pure-Python 3×3 projective homography solver in `services/projection_service.py`, `routes/projection.py` (`/projection`, `/api/projection/{state,calibrate,reset,highlight,annotations,stream}`), and fullscreen dark-canvas `templates/projection.html` + `static/js/projection.js` with interactive draggable 4-corner workmat calibration and live SSE updates (`sw.js` bumped to `lab-v4`).
- **Phase 3 tests:** Added `tests/test_phase3_vision_voice_projection.py` covering settings, custom model discovery, inventory matching, persisted procedures, YOLO dataset CLI, homography math, `/projection` SSE, and Voice Copilot intents.

---

## 2026-12-27 — Phase 2 Production `fs-dev` Fleet & Multi-Device Core

### Added

- **Dynamic USB passthrough & flash tools (`fs-dev`):** Added `scripts/generate-fs-dev-override.sh` (auto-detects `/dev/video*`, `/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/cyberlab_*` with `video`/`dialout`/`plugdev` group GIDs), `docker/udev/99-cyber-lab.rules` + README, and `dfu-util`, `openocd`, `usbutils` in `inventory/app/Dockerfile`. Wired override generation into `scripts/deploy-cyber-lab-to-fs-dev.sh` (also preserving server-side `ota/` releases across deploys).
- **PostgreSQL 16 + Redis 7 & Fleet Store:** Added `postgres:16-alpine` (bootstrapped with `scripts/schema/cyberdeck_schema.sql`) and `redis:7-alpine` with healthchecks and persistent volumes to `docker/cyber-lab-compose.yml`. Added dual-backend `inventory/app/services/fleet_store.py` (PostgreSQL when `DATABASE_URL=postgresql://...`, SQLite fallback `artifacts/cyberlab_fleet.db` locally) and `psycopg[binary]` + `redis` dependencies.
- **Unified Device & Firmware Registry:** Completed all 20 device schemas under `registry/devices/*.json` and 5 firmware schemas under `registry/firmware/*.json` (`meshcore`, `meshtastic`, `launcher`, `lumari_watch`, `flipper_firmware`). Added `inventory/app/services/registry_service.py` (validation + unified `get_unified_flash_devices()` wired into `flash_ops.py`) and `/api/registry/{devices,firmware,rf-presets,validate}`.
- **Hardware Inspector & Fleet Audit Trail:** Added `flash_ops.inspect_connected_device(port)` (`esptool chip-id` + `flash-id`), `routes/fleet.py` (`/api/fleet/{status,sync-registry,flash-history,snapshots,inspect,map-builds}`), automatic `flash_history` recording from `routes/flash.py` and `services/build_jobs.py`, and the Hardware Inspector / Fleet History / OTA UI block in the Debug tab (`sw.js` bumped to `lab-v3`).
- **OTA Staging Channels (L11) & Upstream Tracker (MC1–MC7):** Added `ota/` (`channels.json`, `beta/`, `stable/`, `README.md`), `inventory/app/services/ota_service.py` + `routes/ota.py` (`/api/ota/{channels,stage,promote,rollback,upstream-status}` with SHA-256 verification and non-destructive rollback), and `scripts/check-meshcore-upstream.py` verifying submodule commits, overlay patch apply status, and MC1–MC7 roadmap items.
- **Phase 2 tests:** Added `tests/test_phase2_fleet_registry_ota.py` covering USB override dry-run, registry validation, Fleet DB sync/inspect/flash history, OTA stage/promote/rollback/tamper detection, and offline upstream patch verification.

---

## 2026-12-27 — Phase 1 Modular Architecture, Persistence & Testing

### Added

- **Modular Flask backend:** Replaced monolithic 2,726-LOC `app.py` with a 69-LOC `create_app()` application factory, 10 domain Blueprints under `inventory/app/routes/`, and 6 shared services under `inventory/app/services/` (`db`, `inventory_store`, `ai_client`, `docker_ops`, `workspace_state`, `build_jobs`).
- **Production WSGI:** Added `gunicorn>=22.0` and `inventory/app/gunicorn.conf.py` (1 worker, 8 `gthread` threads to preserve in-process webcam/serial/job locks) and switched `inventory/app/Dockerfile` to Gunicorn.
- **Unified YAML ↔ SQLite store:** Added `inventory/app/services/inventory_store.py` and `POST /api/inventory/sync` so `PUT /api/items/<id>` syncs edits (including category moves) back to `inventory/items/*.yaml`, and device/BOM additions immediately upsert into SQLite.
- **Async SSE build jobs:** Added `services/build_jobs.py` and `/api/flash/build/start`, `/api/flash/build/jobs`, `/api/flash/build/jobs/<job_id>`, `/api/flash/build/jobs/<job_id>/stream` with real-time build log streaming wired into the Flash UI.
- **Modular frontend:** Split `static/js/app.js` into 11 native ES modules under `static/js/modules/` (`type="module"`) and split `static/css/style.css` into 4 partials under `static/css/partials/`; bumped PWA cache in `sw.js` to `lab-v2`.
- **Expanded automated tests:** Added `test_inventory_store_and_routes.py`, `test_build_jobs_and_flash.py`, `test_cyberdeck_cli.py`, and `test_devices_and_wizards.py` alongside `test_phase0_security_and_fixes.py`.

### Changed

- **Packaging:** Consolidated Python dependencies, optional extras (`web`, `vision`, `e2e`, `dev`), and pytest/ruff settings into root `pyproject.toml`; removed duplicate `pyproject.cyberdeck.toml`.

---

## 2026-12-27 — Phase 0 Stabilization, Security & Hygiene

### Added

- **Tests & CI:** Added baseline security/regression unit test suite (`tests/test_phase0_security_and_fixes.py`) and fast CI workflow (`.github/workflows/ci.yml` for Python tests, lint, and MCP TypeScript checks).
- **Overlay patches:** Extracted MeshCore T-Beam 1W boot/merge fixes into `devices/t_beam_1w/firmware/meshcore/overlays/` (`001-tbeam1w-qio-16mb-merge.patch`, `merge_tbeam1w_explicit.sh`, `apply_lab_patches.sh`) and Meshtastic variant guard into `devices/t_beam_1w/firmware/meshtastic/repo/patches/002-tbeam1w-variant-guard.patch`.
- **Security & API:** Added optional `CYBER_LAB_API_TOKEN` auth guard on mutating `/api/*` endpoints, 64 MB `MAX_CONTENT_LENGTH`, and `DELETE /api/projects/<id>`.
- **Device registry & docs:** Added `AGENTS.md`, `registry/devices/ht_mesh_pocket_10000.json`, and missing `DEVICE_CONTEXT.md` files (`flipper_zero`, `heltec_t114_v3`, `heltec_t114_v4`, `heltec_meshpocket_10000` alias).

### Changed

- **Git hygiene:** Updated `origin` to `athompson36/cyber-lab.git`, untracked 3,155 `mcp-server/node_modules/` files, and updated `.gitignore` (`node_modules/`, `*.egg-info/`).
- **CI (`build-tbeam1w.yml`):** Added `submodules: recursive` and Docker BuildKit GHA caching.
- **Registry:** Updated `registry/devices/t_beam_1w.json` (`16MB`, per-firmware `qio`/`dio`) and `registry/firmware/meshcore.json` (`meshcore-dev/MeshCore`, `firmware.factory.bin`).
- **Workspace AI:** Moved Vision API object labeling onto a background daemon thread (non-blocking live MJPEG stream) and fixed rotation-stable workmat corner ordering.

### Fixed

- **Deploy data-loss prevention:** Excluded `artifacts/`, `inventory/inventory.db`, `design_context/`, and `.venv-inventory/` from `rsync --delete` in `scripts/deploy-cyber-lab-to-fs-dev.sh`.
- **Docker image:** Added missing `datasheet_ops.py` to `inventory/app/Dockerfile`.
- **Build & flash:** Fixed Meshtastic env (`tbeam-1w` → `t-beam-1w`), `lab-build.sh` error handling (`;` → `&&`) and automatic overlay application, `flash.sh` MeshCore QIO/`boot_app0` vs Meshtastic DIO & Linux serial port detection, `flash_ops.py` `esp32c6` normalization, `api_flash_ports` `in_container_no_usb` on `fs-dev`, and `install_wizard.py` port (`5000` → `5050`).
- **Security:** Blocked OpenAI API key exfiltration when changing `base_url` without `api_key`, restricted Docker start/stop/restart to lab-managed containers (HTTP 403), enforced `realpath` path containment across `project_ops`, `config_wizard_ops`, `flash_ops`, `app.py`, and `mcp-server`, blocked private/loopback SSRF & unbounded downloads in `device_ops`, sanitized `href` protocols & escaping in `app.js`, and protected immutable firmware artifacts from accidental deletion.
- **Stability:** Fixed `mcp-server` boolean `rebuild: false` handling, stopped AI chat routes from running `esptool` chip probes on active ports, added 5 MB log rotation to `serial.log`, removed `importlib.reload(config)` on requests, closed SQLite connection leaks in streaming/template routes, and replaced deprecated `datetime.utcnow()`.

---

## 2026-02-23 (Earlier Unreleased)

- **MeshCore T-Beam 1W boot fix:** Lab build now runs the `mergebin` target for MeshCore so artifacts include a full flash image (bootloader + partitions + boot_app0 + app). Flashing only `firmware.bin` at 0x10000 causes no-boot; use `firmware.factory.bin` at 0x0 (script does this automatically). See `devices/.../meshcore/repo/webflasher/README.md`.
- **MeshCore board config:** `boards/t_beam_1w.json` updated to **flash_mode: qio** and **flash_size: 16MB** (was dio / 4MB); wrong mode/size can prevent boot on T-Beam 1W.
- **Flash script:** `ERASE=1 ./scripts/flash.sh ...` erases flash before writing (fixes many no-boot cases). Troubleshooting: `devices/t_beam_1w/notes/T_BEAM_NO_BOOT.md`.
- **MeshCore merge:** `merge-bin.py` now **always injects boot_app0 at 0xe000** from the Arduino-ESP32 framework; the platform’s FLASH_EXTRA_IMAGES may omit it, which causes no-boot after flash.
- **Docker:** Pinned pip versions in platformio-lab image for reproducible builds: platformio 6.1.19, esptool 4.11.0 (from GitHub), pyserial 3.5 (see docker/Dockerfile and docker/DEPENDENCIES.md).
- Runtime hardware test checklist for T-Beam 1W (M11): boot, SX1262, GPS, display, Meshtastic app discoverable.

---

## 2026-02-17

### Added

- **Scripts:** `scripts/detect-toolchain.sh [path]` — detects platformio / idf / cargo for build suggestions (L14).
- **CI:** GitHub Actions workflow `build-tbeam1w.yml` — build MeshCore and Meshtastic for T-Beam 1W in `platformio-lab` container; upload artifacts only, no flash (G9, G10, G11).
- **Changelog:** This file (G8).

### Changed

- **Meshtastic T-Beam 1W:** `variants/esp32s3/t-beam-1w/variant.h` — added `VARIANT_TBEAM_1W` and comment documenting guards `LILYGO_TBEAM_1W`, `T_BEAM_1W`, `VARIANT_TBEAM_1W` for board-specific code (M7).

### Fixed

- (None this release.)

---

## Earlier

- **Lab structure:** CONTEXT.md, devices contract (firmware/configs/pinmaps/notes), shared/t_beam_1w (RF_PA_FAN_PMU.md).
- **Containers:** platformio-lab Docker image (mklittlefs, build in container).
- **Orchestrator:** scripts/lab-build.sh, scripts/flash.sh; artifacts layout.
- **Meshtastic port:** t-beam-1w env, variant, first build and artifacts; flash from host.
- **Repo:** README, .gitignore, LICENSE (MIT), FEATURE_ROADMAP.md; no secrets in repo.
- **Inventory app:** backup/restore/flash with friendly port-busy messages; datasheet upload and design-context generation.
