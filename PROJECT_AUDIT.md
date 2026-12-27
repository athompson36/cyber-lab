# Full Project Audit — Cyber-Lab

**Date:** 2026-12-27  
**Previous Audits:** 2026-02-17 · 2026-02-19 (`docs/PROJECT AUDIT 2026-02-19.docx`)  
**Scope:** Git/submodule hygiene, security, Docker & `fs-dev` deployment, CI/CD, firmware builds/flashing, Flask web app, Workspace AI vision, Cyberdeck CLI, MCP server, device contracts, and docs.

---

## 1. Executive Summary

| Area | Status | Summary |
|------|--------|---------|
| **Repo identity & Git** | 🟢 Aligned | Remote updated to `athompson36/cyber-lab.git`; `AGENTS.md` cherry-picked; 3,155 `mcp-server/node_modules/` files removed from Git tracking. |
| **Device contract** | 🟢 Compliant | All 19 directories under `devices/` satisfy `firmware/`, `configs/`, `pinmaps/`, `notes/`, and `DEVICE_CONTEXT.md`. |
| **Firmware overlays** | 🟢 Compliant | Dirty MeshCore & Meshtastic submodule edits extracted into tracked patches (`meshcore/overlays/`, `meshtastic/repo/patches/`); `lab-build.sh` applies & cleans automatically. |
| **Deploy & Docker** | 🟢 Fixed (P0) | `deploy-cyber-lab-to-fs-dev.sh` preserves `artifacts/`, `inventory.db`, and `design_context/`; `datasheet_ops.py` added to `inventory/app/Dockerfile`. |
| **CI / GitHub Actions** | 🟢 Fixed (P0) | `build-tbeam1w.yml` now checks out `submodules: recursive` with BuildKit cache; fast `ci.yml` added for Python tests, lint, and MCP TypeScript build. |
| **Security (LAN)** | 🟢 Hardened (P0) | Closed API key exfiltration on `base_url` change, path traversal (`project_ops`, `config_wizard_ops`, `flash_ops`, `app.py`, `mcp-server`), SSRF/memory DoS (`device_ops`), non-lab Docker container control, and JS XSS sinks; added optional `CYBER_LAB_API_TOKEN` middleware. |
| **Build & Flash** | 🟢 Fixed (P0) | Fixed `tbeam-1w` → `t-beam-1w`, `esp32c6` chip mapping, MeshCore QIO/`boot_app0` vs Meshtastic DIO in `flash.sh` & `flash_ops.py`, `;` → `&&` in `lab-build.sh`, and Linux serial detection. |
| **Workspace AI Vision** | 🟡 Hardened MVP | YOLOv8-seg + workmat rectification + Vision-as-primary shipped; Phase 0 moved Vision API calls off the live MJPEG thread and fixed rotated corner ordering. Full async hub/service planned in Phase 3. |
| **Web App Architecture** | 🟠 Phase 1 Debt | `app.py` (2.8k LOC) and `app.js` (3.1k LOC) remain monolithic; YAML ↔ SQLite write paths and Gunicorn WSGI migration queued for Phase 1. |
| **Tests** | 🟡 Baseline Added | `tests/test_phase0_security_and_fixes.py` added alongside `e2e_test.py` (now cleans up via `DELETE /api/projects/<id>`) and `e2e_playwright.py`. Broad coverage queued for Phase 1. |

---

## 2. Phase 0 Fixes Completed (2026-12-27)

1. **Git & Submodule Hygiene:**
   - Updated `origin` remote to `https://github.com/athompson36/cyber-lab.git` and cherry-picked `AGENTS.md`.
   - Extracted MeshCore T-Beam 1W fixes into `devices/t_beam_1w/firmware/meshcore/overlays/` (`001-tbeam1w-qio-16mb-merge.patch`, `merge_tbeam1w_explicit.sh`, `apply_lab_patches.sh`) and Meshtastic `variant.h` guard into `devices/t_beam_1w/firmware/meshtastic/repo/patches/002-tbeam1w-variant-guard.patch`; restored clean submodules.
   - Untracked `mcp-server/node_modules/` (3,155 files), added `node_modules/` and `*.egg-info/` to `.gitignore`, and removed stray build artifacts.
2. **Production, Build & Flash Fixes:**
   - Fixed `scripts/deploy-cyber-lab-to-fs-dev.sh` `rsync --delete` exclusions so server `artifacts/`, `inventory/inventory.db`, and `design_context/` are never wiped on deploy.
   - Added missing `datasheet_ops.py` to `inventory/app/Dockerfile`.
   - Fixed `BUILD_CONFIG["t_beam_1w"]["meshtastic"]["envs"]` (`tbeam-1w` → `t-beam-1w`), `lab-build.sh` build error propagation and automatic overlay application, `flash.sh` MeshCore QIO/`boot_app0` vs Meshtastic DIO handling and Linux serial detection, `flash_ops.py` `esp32c6` normalization and container build fallback, and `install_wizard.py` port (`5000` → `5050`).
   - Fixed `mcp-server/src/index.ts` boolean `rebuild: false` handling and rebuilt `dist/index.js`.
3. **Security Hardening:**
   - Blocked API key exfiltration when changing `base_url` in `POST /api/settings/ai` without providing `api_key`.
   - Restricted `POST /api/docker/containers/<id>/<action>` to lab-managed containers only (HTTP 403 otherwise).
   - Added `realpath` containment validation in `project_ops.py`, `config_wizard_ops.py`, `flash_ops.py`, `app.py`, and `mcp-server/src/index.ts`.
   - Added SSRF private/loopback IP blocking and streaming size cap in `device_ops.download_device_doc`.
   - Added `safeUrl()` protocol validation and missing `escapeHtml()` calls in `inventory/app/static/js/app.js`.
   - Added optional `CYBER_LAB_API_TOKEN` Bearer/`X-API-Key` auth guard and 64 MB `MAX_CONTENT_LENGTH`.
   - Enforced `CONTEXT.md` Rule #5 in `delete_artifact_or_backup` (backups deletable; firmware artifacts immutable unless `allow_artifact=true`).
4. **Stability & Concurrency Fixes:**
   - Moved OpenAI Vision labeling onto a background daemon worker thread so `/api/workspace/stream` never stalls; snapshotted `_workspace_vision_labels` under lock; fixed rotation-stable corner ordering in `vision_ops._order_quad_corners`.
   - Defaulted `debug_ops.get_debug_context(probe_chip=False)` and skipped `esptool` probes when Serial Monitor is active so AI chat no longer resets connected boards; added 5 MB log rotation to `serial.log`.
   - Removed `importlib.reload(config)` from `api_flash_devices`, fixed `api_flash_ports` `in_container_no_usb` reporting on `fs-dev`, closed SQLite connection leaks in streaming/template routes, added `DELETE /api/projects/<id>`, and replaced deprecated `datetime.utcnow()`.
5. **Registry, Device Contracts & CI:**
   - Fixed `registry/devices/t_beam_1w.json` (`16MB`, per-firmware `qio`/`dio`), `registry/firmware/meshcore.json` (`meshcore-dev/MeshCore`, `firmware.factory.bin`), added `registry/devices/ht_mesh_pocket_10000.json`, and added missing `DEVICE_CONTEXT.md` files (`flipper_zero`, `heltec_t114_v3`, `heltec_t114_v4`, alias stub for `heltec_meshpocket_10000`).
   - Added `submodules: recursive` + BuildKit caching to `.github/workflows/build-tbeam1w.yml` and added `.github/workflows/ci.yml`.

---

## 3. Open Technical Debt (Tracked in Development Roadmap)

| Phase | Priority | Remaining Item |
|-------|----------|----------------|
| **Phase 1** | High | Decompose `inventory/app/app.py` into Flask Blueprints and `app.js` into ES modules. |
| **Phase 1** | High | Replace Werkzeug dev server with Gunicorn/WSGI in `inventory/app/Dockerfile`. |
| **Phase 1** | High | Resolve YAML ↔ SQLite split-brain persistence (`PUT /api/items/<id>` vs `build_db.py`). |
| **Phase 1** | Medium | Expand `pytest` coverage across all routes & `cyberdeck_cli`; consolidate `pyproject*.toml`. |
| **Phase 2** | Medium | Dynamic `fs-dev` USB passthrough (udev/override generator), PostgreSQL + Redis (`cyberdeck_schema.sql`), unified device registry schema, multi-device expansion, `ota/` staging. |
| **Phase 3** | Medium | Dedicated async `vision-service` broadcaster, persisted procedures, optional custom lab-tool YOLO model, `voice-service`, and desk projection calibration. |
| **Phase 4** | Lower | PCB & 3D Design Stack (`PCB_3D_DESIGN_STACK_SPEC.md` Phases 1–4). |
| **Phase 5** | Lower | EDU Teacher module (`FS-Tech_Cyber-Lab_Master_Plan.md`), `rust-embedded-lab` / `rf-lab`, native iOS/watchOS companion (L16). |

---

*See [FEATURE_ROADMAP.md](FEATURE_ROADMAP.md) and [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for detailed milestones.*
