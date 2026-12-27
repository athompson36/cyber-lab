# Changelog

Notable changes to the Cyber-Lab repo. Versioned artifacts live under `artifacts/<device>/<firmware>/<date>/`; this file tracks lab infrastructure and device/firmware support.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Lab uses calendar versioning for artifact dirs (e.g. `2026-02-17`).

---

## [Unreleased]

- Future Phase 2–5 roadmap milestones tracked in `DEVELOPMENT_PLAN.md`.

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
