/** AI settings, path settings, and status check badges. */
import { setStatusBadge } from "./utils.js";

export function initSettings() {
  function loadAiSettings() {
    fetch("/api/settings/ai")
      .then((r) => r.json())
      .then((data) => {
        const statusEl = document.getElementById("settings-api-key-status");
        const modelEl = document.getElementById("settings-model");
        const baseUrlEl = document.getElementById("settings-base-url");
        if (statusEl) statusEl.textContent = data.api_key_set ? "Set" : "Not set";
        if (modelEl) modelEl.value = data.model || "gpt-4o-mini";
        if (baseUrlEl) baseUrlEl.value = data.base_url || "";
      })
      .catch(() => {});
  }

  function saveAiSettings() {
    const apiKeyEl = document.getElementById("settings-api-key");
    const modelEl = document.getElementById("settings-model");
    const baseUrlEl = document.getElementById("settings-base-url");
    const statusEl = document.getElementById("settings-save-status");
    const payload = {
      model: (modelEl?.value || "").trim() || "gpt-4o-mini",
      base_url: (baseUrlEl?.value || "").trim(),
    };
    if (apiKeyEl && (apiKeyEl.value || "").trim() !== "") payload.api_key = apiKeyEl.value;
    fetch("/api/settings/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.error) throw new Error(data.error);
        if (statusEl) { statusEl.textContent = "Saved."; statusEl.className = "flash-status flash-ok"; }
        if (document.getElementById("settings-api-key-status")) document.getElementById("settings-api-key-status").textContent = data.api_key_set ? "Set" : "Not set";
        if (apiKeyEl) apiKeyEl.value = "";
        loadAiStatus();
      })
      .catch((err) => {
        if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
      });
  }

  document.getElementById("btn-settings-save")?.addEventListener("click", saveAiSettings);

  function loadPathSettings() {
    fetch("/api/settings/paths")
      .then((r) => r.json())
      .then((data) => {
        if (data.error) throw new Error(data.error);
        const set = (id, v) => {
          const el = document.getElementById(id);
          if (el) el.value = v ?? "";
        };
        set("settings-docker-container", data.docker_container);
        set("settings-frontend-path", data.frontend_path);
        set("settings-backend-path", data.backend_path);
        set("settings-database-path", data.database_path);
        set("settings-mcp-server-path", data.mcp_server_path);
      })
      .catch(() => {});
  }

  function savePathSettings() {
    const statusEl = document.getElementById("settings-paths-save-status");
    const payload = {
      docker_container: (document.getElementById("settings-docker-container")?.value ?? "").trim(),
      frontend_path: (document.getElementById("settings-frontend-path")?.value ?? "").trim(),
      backend_path: (document.getElementById("settings-backend-path")?.value ?? "").trim(),
      database_path: (document.getElementById("settings-database-path")?.value ?? "").trim(),
      mcp_server_path: (document.getElementById("settings-mcp-server-path")?.value ?? "").trim(),
    };
    fetch("/api/settings/paths", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.error) throw new Error(data.error);
        if (statusEl) { statusEl.textContent = "Saved."; statusEl.className = "flash-status flash-ok"; }
        loadPathsStatus();
      })
      .catch((err) => {
        if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
      });
  }

  document.getElementById("btn-settings-paths-save")?.addEventListener("click", savePathSettings);


  function loadAiStatus() {
    const badgeEl = document.getElementById("settings-ai-connection-status");
    const msgEl = document.getElementById("settings-ai-connection-message");
    if (badgeEl) badgeEl.textContent = "Checking…";
    if (badgeEl) badgeEl.className = "settings-status-badge status-pending";
    if (msgEl) msgEl.textContent = "";
    fetch("/api/settings/ai/status")
      .then((r) => r.json())
      .then((data) => {
        if (data.connected) {
          setStatusBadge(badgeEl, "ok", "Connected");
          if (msgEl) msgEl.textContent = data.message || "";
        } else if (data.api_key_set) {
          setStatusBadge(badgeEl, "fail", "Not connected");
          if (msgEl) msgEl.textContent = data.message || "";
        } else {
          setStatusBadge(badgeEl, "fail", "No API key");
          if (msgEl) msgEl.textContent = "";
        }
      })
      .catch(() => {
        setStatusBadge(badgeEl, "fail", "Error");
        if (msgEl) msgEl.textContent = "Could not check status";
      });
  }

  function loadPathsStatus() {
    const ids = {
      docker: { badge: "settings-docker-status-badge", msg: "settings-docker-status-message" },
      frontend_path: "settings-frontend-status-badge",
      backend_path: "settings-backend-status-badge",
      database_path: "settings-database-status-badge",
      mcp_server_path: "settings-mcp-status-badge",
    };
    [ids.docker.badge, ids.frontend_path, ids.backend_path, ids.database_path, ids.mcp_server_path].forEach((id) => {
      const el = document.getElementById(id);
      if (el) { el.textContent = "Checking…"; el.className = "settings-status-badge status-pending"; }
    });
    const dockerMsgEl = document.getElementById(ids.docker.msg);
    if (dockerMsgEl) dockerMsgEl.textContent = "";
    fetch("/api/settings/paths/status")
      .then((r) => r.json())
      .then((data) => {
        setStatusBadge(document.getElementById(ids.docker.badge), data.docker_available ? "ok" : "fail", data.docker_available ? "Available" : "Not available");
        if (dockerMsgEl) dockerMsgEl.textContent = data.docker_message || "";
        ["frontend_path", "backend_path", "database_path", "mcp_server_path"].forEach((key) => {
          const p = data.paths && data.paths[key];
          const el = document.getElementById(key === "frontend_path" ? ids.frontend_path : key === "backend_path" ? ids.backend_path : key === "database_path" ? ids.database_path : ids.mcp_server_path);
          if (!el) return;
          if (!p || !p.path) {
            setStatusBadge(el, "pending", "—");
            return;
          }
          setStatusBadge(el, p.exists ? "ok" : "fail", p.exists ? "OK" : "Missing");
        });
      })
      .catch(() => {
        setStatusBadge(document.getElementById(ids.docker.badge), "fail", "Error");
        ["frontend_path", "backend_path", "database_path", "mcp_server_path"].forEach((key) => {
          const id = key === "frontend_path" ? ids.frontend_path : key === "backend_path" ? ids.backend_path : key === "database_path" ? ids.database_path : ids.mcp_server_path;
          setStatusBadge(document.getElementById(id), "fail", "Error");
        });
      });
  }

  loadAiSettings();
  loadPathSettings();

  return { loadAiSettings, loadPathSettings, loadAiStatus, loadPathsStatus };
}
