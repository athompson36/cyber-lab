/** Debug tab: live serial monitor and maintenance tools. */
import { escapeHtml } from "./utils.js";

export function initDebug() {
  // --- Debug tab: live serial monitor + maintenance tools ---
  (function initDebugTab() {
    const serialPortSel = document.getElementById("debug-serial-port");
    const serialStartBtn = document.getElementById("debug-serial-start");
    const serialStopBtn = document.getElementById("debug-serial-stop");
    const serialStatusEl = document.getElementById("debug-serial-status");
    const serialLogEl = document.getElementById("debug-serial-log");
    const toolPortsBtn = document.getElementById("debug-tool-ports");
    const toolEsptoolBtn = document.getElementById("debug-tool-esptool");
    const toolHealthBtn = document.getElementById("debug-tool-health");
    const toolsOutputEl = document.getElementById("debug-tools-output");
    const inspectBoardBtn = document.getElementById("debug-inspect-board");
    const fleetStatusBtn = document.getElementById("debug-fleet-status-btn");
    const fleetHistoryBtn = document.getElementById("debug-fleet-history-btn");
    const otaStatusBtn = document.getElementById("debug-ota-status-btn");
    const fleetOutputEl = document.getElementById("debug-fleet-output");
    const panelDebug = document.getElementById("panel-debug");

    let serialPollTimer = null;

    function loadDebugPorts() {
      if (!serialPortSel) return;
      fetch("/api/flash/ports")
        .then((r) => r.json())
        .then((data) => {
          const ports = data.ports || [];
          const portValue = (p) => (typeof p === "string" ? p : (p && p.port)) || "";
          const portLabel = (p) => {
            if (typeof p === "string") return p;
            if (!p) return "";
            return p.description || p.port || "";
          };
          serialPortSel.innerHTML = '<option value="">— Select port —</option>' + ports.map((p) => '<option value="' + escapeHtml(portValue(p)) + '">' + escapeHtml(portLabel(p)) + "</option>").join("");
        })
        .catch(() => { serialPortSel.innerHTML = '<option value="">— Select port —</option>'; });
    }

    function pollSerialBuffer() {
      if (!serialLogEl) return;
      fetch("/api/debug/serial")
        .then((r) => r.json())
        .then((data) => {
          const lines = data.lines || [];
          serialLogEl.textContent = lines.length ? lines.join("\n") : "(no output yet)";
          serialLogEl.scrollTop = serialLogEl.scrollHeight;
          if (data.active && serialPollTimer === null) {
            serialPollTimer = setInterval(pollSerialBuffer, 1500);
          } else if (!data.active && serialPollTimer !== null) {
            clearInterval(serialPollTimer);
            serialPollTimer = null;
          }
        })
        .catch(() => {});
    }

    serialStartBtn?.addEventListener("click", () => {
      const port = serialPortSel?.value?.trim();
      if (!port) {
        if (serialStatusEl) serialStatusEl.textContent = "Select a port first.";
        return;
      }
      if (serialStatusEl) serialStatusEl.textContent = "Starting…";
      const baudEl = document.getElementById("debug-serial-baud");
      const baud = baudEl ? parseInt(baudEl.value, 10) : 115200;
      fetch("/api/debug/serial/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ port: port, baud: baud }),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.success) {
            if (serialStatusEl) serialStatusEl.textContent = data.message || "Listening.";
            serialPollTimer = setInterval(pollSerialBuffer, 1500);
            pollSerialBuffer();
          } else {
            if (serialStatusEl) serialStatusEl.textContent = data.error || "Failed.";
          }
        })
        .catch((err) => { if (serialStatusEl) serialStatusEl.textContent = "Error: " + err.message; });
    });

    serialStopBtn?.addEventListener("click", () => {
      fetch("/api/debug/serial/stop", { method: "POST" })
        .then(() => {
          if (serialPollTimer) { clearInterval(serialPollTimer); serialPollTimer = null; }
          if (serialStatusEl) serialStatusEl.textContent = "Stopped.";
          if (serialLogEl) serialLogEl.textContent = "";
        })
        .catch(() => {});
    });

    const serialClearBtn = document.getElementById("debug-serial-clear");
    serialClearBtn?.addEventListener("click", () => {
      fetch("/api/debug/serial/clear", { method: "POST" })
        .then(() => {
          if (serialLogEl) serialLogEl.textContent = "";
        })
        .catch(() => {});
    });

    function setToolsOutput(text) {
      if (toolsOutputEl) toolsOutputEl.textContent = text || "";
    }

    function setFleetOutput(text) {
      if (fleetOutputEl) fleetOutputEl.textContent = text || "";
    }

    inspectBoardBtn?.addEventListener("click", () => {
      const port = serialPortSel?.value?.trim();
      if (!port) {
        setFleetOutput("Select a serial port above first, then click Inspect.");
        return;
      }
      setFleetOutput("Probing " + port + " via esptool (chip-id & flash-id)…");
      fetch("/api/fleet/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ port: port, save_snapshot: true }),
      })
        .then((r) => r.json())
        .then((data) => {
          const info = data.inspection || {};
          if (!data.ok) {
            setFleetOutput("Inspection failed: " + (info.error || data.error || "Unknown error"));
            return;
          }
          const lines = [
            "Port: " + (info.port || port),
            "Chip: " + (info.chip_raw || info.chip || "unknown"),
            "MAC: " + (info.mac || "n/a"),
            "Flash size: " + (info.flash_size || "n/a"),
            "Features: " + (info.features || "n/a"),
            "Crystal: " + (info.crystal || "n/a"),
            "Suggested devices: " + ((info.suggested_device_ids || []).join(", ") || "none"),
          ];
          if (data.snapshot && data.snapshot.id) {
            lines.push("Snapshot saved: #" + data.snapshot.id + " (" + (data.snapshot.created_at || "") + ")");
          }
          setFleetOutput(lines.join("\n"));
        })
        .catch((err) => setFleetOutput("Error: " + err.message));
    });

    fleetStatusBtn?.addEventListener("click", () => {
      setFleetOutput("Loading Fleet DB & Registry status…");
      Promise.all([
        fetch("/api/fleet/status").then((r) => r.json()),
        fetch("/api/registry/validate").then((r) => r.json()),
      ])
        .then(([fleet, reg]) => {
          const lines = [
            "Fleet DB backend: " + (fleet.backend || "unknown") + (fleet.db_ok ? " [OK]" : " [ERROR: " + (fleet.db_error || "") + "]"),
            "Redis: " + ((fleet.redis && fleet.redis.connected) ? "Connected" : ((fleet.redis && fleet.redis.message) || "Not configured")),
            "Fleet counts: " + JSON.stringify(fleet.counts || {}),
            "Registry valid: " + (reg.valid ? "YES" : "NO") + " — " + JSON.stringify(reg.summary || {}),
          ];
          if ((reg.errors || []).length) lines.push("Registry errors: " + reg.errors.join("; "));
          if ((reg.warnings || []).length) lines.push("Registry warnings: " + reg.warnings.join("; "));
          setFleetOutput(lines.join("\n"));
        })
        .catch((err) => setFleetOutput("Error: " + err.message));
    });

    fleetHistoryBtn?.addEventListener("click", () => {
      setFleetOutput("Loading flash history and hardware snapshots…");
      Promise.all([
        fetch("/api/fleet/flash-history?limit=15").then((r) => r.json()),
        fetch("/api/fleet/snapshots?limit=10").then((r) => r.json()),
      ])
        .then(([hist, snaps]) => {
          const lines = ["=== Recent Flash History ==="];
          const hRows = hist.history || [];
          if (!hRows.length) {
            lines.push("(no flash events recorded yet)");
          } else {
            hRows.forEach((h) => {
              lines.push("[" + (h.success ? "OK" : "FAIL") + "] " + (h.created_at || "") + " | " + h.device_id + (h.firmware_id ? "/" + h.firmware_id : "") + " | " + h.flash_method + " | " + (h.port || "") + " — " + (h.message || ""));
            });
          }
          lines.push("", "=== Recent Hardware Snapshots ===");
          const sRows = snaps.snapshots || [];
          if (!sRows.length) {
            lines.push("(no snapshots recorded yet)");
          } else {
            sRows.forEach((s) => {
              lines.push("#" + s.id + " " + (s.created_at || "") + " | " + (s.device_id || "unassigned") + " | " + (s.mcu_version || "") + " | MAC=" + (s.serial_or_uid || "n/a") + " | Flash=" + (s.bootloader_version || "n/a"));
            });
          }
          setFleetOutput(lines.join("\n"));
        })
        .catch((err) => setFleetOutput("Error: " + err.message));
    });

    otaStatusBtn?.addEventListener("click", () => {
      setFleetOutput("Loading OTA channels & upstream patch status…");
      Promise.all([
        fetch("/api/ota/channels").then((r) => r.json()),
        fetch("/api/ota/upstream-status?offline=1").then((r) => r.json()),
      ])
        .then(([ota, up]) => {
          const lines = ["=== OTA Channels ==="];
          const ch = ota.channels || {};
          ["stable", "beta"].forEach((name) => {
            const entries = ch[name] || {};
            const keys = Object.keys(entries);
            lines.push(name + ": " + (keys.length ? keys.map((k) => k + "@" + entries[k].version + " (" + (entries[k].sha256 || "").slice(0, 12) + ")").join(", ") : "(empty)"));
          });
          lines.push("", "=== Submodules & Overlays ===");
          (up.submodules || []).forEach((s) => {
            lines.push(s.name + ": " + (s.local_describe || "n/a") + " (" + (s.local_commit || "?") + ", " + (s.clean ? "clean" : "dirty") + ")");
            (s.patches || []).forEach((p) => {
              lines.push("  patch " + p.file + ": " + (p.compatible ? (p.already_applied ? "OK (applied)" : "OK") : "FAIL"));
            });
          });
          lines.push("Tracked MeshCore upstream items: " + ((up.meshcore_roadmap || []).length) + " (MC1–MC7)");
          setFleetOutput(lines.join("\n"));
        })
        .catch((err) => setFleetOutput("Error: " + err.message));
    });

    toolPortsBtn?.addEventListener("click", () => {
      setToolsOutput("Loading…");
      fetch("/api/flash/ports")
        .then((r) => r.json())
        .then((data) => {
          const ports = data.ports || [];
          setToolsOutput(ports.length ? JSON.stringify(ports, null, 2) : "No ports found.");
        })
        .catch((err) => setToolsOutput("Error: " + err.message));
    });

    toolEsptoolBtn?.addEventListener("click", () => {
      setToolsOutput("Checking…");
      fetch("/api/debug/tools/esptool-version")
        .then((r) => r.json())
        .then((data) => setToolsOutput(data.message || (data.ok ? "OK" : "Not found")))
        .catch((err) => setToolsOutput("Error: " + err.message));
    });

    toolHealthBtn?.addEventListener("click", () => {
      setToolsOutput("Running health check…");
      fetch("/api/debug/tools/health")
        .then((r) => r.json())
        .then((data) => {
          let out = "";
          (data.checks || []).forEach((c) => { out += (c.ok ? "[OK] " : "[FAIL] ") + c.name + ": " + (c.message || "") + "\n"; });
          if ((data.problems || []).length) {
            out += "\nProblems: " + data.problems.join("; ") + "\n";
            if (data.suggestions && data.suggestions.length) out += "Suggestions: " + data.suggestions.join("; ") + "\n";
          }
          setToolsOutput(out || "No checks returned.");
        })
        .catch((err) => setToolsOutput("Error: " + err.message));
    });

    const debugPanelObserver = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "hidden" && panelDebug && !panelDebug.hidden) loadDebugPorts();
      });
    });
    if (panelDebug) debugPanelObserver.observe(panelDebug, { attributes: true });
  })();
}
