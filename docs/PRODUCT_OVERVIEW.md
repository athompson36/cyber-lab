# Cyber-Lab — Local-First Hardware Lab, Firmware Forge & Vision Workbench

<p align="center">
  <img src="../inventory/app/static/icons/icon-512.png" alt="Cyber-Lab App Icon" width="144" />
</p>

**Version:** `v1.0.0-beta.1` · **Channel:** FS-Tech Closed Beta · **License:** Perpetual Self-Hosted Lab + Source + SDK

Cyber-Lab is a local-first, containerized embedded hardware laboratory organized into **five focused rooms** (**Boards, Bench, Parts, Projects, Class**) plus **Settings**, **Find/Ask**, and a fullscreen **`/projection`** desk overlay — unifying **hardware inventory tracking**, **multi-toolchain firmware builds**, **safe USB/OTA device flashing**, **Project Planning with 2D PCB + 100% offline 3D Three.js CAD & STL/STEP/KiCad export**, **Bench Vision + Voice Copilot**, **4-Corner Homography Desk Projection**, **Fleet/Registry Telemetry**, and a **Class Teacher Grading Edition**.

---

## Live Application Screenshots

| View | Preview |
|---|---|
| **Parts Room — Hardware Catalog & YAML ↔ SQLite Sync** | ![Parts Room](screenshots/01-inventory-catalog.png) |
| **Boards Room — Plug-and-Play Flashing, Backups & Multi-Toolchain Builds** | ![Boards Room](screenshots/02-flash-firmware-build.png) |
| **Projects Room — Offline Three.js Exploded 3D Case CAD & 2D PCB Layout** | ![Projects 3D CAD & PCB](screenshots/03-projects-3d-cad-pcb.png) |
| **Bench Room — Vision Detection, Step Procedures & Voice Copilot** | ![Bench Vision & Voice](screenshots/04-workspace-ai-voice.png) |
| **Settings → This Server — Toolchains, Health, Access Key & Patch Status** | ![Settings This Server](screenshots/05-debug-fleet-ota.png) |
| **Class Room — Rubric Pre-Grading, Numeric Verification & Teacher Review** | ![Class Teacher Grading](screenshots/06-edu-teacher-grading.png) |
| **Fullscreen `/projection` Desk Overlay & 4-Corner Homography Calibration** | ![Projection Desk Overlay](screenshots/07-projection-desk-overlay.png) |

---

## Core Capability Suites

### 1. Hardware Inventory & YAML ↔ SQLite Bidirectional Sync
- **62+ curated lab parts** across MCUs, LoRa transceivers, displays, sensors, audio modules, and enclosures stored in human-readable `inventory/items/*.yaml` synced automatically with SQLite (`inventory/inventory.db`) and optional PostgreSQL (`DATABASE_URL`).
- Full-text search, category/manufacturer filtering, datasheet analysis, AI-assisted component discovery, and one-click BOM transfer into Project Planning.
- **20-device Hardware Registry (`devices/registry.yaml`)** covering ESP32, ESP32-S3, ESP32-C3, Teensy 4.1, Arduino, Raspberry Pi 5/4/Zero 2W, Pico/RP2040, RP2350, STM32, nRF52, and LoRa Mesh nodes (LilyGO T-Beam 1W, Heltec V3, T-Deck Plus, M5Stack CoreS3, Seeed XIAO, etc.).

### 2. Multi-Toolchain Firmware Forge & Flashing Pipeline
- **6 Containerized Build Environments** (`Dockerfile.*`): PlatformIO (`pio`), ESP-IDF (`esp-idf`), Arduino CLI (`arduino`), Teensy/Pico (`teensy`), **Embedded Rust** (`rust-embedded-lab` with `probe-rs` / `espflash`), and **RF & SDR Lab** (`rf-lab` with `rtl_433` / `gqrx` / `urh`).
- Full internal `esptool` USB backup, restore, flash (automatic binary-content address detection preventing bootloader overwrites, QIO 16MB handling for LilyGO T-Beam 1W, and MAC verification before build-and-flash), patch injection, and host serial monitor.
- Unified **Fleet Telemetry & OTA Release Manager** with `stable` / `beta` / `nightly` firmware update channels (`services/fleet_store.py`).

### 3. Project Planning, 2D PCB Canvas, 3D Three.js Assembly & Maker Bridge
- AI-assisted hardware project proposals with structured BOM costing, pinout matrices, wiring nets, and enclosure geometry.
- **Live 2D PCB Layout Canvas** with interactive drag/rotate footprints and netlist connectivity.
- **Interactive Offline 3D Three.js Assembly Viewer** (locally vendored Three.js + OrbitControls with orbit, wireframe, lid toggle, exploded view, live outer-dimension readouts) plus parametric **STL / STEP / OpenSCAD / KiCad / Gerber / Pick-and-Place** exports.
- Direct Maker Site integration for **JLCPCB**, **PCBWay**, **OSH Park**, **Printables**, **Thingiverse**, and **MakerWorld**.

### 4. Workspace AI v2, Vision Hotspots & Desk Projection (`/projection`)
- **Workspace AI v2**: Real-time camera frame broadcaster, YOLO/vision component detection, step-by-step persisted lab procedures, hotspot callouts, and conversational Voice Copilot (`"Computer, what components do you see?"`).
- **4-Corner Homography Desk Projection (`/projection`)**: Calibrate an overhead projector onto a physical electronics workbench to project live pinouts, GPIO callouts, and step highlights directly onto real boards.

### 5. Class — EDU Teacher Grading Edition (`modules/edu/`)
- Structured rubric authoring with per-question keywords, numeric value verification, topics, and point scales.
- Automated submission parsing & provisional scoring, **human-in-the-loop teacher review** (`approved` / `modified` / `rejected` with per-question overrides and notes), topic mastery & weak-spot analytics, and **Gradebook readiness tracking** for **Google Classroom**, **Canvas LMS**, **PowerSchool**, and **Skyward** (CSV, JSON, and PDF exports).

### 6. Versioned REST API v1, OpenAPI 3.1, MCP Server & Apple Companion SDK
- **16 modular Flask Blueprints** exposing versioned `/api/v1/*` endpoints and live OpenAPI 3.1 schema (`/api/v1/openapi.json`).
- **Node 22 / TypeScript MCP Server (`mcp-server/`)** for seamless AI coding agent integration with inventory, device registry, projects, and firmware builds.
- **Native Swift `CyberLabKit` (`clients/ios-watchos/`)** for iOS & watchOS lab companion apps, bundled with the Concept 1 `AppIcon.appiconset` (1024×1024).

---

## Quick Start

### Option A — Native Windows 10/11 x64 Desktop App (Zero Dependencies)
Download from the FS-Tech Downloads Vault (`https://fs-tech.io/account?tab=downloads`):
- **Guided Setup Wizard:** `Cyber-Lab-1.0.0-beta.1-Windows-x64-Setup.exe` (NSIS Modern UI 2)
- **Enterprise MSI:** `Cyber-Lab-1.0.0-beta.1-Windows-x64.msi` (`msiexec /i ... /qn` silent deploy)
- **Portable Zero-Install Archive:** `Cyber-Lab-1.0.0-beta.1-Windows-x64-Portable.zip` (unzip & launch `CyberLab.exe`)

Includes native Rust Win32 host (`CyberLab.exe`), embedded Python 3.12 x64 (Flask, Waitress, `esptool`, `pySerial`, `PyYAML`, `pypdf`, `Pillow`), bundled Node.js x64 + MCP Server (`cyber-lab-mcp.cmd`), and writable per-user storage under `%LOCALAPPDATA%\FS-Tech\Cyber-Lab\` (or `.\data\` in Portable mode).

### Option B — Docker Compose (Recommended for Self-Hosted Linux / macOS Lab)
```bash
docker compose up -d --build
# Open http://localhost:5050
```

### Option C — Local Python + Virtualenv
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r inventory/app/requirements.txt
python inventory/scripts/build_db.py
python inventory/app/app.py
# Open http://127.0.0.1:5050
```

### Option D — MCP Server (for AI Agents / Claude / Antigravity / Cursor)
```bash
cd mcp-server && npm install && npm run build
node dist/index.js
```

---

## Verification & Quality Baseline (`v1.0.0-beta.1`)
- **71 automated unit & integration tests** across inventory, BOM merge, bootloader flash address safety, MAC swap protection, EDU numeric grading, API v1 + OpenAPI, Fleet DB + OTA, Project 3D/CAD/Maker exports, Workspace AI v2, Projection Homography, Device Registry, and Native Windows runtime/packaging (`70 passed, 1 skipped, 0 warnings` under `-W error`).
- **Native Windows x64 Desktop Build:** Rust PE32+ GUI executable (`CyberLab.exe`) compiled via `cargo-xwin` (`x86_64-pc-windows-msvc`), verified NSIS Setup Wizard (`.exe`), WiX Enterprise MSI (`.msi`), and Portable Archive (`.zip`).
- **TypeScript strict type-check & production build** passing cleanly on `mcp-server/`.
- **PWA Offline Support**: Service Worker (`lab-v9`), `manifest.json`, locally vendored Three.js + Inter font, and full Concept 1 icon set (`favicon.ico`, `32px`, `48px`, `180px`, `192px`, `512px`, and `1024px` iOS/watchOS asset catalog).
