# Agent Frontend Context: Rooms, Screens & UI Guidance

**Purpose:** Guidance for the Cyber Lab web UI: where things are, which API each screen uses, and how to add to it.

## 1. Entry & layout

- **Single page:** `inventory/app/templates/index.html` (extends `base.html`) holds only the frame: top bar (`#plug` shows the plugged-in board, `#find` opens Find or ask), the rail (`#rail`) and `#main`.
- **Script:** `inventory/app/static/js/app.js` (`<script type="module">`) reads the address after `#/` and draws that screen into `#main`. Each screen is a module in `static/js/modules/` that exports `view(el, rest)` and may return a cleanup function.
- **Styles:** `static/css/style.css` imports four partials: `base` (colors, type, frame), `controls` (buttons, fields, lists, dialogs), `rooms` (one-off pieces), `phone` (narrow screens). Colors are variables at the top of `base.css`.

## 2. Where everything is

| Address | Name on screen | Module | Main API |
|---|---|---|---|
| `#/boards` | Boards (opening screen) | `boards.js` | `/api/flash/ports`, `/api/fleet/flash-history` |
| `#/boards/install` | Install software | `install.js` | `/api/flash/artifacts`, `/download-release`, `/backup`, `/flash` |
| `#/boards/backups` | Backups, Put it back | `backups.js` | `/api/flash/backup`, `/restore`, `/file` |
| `#/boards/build` | Build | `build.js` | `/api/flash/build/*`, `/patches` |
| `#/boards/region` | Region and name | `region.js` | `/api/config-wizard/*` |
| `#/boards/watch` | Watch it run (serial messages) | `watch.js` | `/api/debug/serial/*`, `/api/fleet/inspect` |
| `#/boards/wake` | Wake up a board (BOOT and RESET) | `boards.js` | `/api/flash/ports?detect=1` |
| `#/boards/add` | Add a board | `add_board.js` | `/api/devices/*` |
| `#/bench` | Bench (camera, steps, voice) | `bench.js` | `/api/workspace/*`, `/api/projection/*` |
| `#/parts` | Parts | `parts.js` | `/api/items` |
| `#/projects/<id>/<tab>` | Projects: Plan, Parts, Wiring, Case and board, Make it | `projects.js`, `case3d.js` | `/api/projects/*` |
| `#/class` | Class | `classroom.js` | `/api/edu/*` |
| `#/settings/<page>` | Settings: The assistant, Voice, Bench camera, This server, Updates, Class | `settings.js` | `/api/settings/*`, `/api/docker/*`, `/api/voice/*` |

Find or ask opens from the top bar on every screen (`ask.js`).

## 3. Shared pieces

- `state.js`: which board is plugged in (`lab`, `plugged()`). Boards are remembered by hardware number (MAC), never by port.
- `work.js`: anything that reads or writes a board goes through `run()`. It runs one job at a time, checks the board hasn't been swapped, and stops if a step fails.
- `ui.js`: buttons, rows, fields, dialogs, `bind()` (buttons carry `data-do`), `sure()` for "are you sure?".
- `utils.js`: `html` escapes every value by default; `api()` throws a readable error; `stream()` reads SSE.
- `words.js`: plain names for boards, software, jobs and errors.

## 4. Adding to it

- New screen: export `view(el, rest)` from a module, add it to `SCREENS` in `app.js`, and add the file to the list in `static/sw.js` (and raise its `CACHE` version).
- Anything that replaces or deletes something asks first with `sure()`.
- Buttons are at least 44 px. Check at 390 px wide as well.
