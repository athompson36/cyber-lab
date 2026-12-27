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
