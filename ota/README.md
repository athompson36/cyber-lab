# OTA Staging Channels (L11)

Staged firmware deployment channels for Cyber-Lab node fleets.

## Layout

```
ota/
├── channels.json                          # Active release pointers, SHA-256 checksums, rollback history
├── beta/
│   └── <device>/<firmware>/<version>/     # Beta channel staged binaries + manifest.json
└── stable/
    └── <device>/<firmware>/<version>/     # Promoted stable binaries + manifest.json
```

## Policy

- Every staged binary is copied from `artifacts/` (which remain untouched and immutable per `CONTEXT.md` Rule #5) and hashed with **SHA-256**.
- Promotion (`beta` → `stable`) re-verifies the SHA-256 checksum before publishing.
- Rollback switches the active pointer back to `previous_version` without deleting any binaries.

## API Endpoints

- `GET /api/ota/channels` — View active channel manifests and history.
- `POST /api/ota/stage` — Stage an artifact `.bin` into `beta` or `stable`.
- `POST /api/ota/promote` — Promote a verified release (`beta` → `stable`).
- `POST /api/ota/rollback` — Roll back a channel to its previous verified version.
- `GET /api/ota/upstream-status` — Inspect submodule commits, overlay patch compatibility, and MeshCore MC1–MC7 tracking.
