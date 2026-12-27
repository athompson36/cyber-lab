"""Docker daemon status, lab image discovery, and allowlisted container lifecycle controls."""
from __future__ import annotations

import subprocess

from config import REPO_ROOT

DOCKER_LAB_NAMES = {
    "cyber-lab-web",
    "cyber-lab-voice",
    "app-inventory",
    "inventory-app",
    "cyber-lab-mcp",
    "platformio-lab",
    "esp-idf-lab",
    "rust-embedded-lab",
    "rf-lab",
    "cad-lab",
    "kicad-lab",
    "inventory",
    "mcp",
    "platformio",
    "idf",
    "web",
}


def docker_available() -> tuple[bool, str]:
    """Return (ok, message_or_version)."""
    try:
        out = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode == 0 and out.stdout.strip():
            return True, out.stdout.strip()
        return False, "Docker not running or not installed"
    except FileNotFoundError:
        return False, "Docker not installed"
    except subprocess.TimeoutExpired:
        return False, "Docker timeout"
    except Exception as e:
        return False, str(e)


def docker_images() -> list[str]:
    """Return list of repo:tag for lab-related images."""
    try:
        out = subprocess.run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode != 0:
            return []
        all_images = [line.strip() for line in out.stdout.strip().splitlines() if line.strip()]
        wanted = {"cyber-lab-mcp", "cyber-lab-web", "cyber-lab-voice", "inventory-app", "app-inventory", "platformio-lab", "esp-idf-lab", "rust-embedded-lab", "rf-lab", "cad-lab", "kicad-lab"}
        return [img for img in all_images if img.split(":")[0] in wanted]
    except Exception:
        return []


def docker_containers() -> list[dict[str, str]]:
    """Return list of lab-related containers: id, name, image, state, status."""
    try:
        out = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.ID}}\t{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Status}}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if out.returncode != 0:
            return []
        result = []
        for line in out.stdout.strip().splitlines():
            if not line.strip():
                continue
            parts = line.split("\t", 4)
            if len(parts) < 5:
                continue
            cid, names, image, state, status = parts[0], parts[1], parts[2], parts[3], parts[4]
            image_base = image.split(":")[0] if image else ""
            name_lower = (names or "").lower()
            if image_base not in DOCKER_LAB_NAMES and not any(n in name_lower for n in ("inventory", "cyber-lab", "platformio")):
                continue
            result.append({
                "id": cid,
                "name": names or cid[:12],
                "image": image or "—",
                "state": state,
                "status": status,
            })
        return result
    except Exception:
        return []


def docker_container_action(container_id: str, action: str) -> tuple[bool, str]:
    """Run docker start/stop/restart on an allowed Cyber-Lab container. Returns (success, message)."""
    if action not in ("start", "stop", "restart"):
        return False, "Invalid action"
    if not container_id or not container_id.strip():
        return False, "Container ID required"
    safe_id = "".join(c for c in container_id.strip() if c.isalnum() or c in "-_")
    if not safe_id:
        return False, "Invalid container ID"
    allowed = docker_containers()
    matched = next(
        (c for c in allowed if c["id"] == safe_id or c["name"] == safe_id or c["id"].startswith(safe_id)),
        None,
    )
    if not matched:
        return False, "Refused: container is not a managed Cyber-Lab container"
    try:
        out = subprocess.run(
            ["docker", action, matched["id"]],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if out.returncode == 0:
            return True, f"Container {action} initiated."
        return False, (out.stderr or out.stdout or f"Exit {out.returncode}").strip()[:500]
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except FileNotFoundError:
        return False, "Docker CLI not available"
    except Exception as e:
        return False, str(e)[:500]


def docker_status_message(ok: bool, msg: str) -> str:
    """If Docker unavailable and app likely in container, return a clearer message."""
    if ok:
        return msg
    if REPO_ROOT == "/workspace":
        return "Unavailable (app in container; mount host Docker socket to see status)"
    return msg


def get_docker_tools() -> dict:
    """Return lab tools (Docker images, scripts, APIs) and availability status."""
    ok, _ = docker_available()
    images = docker_images() if ok else []
    image_names = {img.split(":")[0] for img in images}

    tools = [
        {
            "id": "inventory-web",
            "name": "Inventory web app",
            "description": "This UI: search, AI query, updates, Docker status & tools.",
            "type": "app",
            "available": True,
            "command": "python inventory/app/app.py or docker compose -f docker/cyber-lab-compose.yml up -d (image: cyber-lab-web)",
        },
        {
            "id": "mcp-server",
            "name": "MCP server (Cursor)",
            "description": "Project context, roadmap, devices, inventory, firmware index. Stdio transport for Cursor.",
            "type": "docker",
            "available": "cyber-lab-mcp" in image_names,
            "command": "docker run --rm -i -v REPO:/workspace -e CYBER_LAB_REPO_ROOT=/workspace cyber-lab-mcp",
            "build": "docker compose -f mcp-server/docker-compose.yml build",
        },
        {
            "id": "platformio-lab",
            "name": "PlatformIO / build image",
            "description": "ESP32, Arduino, Teensy, ARM. Build firmware in container.",
            "type": "docker",
            "available": "platformio-lab" in image_names,
            "command": "docker run --rm -v REPO:/workspace -w /workspace platformio-lab pio run -e ENV",
            "build": "docker build -t platformio-lab -f docker/Dockerfile .",
        },
        {
            "id": "esp-idf-lab",
            "name": "ESP-IDF / build image",
            "description": "ESP-IDF native, LVGL (e.g. Lumari Watch). Build with idf.py in container.",
            "type": "docker",
            "available": "esp-idf-lab" in image_names,
            "command": "docker run --rm -v REPO:/workspace -w /workspace esp-idf-lab idf.py build",
            "build": "docker build -t esp-idf-lab -f docker/Dockerfile.esp-idf-lab .",
        },
        {
            "id": "rust-embedded-lab",
            "name": "Rust Embedded / build image (L7)",
            "description": "PineTime, nRF52840, Embassy, Cortex-M & RISC-V firmware builds.",
            "type": "docker",
            "available": "rust-embedded-lab" in image_names,
            "command": "docker run --rm -v REPO:/workspace -w /workspace rust-embedded-lab cargo build --release",
            "build": "docker build -t rust-embedded-lab -f docker/Dockerfile.rust-embedded-lab .",
        },
        {
            "id": "rf-lab",
            "name": "RF / SDR analysis image (L8)",
            "description": "RTL-SDR, HackRF, SoapySDR, GNU Radio spectrum & LoRa sniffing.",
            "type": "docker",
            "available": "rf-lab" in image_names,
            "command": "docker run --rm --device /dev/bus/usb rf-lab rtl_test",
            "build": "docker build -t rf-lab -f docker/Dockerfile.rf-lab .",
        },
        {
            "id": "firmware-updates",
            "name": "Firmware update check",
            "description": "GitHub latest releases for Meshtastic, MeshCore, etc.",
            "type": "api",
            "available": True,
            "command": "GET /api/updates (or ask AI: 'check for updates')",
        },
        {
            "id": "build-db",
            "name": "Inventory DB build",
            "description": "Regenerate inventory.db from YAML catalog.",
            "type": "script",
            "available": True,
            "command": "python inventory/scripts/build_db.py",
        },
    ]
    return {"docker_available": ok, "tools": tools}
