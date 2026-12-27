# Ensure lab services (auto-start)

**Script:** `ensure-lab-services.sh` — Rebuilds lab Docker images and runs `docker compose up -d` for the inventory app. Safe to run at login or on demand.

**MCP tool:** Use the **ensure_lab_services** tool from the cyber-lab MCP server to do the same from Cursor (rebuild + up). If the MCP runs in Docker without the host Docker socket, run the script on the host instead.

## Auto-start at login (macOS)

1. Edit `com.fstech.ensure-lab-services.plist` and replace `/Users/andrew/Documents/fs-tech/cyber-lab` with your repo root path in both `ProgramArguments` (script path) and `WorkingDirectory`.
2. Copy the plist into LaunchAgents and load it:
   ```bash
   cp scripts/com.fstech.ensure-lab-services.plist ~/Library/LaunchAgents/
   launchctl load ~/Library/LaunchAgents/com.fstech.ensure-lab-services.plist
   ```
3. On next login (or immediately), the job runs once: rebuilds images, then starts the inventory app container. Logs: `/tmp/ensure-lab-services.log` and `/tmp/ensure-lab-services.err`.

To disable: `launchctl unload ~/Library/LaunchAgents/com.fstech.ensure-lab-services.plist`
