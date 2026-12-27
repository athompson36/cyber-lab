# Full Feature Roadmap — ESP32 Lab

**Repository:** `https://github.com/athompson36/cyber-lab`  
**Context:** Cyber-Lab — unified embedded development, hardware lifecycle, and AI workspace platform (local-first, containerized, `fs-dev` primary)  
**Last updated:** 2026-12-27

---

## 1. Executive Summary

This roadmap aligns the **embedded firmware lab** (CONTEXT.md) with current **T-Beam 1W** work (MeshCore + Meshtastic port), **MeshCore upstream** roadmap, and **repo readiness** for GitHub. Priorities: determinism, hardware safety, reproducibility, isolation, and scalability.

---

## 2. Lab Infrastructure (CONTEXT.md Alignment)

### 2.1 Directory & Contract Compliance

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L1 | Adopt CONTEXT.md device layout under `/devices` | 🟢 Done | Root device folders migrated to `devices/` with correct naming; T-Beam 1W firmware under `devices/t_beam_1w/firmware/{meshcore,meshtastic}/repo` |
| L2 | Per-device contract: `firmware/`, `configs/`, `pinmaps/`, `notes/` | 🟢 Done | All device folders have the four subdirs; flipper_zero had configs/pinmaps/notes added |
| L3 | Firmware layout: `meshtastic/`, `meshcore/`, `expresslrs/`, `custom/` under device | 🟢 Done | MeshCore + Meshtastic under `devices/t_beam_1w/firmware/{meshcore,meshtastic}/repo`; submodules |
| L4 | Overlay-only customization; no direct upstream edits | 🟢 Followed | MeshCore/Meshtastic use overlays/patches; preserve |

**Actions:**

- ~~Create `devices/t_beam_1w/` with contract~~ Done (L1/L2).
- ~~Populate `pinmaps/` and `notes/`~~ Done: HARDWARE_LAYOUT, PERIPHERALS, PROTOTYPING, SDK_AND_TOOLS, T_BEAM_NO_BOOT, COST_REDUCED_VARIANT, MESHTASTIC_RUNTIME_CHECKLIST.

### 2.2 Containers & Toolchains

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L5 | `platformio-lab` container (Meshtastic, MeshCore, Arduino) | 🟢 Done | docker/Dockerfile + README; build in container, flash from host |
| L6 | `esp-idf-lab` container (ESP-IDF, LVGL) | 🟢 Done | docker/Dockerfile.esp-idf-lab (base espressif/idf:v5.2); lab-build.sh supports idf + lumari_watch |
| L7 | `rust-embedded-lab` (PineTime, Embassy, NRF) | 🟢 Done | `docker/Dockerfile.rust-embedded-lab` + `scripts/lab-build.sh` Cargo target support |
| L8 | `rf-lab` (SDR, spectrum, LoRa sniffing) | 🟢 Done | `docker/Dockerfile.rf-lab` (RTL-SDR, HackRF, SoapySDR, GNU Radio) + `detect-toolchain.sh` `rf` detection |

**Actions:**

- ~~Add `docker/` with Dockerfiles for `platformio-lab`~~ Done.
- ~~Document "build in container, flash from macOS"~~ Done (README, docker/README).
- ~~Add `esp-idf-lab`~~ Done (Dockerfile.esp-idf-lab; orchestrator supports `lab-build.sh lumari_watch lumari_watch`). Future: `rust-embedded-lab`, `rf-lab` as device needs arise.

### 2.3 Build Orchestrator & Artifacts

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L9 | `/orchestrator` — single entry point: `lab build <device> <firmware>` | 🟢 Done | scripts/lab-build.sh: device, firmware, env → container build → artifacts/ |
| L10 | `/artifacts` — versioned outputs: `artifacts/<device>/<firmware>/<version>/` | 🟢 Done | Layout in artifacts/README.md; never auto-delete |
| L11 | `/ota` — staging, private channels, fleet deployments | 🟢 Done | `ota/` (`beta`/`stable`, SHA-256 manifests, promote, non-destructive rollback), `services/ota_service.py`, `/api/ota/*` |
| L12 | `/shared` — RF tuning, PA limits, thermal, flashing offsets, board quirks | 🟢 Done | shared/t_beam_1w/ with RF_PA_FAN_PMU.md; devices/t_beam_1w links to it |

**Actions:**

- ~~Create `artifacts/`, `shared/`~~ Done. `shared/t_beam_1w/` has RF_PA_FAN_PMU.md (L12).
- ~~Implement minimal orchestrator~~ Done: `scripts/lab-build.sh <device> <firmware> [env]` → build in container, copy to artifacts/.

### 2.4 Scripts & Toolchain Detection

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L13 | Top-level `scripts/` for build/flash/validate | 🟢 Done | scripts/lab-build.sh, scripts/flash.sh at repo root; validate optional later |
| L14 | Toolchain detection by presence of `platformio.ini`, `idf.py`, `Cargo.toml`, etc. | 🟢 Done | scripts/detect-toolchain.sh [path] → platformio | idf | cargo | unknown |

### 2.5 Mobile / Companion Webapp

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L15 | Webapp for iOS / iPadOS / Android | 🟢 Done | PWA manifest + service worker + responsive breakpoints; installable on iOS/Android home screen |
| L16 | **iOS / WatchOS native app** (voice + text AI Agent chat) | 🟢 SDK & API Ready | Versioned `/api/v1` + OpenAPI 3.1 (`routes/api_v1.py`) + Swift Package `clients/ios-watchos/` (`CyberLabKit`, iOS 17+ / watchOS 10+) with voice/text AI chat and Watch summary. |

### 2.6 Workspace / Lab assist

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| L17 | **AI Camera / Projector over workspace** | 🟢 Done | Async `VisionBroadcaster` multi-client hub + pre-baked `yolov8n-seg.pt` + rotation/custom model settings, visual inventory matching & clickable hotspots, persisted step-by-step procedures, `"Computer"` Voice Copilot (`services/voice-service/` + `/api/voice/*`), and fullscreen `/projection` desk overlay with interactive 4-corner homography calibration. |

---

## 3. T-Beam 1W — MeshCore (Current Implementation)

### 3.1 Hardware & Variant

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| T1 | LilyGO T-Beam 1W (ESP32-S3 + SX1262 + 1W PA) variant | 🟢 Done | `lilygo_tbeam_1w_SX1262` in meshcore |
| T2 | Single I2C bus (GPIO 8/9), PMU on Wire | 🟢 Done | T-BEAM-1W-FIXES |
| T3 | TX power cap 22 dBm, PA ramp 800 µs, smart fan 5 s post-TX | 🟢 Done | MESHTASTIC-IMPROVEMENTS, BATTERY-FIX |
| T4 | 7.4 V 2S LiPo battery range (6.0–8.4 V) | 🟢 Done | Firmware; apps may need 2S support |
| T5 | PMU (AXP2101) init order, NULL-safe battery, fallback 7400 mV | 🟢 Done | T-BEAM-1W-FIXES |
| T6 | GPS (persistent flags, skip-detect), boot screen timing | 🟢 Done | T-BEAM-1W-FIXES |
| T7 | Pinmap doc (TBEAM_1W_PINMAP.md) and variant alignment | 🟢 Done | Meshtastic pinmap filled; MeshCore pins in T-BEAM-1W-FIXES |

**Remaining:**

- ~~Document cost-reduced variant (no AXP2101)~~ Done: `shared/t_beam_1w/RF_PA_FAN_PMU.md` §3 + `devices/t_beam_1w/notes/COST_REDUCED_VARIANT.md`.
- Optional (future): temperature-based fan, adaptive TX power, duty-cycle limit (see MESHTASTIC-IMPROVEMENTS).

### 3.2 MeshCore Firmware Variants

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| T8 | Companion Radio (BLE) — build, flash, run | 🟢 Done | UI, battery, BLE |
| T9 | Room Server — build, flash, run | 🟢 Done | BBS, serial CLI, remote mgmt |
| T10 | Repeater — build, flash, run | 🟢 Done | OLED, serial CLI |

**Actions:**

- ~~Ensure all three are buildable via lab orchestrator~~ Done (scripts/lab-build.sh + BUILD_CONFIG).
- ~~Add `configs/` examples for each variant~~ Done (configs/meshcore/{repeater,room_server,companion}_example.env).

---

## 4. T-Beam 1W — Meshtastic Port

### 4.1 Environment & Repo

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| M1 | PlatformIO installed (e.g. `brew install platformio`) | 🟢 Done | platformio-lab container; also available via `pip install platformio` on host |
| M2 | Meshtastic firmware cloned in `firmware/` | 🟢 Done | devices/t_beam_1w/firmware/meshtastic/repo |
| M3 | `env:tbeam-1w` (or equivalent) in `platformio.ini` | 🟢 Done | firmware/variants/esp32s3/t-beam-1w env t-beam-1w |
| M4 | Variant files in `firmware/variants/tbeam_1w/` (variant.h, variant.cpp) | 🟢 Done | variants/esp32s3/t-beam-1w/ |

**Actions:**

- ~~Verify PlatformIO + clone in CI or README~~ Done (platformio-lab container + CI workflow).
- ~~Apply template: copy variant, merge platformio env, populate pins~~ Done (variant.h/variant.cpp, platformio.ini env).
- ~~Align Meshtastic variant with MeshCore pinmap~~ Done (GPIO 40, 21, ramp, 22 dBm, fan 41).

### 4.2 Pin Mapping & Safety

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| M5 | All GPIOs documented, no placeholders | 🟢 Done | TBEAM_1W_PINMAP.md populated |
| M6 | PA/LNA (or DIO2/CTRL) and power-enable verified; no guess | 🟢 Done | Pinmap + MeshCore fixes |
| M7 | Board-specific code behind `#ifdef LILYGO_TBEAM_1W` / VARIANT_TBEAM_1W | 🟢 Done | variant.h defines VARIANT_TBEAM_1W; LILYGO_TBEAM_1W/T_BEAM_1W from build; pin guards (SX126X_POWER_EN, RF95_FAN_EN) in shared code |

### 4.3 Build & Hardware Test

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| M8 | `pio run -e tbeam-1w` (or chosen env) succeeds | 🟢 Done | platformio-lab image includes mklittlefs; ./scripts/lab-build.sh t_beam_1w meshtastic t-beam-1w verified |
| M9 | Binary in `.pio/build/.../firmware.bin`; size reasonable | 🟢 Done | firmware.bin + firmware.factory.bin in artifacts/t_beam_1w/meshtastic/<date>/ |
| M10 | Flash from host (esptool); serial monitor | 🟢 Done | scripts/flash.sh: artifact or path, auto-detect port |
| M11 | Runtime: boot, SX1262 init, GPS, display, Meshtastic app discoverable | 🟢 Done | 2026-02-23: three-part flash with DIO; boot verified; checklist in devices/t_beam_1w/notes/MESHTASTIC_RUNTIME_CHECKLIST.md |

**Actions:**

- ~~Execute DEVELOPMENT_PLAN Phases 1–5~~ Done (setup, pins, template, config, first build).
- ~~Phase 6 (integration points)~~ Done.
- Phase 7 (hardware test): Run MESHTASTIC_RUNTIME_CHECKLIST on real T-Beam 1W.
- ~~Phase 8 (docs)~~ Done.

---

## 5. MeshCore Upstream Roadmap (Integration)

Items from MeshCore README “Road-Map / To-Do” that affect this lab or T-Beam 1W:

| ID | Feature | Status (upstream) | Lab action |
|----|---------|--------------------|------------|
| MC1 | Repeater/Bridge: standardise Transport Codes (zoning/filtering) | 🔴 Todo | Track; test when released |
| MC2 | Core: round-trip manual path support | 🔴 Todo | Track |
| MC3 | Companion + Apps: multiple sub-meshes, off-grid client repeat | 🔴 Todo | Track; may need app + firmware matrix |
| MC4 | Core + Apps: LZW message compression | 🔴 Todo | Track |
| MC5 | Core: dynamic CR for weak vs strong hops | 🔴 Todo | Track |
| MC6 | Core: multiple virtual nodes on one device | 🔴 Todo | Track |
| MC7 | V2 protocol: path hashes, new encryption, etc. | 🔴 Todo | Track; may affect overlays |

**Actions:**

- ~~MeshCore roadmap summary and version compatibility~~ Done: `shared/t_beam_1w/MESHCORE_UPSTREAM.md`.
- When upstream adds features, follow the update checklist in MESHCORE_UPSTREAM.md.

---

## 6. Repo Readiness for GitHub (athompson36/cyber-lab)

### 6.1 Structure & Hygiene

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| G1 | Single root CONTEXT.md for lab philosophy and layout | 🟢 Done | |
| G2 | README.md at root: purpose, quick start, link to CONTEXT.md | 🟢 Done | Add “Embedded Firmware Lab” README |
| G3 | .gitignore: build dirs (.pio, build, .idf), artifacts (optional), IDE | 🟢 Done | Lab-wide ignore; artifacts/ optional per comment |
| G4 | No secrets or local paths in committed files | 🟢 Verified | API keys from env or artifacts (artifacts/ ignored); no hardcoded secrets |
| G5 | License file (e.g. MIT) if publishing | 🟢 Done | LICENSE (MIT); lab docs/structure; firmware repos keep own licenses |

**Actions:**

- ~~Add root README.md~~ Done.
- ~~Add .gitignore~~ Done.
- ~~Canonical repo decided~~ `athompson36/cyber-lab` (updated in all docs).

### 6.2 Device Layout and Docs

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| G6 | Devices under `devices/<name>/` with contract (L2) | 🟢 Done | All device folders have firmware/, configs/, pinmaps/, notes/ |
| G7 | FEATURE_ROADMAP.md at root (this file) | 🟢 Done | |
| G8 | Changelog or release notes (optional) | 🟢 Done | CHANGELOG.md at root; versioned artifacts per date |

### 6.3 CI (Optional)

| ID | Feature | Status | Notes |
|----|---------|--------|--------|
| G9 | CI: build MeshCore T-Beam 1W variants in container | 🟢 Done | .github/workflows/build-tbeam1w.yml (matrix: meshcore + meshtastic) |
| G10 | CI: build Meshtastic tbeam-1w in container | 🟢 Done | Same workflow; env t-beam-1w |
| G11 | CI: no flash step (host-only); artifacts as build outputs | 🟢 Done | Upload-artifact per firmware; no flash in CI |

---

## 7. Priority Overview

### P0 — Repo and safety — ALL DONE

- ~~G2 README, G3 .gitignore, G4 no secrets~~ Done.
- ~~M5/M6 pin safety and PA/power-enable~~ Done and documented in shared/t_beam_1w/RF_PA_FAN_PMU.md.

### P1 — Lab structure and one device — ALL DONE

- ~~L1/L2/L3~~ Done: All devices have contract; MeshCore + Meshtastic under t_beam_1w.
- ~~L12~~ Done: `shared/t_beam_1w/` with RF_PA_FAN_PMU.md, MESHCORE_UPSTREAM.md.

### P2 — Build and test — ALL DONE (except M11 hardware test)

- ~~M1–M4~~ Done: PlatformIO, clone, Meshtastic variant, pins.
- ~~M8–M10~~ Done: First successful build, artifacts, flash + serial monitor.
- ~~M11~~ Done: Hardware runtime test passed (DIO flash fix; Meshtastic boots).
- ~~L5/L9/L10~~ Done: platformio-lab container, lab-build.sh, artifacts layout.

### P3 — Orchestrator, CI & Phase 0 Hardening — ALL DONE

- ~~L9~~ Done: `scripts/lab-build.sh` (with automatic overlay patch application & cleanup).
- ~~L13/L14~~ Done: Scripts (`flash.sh`, `deploy-cyber-lab-to-fs-dev.sh`) and toolchain detection.
- ~~G6/G9/G10/G11~~ Done: CI for T-Beam 1W (`submodules: recursive` + BuildKit cache) + fast lint/unit/MCP CI (`ci.yml`).
- ~~Phase 0 Hardening (2026-12-27)~~ Done: Security hardening (SSRF, path traversal, API key exfil guard, Docker allowlist, optional `CYBER_LAB_API_TOKEN`), `fs-dev` deploy data-loss fix, `datasheet_ops.py` Docker fix, submodule overlay extraction, registry reconciliation, and `tests/` baseline.

### P4 — Comprehensive Multi-Phase Roadmap (Next)

- **Phase 1 (Architecture & Quality — ✅ Done 2026-12-27):** Split `app.py` into 10 Flask Blueprints + 6 `services/` modules (`create_app()`); Gunicorn WSGI (`gunicorn.conf.py`); unified YAML ↔ SQLite store (`services/inventory_store.py`); async SSE containerized build jobs (`services/build_jobs.py`); 11 native ES modules + 4 CSS partials; 37-test automated suite & consolidated `pyproject.toml`.
- **Phase 2 (`fs-dev` Fleet & Multi-Device — ✅ Done 2026-12-27):** Dynamic USB passthrough generator (`scripts/generate-fs-dev-override.sh`, `docker/udev/99-cyber-lab.rules`) + `dfu-util`/`openocd`; PostgreSQL 16 + Redis 7 in `docker/cyber-lab-compose.yml` + dual-backend `services/fleet_store.py`; unified 20-device & 5-firmware registry (`services/registry_service.py`, `/api/registry/*`); Hardware Inspector API/UI + auto-recorded `flash_history` & `hardware_snapshots`; L11 `ota/` staging channels (`services/ota_service.py`, `/api/ota/*`) & `scripts/check-meshcore-upstream.py` (MC1–MC7).
- **Phase 3 (Workspace AI v2, Voice & Projection — ✅ Done 2026-12-27):** Multi-client async `VisionBroadcaster` + pre-baked `yolov8n-seg.pt` + rotation/FPS/model settings; visual inventory matching + clickable hotspots + persisted procedures; custom YOLOv8-seg training pipeline (`models/vision/lab_classes.yaml`, `scripts/train-lab-yolo.py`); `voice-service` (`services/voice-service/`) + `"Computer"` intent router (`/api/voice/*`) + Workspace Voice bar; `/projection` fullscreen desk overlay with 3×3 homography solver & interactive 4-corner calibrator (L17 Phase 2).
- **Phase 4 (PCB & 3D Design Stack, §17 — ✅ Done 2026-12-27):** Mechanical dimensions in `controllers.yaml`/`sbcs.yaml` + `design_context/` AI prompt injection; interactive Three.js 3D assembly & enclosure mockup viewer (Wireframe/Lid/Explode/Reset); pure-Python + containerized (`cad-lab`, `kicad-lab`) STL/3MF/OBJ/STEP/SCAD & Gerber/KiCad/Netlist exporters (`services/cad_exporter.py`); 6-site maker upload & revision sync (`services/maker_sites.py`).
- **Phase 5 (EDU Module, Toolchains & Native — ✅ Done 2026-12-27):** Standalone-forkable `modules/edu/` (`capture`, `grading`, `review`, `reporting`, `integration`, `storage`) + EDU Grading tab + 4 `GradebookAdapter` integrations (Google Classroom, Canvas, PowerSchool, Skyward); L7 `rust-embedded-lab` & L8 `rf-lab` containers + toolchain detection; versioned `/api/v1` + OpenAPI 3.1 + `clients/ios-watchos` Swift SDK (`CyberLabKit`, L16).

---

## 8. Quick Reference

| Area | Key doc | Key location |
|------|---------|--------------|
| Lab rules | CONTEXT.md | Repo root |
| T-Beam 1W MeshCore | T-BEAM-1W-FIXES.md, MESHTASTIC-IMPROVEMENTS.md | devices/t_beam_1w/firmware/meshcore/repo/ |
| T-Beam 1W Meshtastic port | DEVELOPMENT_PLAN.md, PROJECT_CONTEXT.md, TBEAM_1W_PINMAP.md | devices/t_beam_1w/firmware/meshtastic/repo/ |
| Dependencies | DEPENDENCY_CHECKLIST.md | devices/t_beam_1w/firmware/meshtastic/repo/docs/ |
| MeshCore roadmap | README “Road-Map / To-Do” | devices/t_beam_1w/firmware/meshcore/repo/README.md |

---

## 16. Cyberdeck Manager (Unified Platform)

**Spec:** [docs/CYBERDECK_MANAGER_SPEC.md](docs/CYBERDECK_MANAGER_SPEC.md)  
**Scaffold:** [docs/cyberdeck_scaffold.md](docs/cyberdeck_scaffold.md)  
**Schema:** [scripts/schema/cyberdeck_schema.sql](scripts/schema/cyberdeck_schema.sql)  
**Device registry seeds:** [registry/devices/](registry/devices/)

The Cyberdeck Manager extends the lab into a **device + firmware + map + flash + hardware lifecycle** platform:

| Area | Status | Notes |
|------|--------|-------|
| Device registry (JSON + DB) | 🟢 Done | `registry/devices/*.json` (20 devices covering every `devices/*/` folder) + `services/registry_service.py` + `/api/registry/*` |
| Firmware registry | 🟢 Done | `registry/firmware/{meshcore,meshtastic,launcher,lumari_watch,flipper_firmware}.json` — upstream, variants, build flags, artifact pattern |
| Map manager (regions, tiles, SD) | 🟢 Done | scripts/map_wizard.py + sd_validator.py; `cyberdeck map list/estimate/validate/sd-validate`; `/api/fleet/map-builds` |
| Flash (USB + SD Launcher) | 🟢 Done | Inventory app: esptool USB flash + UF2/SD launcher detection + `dfu-util`/`openocd` + auto-recorded `flash_history` |
| Hardware inspector | 🟢 Done | `cyberdeck inspect` CLI + Web API (`POST /api/fleet/inspect`) & Debug tab UI + persisted `hardware_snapshots` |
| RF/CAN presets | 🟢 Done | `registry/rf_presets.json` (USA, EU, custom) + `/api/registry/rf-presets`; CAN in schema |
| Multi-user & DB | 🟢 Done | PostgreSQL 16 + Redis 7 in `docker/cyber-lab-compose.yml` + dual-backend `services/fleet_store.py` (SQLite fallback locally) |
| CLI (Typer) + Web | 🟢 Done | `cyberdeck_cli/` Typer app + Flask `/api/fleet/*`, `/api/registry/*`, `/api/ota/*`; `pip install -e .` |
| Docker | 🟢 Done | `docker/cyber-lab-compose.yml` (`web` + `postgres` + `redis`) + `scripts/generate-fs-dev-override.sh`; root `pyproject.toml` |

---

## 17. PCB & 3D Design Stack (AI, Export, Maker Upload)

**Spec:** [docs/PCB_3D_DESIGN_STACK_SPEC.md](docs/PCB_3D_DESIGN_STACK_SPEC.md)

Full AI-aware PCB and 3D-printing design stack: dimension-aware part mock-ups, AI-optimized enclosures, simple 3D preview, export in common formats, optional upload to maker sites with account syncing.

| Area | Status | Notes |
|------|--------|-------|
| Part dimensions in catalog | 🟢 Done | `specs.{length_mm, width_mm, height_mm, footprint, mounting}` added to `inventory/items/{controllers,sbcs}.yaml` and resolved via `cad_exporter.lookup_bom_dimensions()`. |
| Design placements & enclosure_params | 🟢 Done | Extended `DESIGN:` parser, `PUT /api/projects/<id>`, and `GET /api/projects/<id>/geometry` with `placements`, `enclosure_params` (cutouts/holes), and `pcb_outline`. |
| AI context (dimensions + use case) | 🟢 Done | `_build_project_ai_prompt()` injects catalog dimensions, BOM resolved dimensions, `use_case`, and `design_context/<id>.md` excerpts into Project Planning AI. |
| Simple 3D viewer (parts + enclosure) | 🟢 Done | Upgraded Three.js viewer in `projects.js`: translucent walls, toggleable lid, exploded view, wireframe, cutout pads, corner standoffs, green PCB, and color-coded placed BOM primitives. |
| Export: enclosure STL/STEP/3MF/OBJ | 🟢 Done | `GET /api/projects/<id>/export/enclosure?format=md|scad|stl|obj|3mf|step` + `docker/Dockerfile.cad-lab` (OpenSCAD). |
| Export: PCB Gerber/ODB++/netlist | 🟢 Done | `GET /api/projects/<id>/export/pcb?format=gerber|kicad|netlist` (RS-274X Gerber + Excellon drill ZIP, KiCad 8 project ZIP, KiCad S-expression `.net`) + `docker/Dockerfile.kicad-lab`. |
| Maker site upload + account sync | 🟢 Done | `services/maker_sites.py` + `/api/maker-sites*` + `/api/projects/<id>/{upload-to,maker-links}` supporting JLCPCB, PCBWay, OSH Park, Printables, Thingiverse, Thangs with masked credentials. |

Phases: (1) Data & AI, (2) 3D preview, (3) Export formats, (4) Maker upload. See spec for API and artifact paths.

---

**Repository:** `https://github.com/athompson36/cyber-lab`
