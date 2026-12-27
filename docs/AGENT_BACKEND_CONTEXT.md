# Agent Backend Context — Flask App, Routes & Services

**Purpose:** Guidance for the inventory Flask backend: routes, config, services, and what is acceptable when advising or implementing API or server logic.

---

## 1. Overview

- **App:** [inventory/app/app.py](../inventory/app/app.py) (`create_app()` factory). Run locally from **repo root:** `python inventory/app/app.py` (port **5050**), or in production via `gunicorn -c inventory/app/gunicorn.conf.py app:app`.
- **Blueprints (`inventory/app/routes/`):** `inventory`, `settings`, `docker`, `workspace`, `devices`, `config_wizard`, `maps`, `debug`, `flash`, `fleet`, `ota`, `voice`, `projection`, `edu`, `api_v1`, `projects`.
- **Services (`inventory/app/services/`):** `db` (request-scoped SQLite via `g` + `teardown_appcontext`), `inventory_store` (bidirectional YAML ↔ SQLite sync), `fleet_store` (PostgreSQL 16 / SQLite dual-backend lifecycle store + Redis check), `registry_service` (validated unified device/firmware/RF loader), `ota_service` (beta/stable channels, SHA-256 manifests, promote & rollback), `voice_router` (`"Computer"` wake-word intent engine + Redis pub/sub), `projection_service` (pure-Python 3×3 camera→projector homography + desk annotations), `cad_exporter` (dimension resolution + SCAD/STL/3MF/OBJ/STEP + KiCad/Gerber/Netlist), `maker_sites` (6-site maker upload & revision links), `ai_client`, `docker_ops` (allowlisted lab containers), `workspace_state` (async `VisionBroadcaster` + inventory matching + persisted procedures), `build_jobs` (async SSE container builds).
- **Config:** [inventory/app/config.py](../inventory/app/config.py) — REPO_ROOT, DB path, path_settings, AI settings, FLASH_DEVICES, PROJECT_PROPOSALS_DIR, BUILD_CONFIG, optional `CYBER_LAB_API_TOKEN`.
- **REPO_ROOT:** From env `REPO_ROOT` or parent of `inventory/app`. Used for DB path, artifacts, docs, scripts.

---

## 2. Routes by group

### Settings

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/settings/ai | AI API key (masked), model, base_url. |
| POST   | /api/settings/ai | Body: api_key?, model?, base_url?. Stored in artifacts/ai_settings.json. |
| GET    | /api/settings/paths | docker_container, frontend_path, backend_path, database_path, mcp_server_path. |
| POST   | /api/settings/paths | Body: same keys (all optional). Stored in artifacts/path_settings.json. Database path used on next start. |

### Items (inventory DB)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/items | Query: q?, category?, limit?. Returns { items, total }. |
| GET    | /api/items/<item_id> | Single item or 404. |
| GET    | /api/categories | List of category names from DB. |

### Docker

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/docker/status | docker_available, docker_message, images (lab-related). |
| GET    | /api/docker/containers | List of lab containers: id, name, image, state, status. 503 if Docker unavailable. |
| POST   | /api/docker/containers/<container_id>/<action> | action: start \| stop \| restart. Returns success/error. |
| GET    | /api/docker/tools | Lab tools (inventory-web, mcp-server, platformio-lab, etc.) and availability. |

### Devices (add-device wizard and agent)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/devices/catalog | Optional ?vendor=, ?q=. Returns vendors, devices (with already_in_lab), existing_ids. |
| POST   | /api/devices/scaffold | Body: device_id, name, vendor?, mcu?, doc_links? (datasheet, schematic, firmware_repos), **install_sdk?** (default true). Creates devices/<id>/ and registry; if install_sdk and catalog has sdk, runs PlatformIO platform install. Response may include sdk_message, paths.sdk_install_error. |
| GET    | /api/devices/<device_id>/sdk | SDK metadata for AI/tools: device_id, platform_id, install_type, path, docs_hint (e.g. devices/<id>/notes/SDK_AND_TOOLS.md). 404 if device has no SDK in catalog. |
| GET    | /api/devices/<device_id>/structure | Returns device_dir, docs_dir, naming conventions, allowed_doc_types, existing_docs. Use before fetch-doc to know where files go. |
| POST   | /api/devices/fetch-doc | Body: device_id, url, doc_type (datasheet\|schematic\|manual\|reference\|other), optional suggested_filename. Downloads to devices/<id>/docs/ with correct naming. |
| GET    | /api/agent/device-search | Query: q=, max_results? (default 10). Web search for device content (datasheets, schematics). Returns results (title, url, snippet). Requires duckduckgo-search. |

### Map

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/map/regions | Regions and map sources for tile wizard. |
| GET    | /api/map/estimate | Query: region, min_zoom?, max_zoom?. Tile count/size estimate. |

### Flash / backup

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/flash/ports | List serial ports. ?detect=1 for chip detection. |
| GET    | /api/flash/devices | Supported devices (from config.FLASH_DEVICES). |
| GET    | /api/flash/artifacts | Firmware/backup files for dropdowns. |
| POST   | /api/flash/backup | Body: port, device_id, backup_type (full \| app \| nvs). |
| POST   | /api/flash/restore | Body: port, file (path under artifacts or upload). |
| POST   | /api/flash/flash | Body: port, file. |

### Projects (file-based proposals)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/projects | List proposals (id, title, updated_at). |
| POST   | /api/projects | Body: title?, description?, parts_bom?, conversation?. Creates JSON file. |
| GET    | /api/projects/<id> | Full proposal. |
| PUT    | /api/projects/<id> | Update proposal. |
| GET    | /api/projects/<id>/check-inventory | BOM vs inventory DB. |
| GET    | /api/projects/<id>/bom/digikey | CSV. |
| GET    | /api/projects/<id>/bom/mouser | CSV. |
| GET    | /api/projects/<id>/export/pinout | CSV. |
| GET    | /api/projects/<id>/export/wiring | CSV. |
| GET    | /api/projects/<id>/export/schematic | Markdown. |
| GET    | /api/projects/<id>/export/enclosure | Export enclosure (`?format=md|scad|stl|obj|3mf|step`, default `md`). |
| GET    | /api/projects/<id>/export/pcb | Export PCB package (`?format=gerber|kicad|netlist`, default `gerber`). |
| GET    | /api/projects/<id>/geometry | Resolved 3D `enclosure_params`, `pcb_outline`, and placed BOM parts. |
| GET    | /api/maker-sites | List supported PCB/3D maker sites with masked account status. |
| POST   | /api/maker-sites/<site_id>/config | Store optional username/token in `artifacts/maker_sites.json`. |
| GET/POST/DELETE | /api/projects/<id>/maker-links[/<link_id>] | Manage published project URLs and revision links. |
| POST   | /api/projects/<id>/upload-to | Package site-specific Gerber/3MF/STL export and return download + upload URLs. |
| POST   | /api/projects/ai | Body: message, project_id?. Returns reply, suggested_bom, suggested_design. |
| POST   | /api/projects/ai/stream | Same; SSE stream. |

### Device configuration wizard

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/config-wizard/context | Devices (with compatible_firmware), firmware_targets, rf_presets. |
| GET    | /api/config-wizard/presets | Query: device_id, firmware. List saved presets. |
| POST   | /api/config-wizard/presets | Body: device_id, firmware, preset_name, options. Save preset to devices/<id>/configs/<firmware>/. |
| GET    | /api/config-wizard/presets/<name> | Query: device_id, firmware. Load one preset. |
| POST   | /api/config-wizard/chat | Body: message, step?, device_id?, firmware?, options?. AI assist with wizard state. |

### AI & setup

| Method | Path | Description |
|--------|------|-------------|
| POST   | /api/ai/query | Body: query. Keyword match + optional OpenAI re-rank. |
| POST   | /api/ai/query/stream | Same; SSE stream. |
| POST   | /api/setup/chat | Body: message, history?. System prompt from docs/AGENT_SETUP_CONTEXT.md. Returns { reply }. |

### Updates

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/updates | GitHub latest releases for firmware (Meshtastic, MeshCore, etc.). |

### Fleet, Registry & Hardware Inspector (`routes/fleet.py`)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/registry/devices | All 20 validated devices from `registry/devices/*.json`. |
| GET    | /api/registry/devices/<device_id> | Single registry device definition. |
| GET    | /api/registry/firmware | All validated firmware targets from `registry/firmware/*.json`. |
| GET    | /api/registry/rf-presets | Regional RF compliance presets. |
| GET    | /api/registry/validate | Cross-check `registry/` vs `devices/*/` contract. |
| GET    | /api/fleet/status | Fleet DB backend (`postgres`/`sqlite`), table counts, and Redis connectivity. |
| POST   | /api/fleet/sync-registry | Upsert `registry/` JSONs into Fleet DB. |
| GET    | /api/fleet/flash-history | Audit trail of flash/restore/backup events (`?device_id=&limit=`). |
| GET    | /api/fleet/snapshots | Saved hardware inspection snapshots (`?device_id=&limit=`). |
| POST   | /api/fleet/inspect | Probe connected board (`esptool chip-id` + `flash-id`) and save snapshot. |
| GET/POST | /api/fleet/map-builds | List or record offline map tile builds. |

### OTA Channels & Upstream Tracker (`routes/ota.py`)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/ota/channels | Active `beta`/`stable` release manifests and history (`ota/channels.json`). |
| POST   | /api/ota/stage | Stage `.bin` from `artifacts/` into `ota/<channel>/` with SHA-256 manifest. |
| POST   | /api/ota/promote | Verify SHA-256 and promote release (e.g. `beta` → `stable`). |
| POST   | /api/ota/rollback | Non-destructive rollback to previous verified version. |
| GET    | /api/ota/upstream-status | Submodule commits, overlay patch apply checks, and MC1–MC7 status (`?offline=1`). |

### Workspace AI v2, Voice Copilot & Projection (`routes/{workspace,voice,projection}.py`)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/workspace/status | `VisionBroadcaster` live FPS/subscriber stats + active model & settings. |
| GET/POST | /api/workspace/settings | Persisted camera `device`, `rotation_deg` (`0/90/180/270`), `target_fps`, `confidence`, `model_path`. |
| GET    | /api/workspace/models | Built-in and custom `.pt` YOLOv8-seg models discovered under `models/vision/`. |
| GET/POST | /api/workspace/procedures | List or save persisted step-by-step procedures (`artifacts/workspace_procedures.json`). |
| POST/DELETE | /api/workspace/procedures/<id>[/activate] | Switch active procedure or delete a saved procedure. |
| GET    | /api/voice/status | Voice copilot config, Redis status, and supported intents. |
| GET/POST | /api/voice/config | Configure wake word (`computer`), mode (`hybrid`/`text`/`voice`), TTS, Whisper model. |
| POST   | /api/voice/command | Route `"Computer, ..."` command through vision/procedure/inventory/projection/fleet intents. |
| GET    | /api/voice/history | Recent voice transcripts & spoken replies. |
| GET    | /projection | Fullscreen dark-canvas desk projection overlay + interactive 4-corner calibrator. |
| GET    | /api/projection/state | Homography-transformed detections, active procedure step, and annotations. |
| POST   | /api/projection/calibrate | Compute & persist 3×3 homography from 4 camera/projector corner pairs. |
| POST   | /api/projection/highlight | Toggle projection enabled, theme (`cyber-green`/`amber`/`high-contrast`), or highlight keyword. |
| POST/DELETE | /api/projection/annotations | Add (projector or camera space) or clear pin/part callout markers. |
| GET    | /api/projection/stream | Live SSE feed for `/projection`. |

### EDU Teacher Module (`routes/edu.py` -> `modules/edu/`)

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | /api/edu/assignments | List or create rubric-backed EDU assignments. |
| GET/POST | /api/edu/assignments/<id>/submissions | List or upload/capture & pre-grade student submission (archives `original.jpg`, `graded_overlay.png`, `grading.json`). |
| GET    | /api/edu/assignments/<id>/submissions/<sid>/files/<name> | Retrieve archived `original.jpg`, `graded_overlay.png`, or `grading.json`. |
| POST   | /api/edu/assignments/<id>/submissions/<sid>/review | Apply teacher review (`pending`/`approved`/`modified`/`rejected`) & question overrides. |
| GET    | /api/edu/assignments/<id>/analytics | Class average, median, most-missed questions, error trends, legibility. |
| GET    | /api/edu/assignments/<id>/export | Download assignment report (`?format=csv|json|pdf`). |
| GET    | /api/edu/students/<student_id>/analytics | Student trend, strengths/weaknesses, legibility across assignments. |
| GET/POST | /api/edu/gradebooks[/<provider>/{config,sync,push}] | `GradebookAdapter` integrations (Google Classroom, Canvas, PowerSchool, Skyward; push requires `confirmed: true` + teacher review). |

### Versioned Companion API (`routes/api_v1.py`, prefix `/api/v1`)

| Method | Path | Description |
|--------|------|-------------|
| GET    | /api/v1/health | Versioned health & capability flags. |
| GET    | /api/v1/openapi.json | OpenAPI 3.1 specification for native Swift / external clients. |
| GET    | /api/v1/summary | Compact single-roundtrip snapshot for watchOS & iOS dashboards. |
| GET    | /api/v1/devices[/<id>] | Unified device registry endpoints. |
| GET    | /api/v1/inventory | Searchable hardware inventory (`?q=&category=&limit=`). |
| POST   | /api/v1/chat | Unified voice/text companion AI chat routing (`voice`/`text`/`hybrid`). |
| GET    | /api/v1/fleet/status, /api/v1/ota/channels | Fleet & OTA monitoring. |

---

## 3. Services (modules)

- **flash_ops** — backup_flash, restore_flash, flash_firmware, list_serial_ports, list_artifacts_and_backups, get_flash_devices. Uses config.FLASH_DEVICES, REPO_ROOT.
- **project_ops** — list_proposals, load_proposal, save_proposal, check_bom_against_inventory, bom_csv_digikey, bom_csv_mouser. Uses PROJECT_PROPOSALS_DIR and DB connection for BOM check.
- **map_ops** — wizard_list_regions, wizard_estimate. Uses regions/ and scripts/map_tiles.
- **config** — get_database_path, get_path_settings, save_path_settings, get_openai_api_key, get_openai_model, get_openai_base_url, save_ai_settings.

---

## 4. Acceptable patterns

- **DB access:** Use `services.db.get_db()` (auto-closed via `teardown_appcontext`; use `standalone_db()` inside SSE streaming generators). Mutations to catalog items go through `services/inventory_store.py` so YAML and SQLite stay in sync.
- **Errors:** Return JSON with error key and appropriate HTTP status (400, 404, 503). Docker endpoints degrade to 503 when Docker is unavailable.
- **IDs:** Container IDs and proposal IDs sanitized (alphanumeric, hyphen, underscore) where used in subprocess or paths.
- **Streaming:** SSE for /api/ai/query/stream, /api/projects/ai/stream; use stream_with_context and Cache-Control: no-cache.

---

## 5. When to use this context

- User asks how to **add an API**, **change a route**, or **where a feature is implemented**.
- Implementing **new endpoints** or **backend logic** — follow existing route grouping and config usage.
- Questions about **settings storage**, **path overrides**, or **AI/setup chat** backend behavior.
