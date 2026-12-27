/** Docker daemon status, lab tools, and allowlisted container controls. */
import { escapeHtml } from "./utils.js";

export function initDocker() {
  function loadDockerStatus() {
    const statusEl = document.getElementById("docker-status");
    const toolsEl = document.getElementById("docker-tools");
    if (!statusEl || !toolsEl) return;

    Promise.all([fetch("/api/docker/status").then((r) => r.json()), fetch("/api/docker/tools").then((r) => r.json())])
      .then(([status, toolsData]) => {
        const ok = status.docker_available;
        statusEl.innerHTML =
          "<span class=\"docker-badge " +
          (ok ? "docker-ok" : "docker-off") +
          "\">Docker: " +
          (ok ? "running (" + escapeHtml(status.docker_message || "") + ")" : escapeHtml(status.docker_message || "not available")) +
          "</span>" +
          (status.images && status.images.length
            ? " <span class=\"docker-images\">Images: " + escapeHtml(status.images.join(", ")) + "</span>"
            : "");

        const tools = toolsData.tools || [];
        toolsEl.innerHTML =
          "<ul class=\"tools-list\">" +
          tools
            .map(
              (t) =>
                "<li class=\"tool-item\">" +
                "<span class=\"tool-name\">" +
                escapeHtml(t.name) +
                "</span> " +
                (t.available ? "<span class=\"tool-avail tool-yes\">available</span>" : "<span class=\"tool-avail tool-no\">build required</span>") +
                "<p class=\"tool-desc\">" +
                escapeHtml(t.description) +
                "</p>" +
                (t.command ? "<code class=\"tool-cmd\">" + escapeHtml(t.command) + "</code>" : "") +
                (t.build ? " <code class=\"tool-build\">Build: " + escapeHtml(t.build) + "</code>" : "") +
                "</li>"
            )
            .join("") +
          "</ul>";
      })
      .catch((err) => {
        statusEl.textContent = "Docker status: error — " + err.message;
        toolsEl.innerHTML = "";
      });
  }

  function loadDockerContainers() {
    const tbody = document.getElementById("docker-containers-tbody");
    const msgEl = document.getElementById("docker-containers-message");
    if (!tbody) return;
    if (msgEl) { msgEl.textContent = ""; msgEl.className = "flash-status"; }
    fetch("/api/docker/containers")
      .then((r) => r.json())
      .then((data) => {
        if (data.error) {
          tbody.innerHTML = "<tr><td colspan=\"5\">" + escapeHtml(data.error) + "</td></tr>";
          return;
        }
        const list = data.containers || [];
        if (list.length === 0) {
          tbody.innerHTML = "<tr><td colspan=\"5\">No lab-related containers found.</td></tr>";
          return;
        }
        tbody.innerHTML = list
          .map(
            (c) =>
              "<tr data-id=\"" +
              escapeHtml(c.id) +
              "\">" +
              "<td>" + escapeHtml(c.name) + "</td>" +
              "<td>" + escapeHtml(c.image) + "</td>" +
              "<td>" + escapeHtml(c.state) + "</td>" +
              "<td>" + escapeHtml(c.status || "") + "</td>" +
              "<td class=\"docker-actions-cell\">" +
              (c.state === "running"
                ? "<button type=\"button\" class=\"docker-btn docker-btn-stop\" data-action=\"stop\">Stop</button> <button type=\"button\" class=\"docker-btn docker-btn-restart\" data-action=\"restart\">Restart</button>"
                : "<button type=\"button\" class=\"docker-btn docker-btn-start\" data-action=\"start\">Start</button>") +
              "</td></tr>"
          )
          .join("");
        tbody.querySelectorAll(".docker-btn").forEach((btn) => {
          btn.addEventListener("click", function () {
            const row = this.closest("tr");
            const id = row?.dataset?.id;
            const action = this.dataset?.action;
            if (!id || !action) return;
            const msgEl2 = document.getElementById("docker-containers-message");
            if (msgEl2) { msgEl2.textContent = action + "ing…"; msgEl2.className = "flash-status"; }
            fetch("/api/docker/containers/" + encodeURIComponent(id) + "/" + action, { method: "POST" })
              .then((res) => res.json())
              .then((data2) => {
                if (msgEl2) {
                  msgEl2.textContent = data2.success ? data2.message || "Done." : (data2.error || "Failed.");
                  msgEl2.className = "flash-status " + (data2.success ? "flash-ok" : "flash-error");
                }
                loadDockerContainers();
              })
              .catch((err) => {
                if (msgEl2) { msgEl2.textContent = "Error: " + err.message; msgEl2.className = "flash-status flash-error"; }
              });
          });
        });
      })
      .catch((err) => {
        tbody.innerHTML = "<tr><td colspan=\"5\">Error: " + escapeHtml(err.message) + "</td></tr>";
      });
  }

  const btnDockerRefresh = document.getElementById("btn-docker-refresh");
  if (btnDockerRefresh) {
    btnDockerRefresh.addEventListener("click", () => {
      loadDockerStatus();
      loadDockerContainers();
    });
  }
  const btnDockerContainersRefresh = document.getElementById("btn-docker-containers-refresh");
  if (btnDockerContainersRefresh) btnDockerContainersRefresh.addEventListener("click", loadDockerContainers);

  loadDockerStatus();
  loadDockerContainers();

  return { loadDockerStatus, loadDockerContainers };
}
