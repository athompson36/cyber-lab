# Cyber-Lab Native iOS & watchOS Companion SDK (`CyberLabKit` — L16)

Swift Package targeting **iOS 17+**, **watchOS 10+**, and **macOS 14+** backed by Cyber-Lab's versioned `/api/v1` REST API (`GET /api/v1/openapi.json`).

## Usage in Xcode

1. Add `clients/ios-watchos` as a local Swift Package in your iOS + watchOS Xcode project.
2. Configure `CyberLabClient` pointing at your `fs-dev` host (plus optional `CYBER_LAB_API_TOKEN`):
   ```swift
   let lab = CyberLabClient(
       baseURL: URL(string: "http://192.168.4.100:5050/api/v1")!,
       apiToken: ProcessInfo.processInfo.environment["CYBER_LAB_API_TOKEN"]
   )
   let summary = try await lab.summary()
   let reply = try await lab.sendChat("Computer, what components do you see?", mode: "voice", source: "watchos")
   ```

## Versioned Endpoints

- `GET /api/v1/health` — Backend readiness & capability flags
- `GET /api/v1/summary` — Single-roundtrip watchOS complication & iOS dashboard snapshot
- `GET /api/v1/devices` / `/devices/<id>` — Unified 20-device registry
- `GET /api/v1/inventory?q=...` — Hardware inventory lookup
- `POST /api/v1/chat` — Unified voice + text AI chat (`voice`, `text`, `hybrid`)
- `GET /api/v1/fleet/status` & `GET /api/v1/ota/channels` — Fleet & OTA monitoring
- `GET /api/v1/openapi.json` — OpenAPI 3.1 contract
