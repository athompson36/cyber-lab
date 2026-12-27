/** Workspace AI webcam stream, baseline calibration, chat, and procedure steps. */
import { escapeHtml } from "./utils.js";

export function initWorkspace() {
  function loadWorkspaceCameras(selectedId) {
    const sel = document.getElementById("workspace-camera");
    if (!sel) return Promise.resolve();
    return fetch("/api/workspace/cameras")
      .then((r) => r.json())
      .then((data) => {
        const list = data.cameras || [];
        const err = data.error || "";
        sel.innerHTML = list.length
          ? list.map((c) => "<option value=\"" + escapeHtml(String(c.id)) + "\">" + escapeHtml(c.name) + "</option>").join("")
          : "<option value=\"0\">Camera 0</option>";
        if (selectedId != null && list.some((c) => String(c.id) === String(selectedId))) sel.value = String(selectedId);
        if (err && list.length === 0) {
          const errEl = document.getElementById("workspace-feed-error");
          if (errEl) { errEl.textContent = err; errEl.hidden = false; }
        }
      })
      .catch(() => {});
  }

  function loadWorkspaceStream() {
    const feedEl = document.getElementById("workspace-feed");
    const placeholderEl = document.getElementById("workspace-feed-placeholder");
    const errorEl = document.getElementById("workspace-feed-error");
    const cameraSel = document.getElementById("workspace-camera");
    if (!feedEl) return;
    const device = cameraSel ? cameraSel.value || "0" : "0";
    const overlayEl = document.getElementById("workspace-overlay");
    const overlay = overlayEl && overlayEl.checked;
    const flipEl = document.getElementById("workspace-flip");
    const flip = flipEl && flipEl.checked;
    const streamUrl = "/api/workspace/stream?device=" + encodeURIComponent(device) + (overlay ? "&overlay=1" : "") + (flip ? "&flip=1" : "&flip=0") + "&t=" + Date.now();
    loadWorkspaceCameras(device);
    if (placeholderEl) placeholderEl.removeAttribute("hidden");
    if (errorEl) { errorEl.hidden = true; errorEl.textContent = ""; }
    feedEl.classList.remove("workspace-feed-live");
    feedEl.onerror = () => {
      if (placeholderEl) placeholderEl.setAttribute("hidden", "");
      feedEl.classList.remove("workspace-feed-live");
      const fallbackMsg = "Camera stream unavailable. Check that the webcam is connected and opencv-python-headless is installed.";
      if (errorEl) {
        errorEl.textContent = fallbackMsg;
        errorEl.hidden = false;
      }
      // Fetch same URL to get 503 JSON and show server message
      fetch(streamUrl, { credentials: "same-origin" })
        .then((r) => r.ok ? null : r.json())
        .then((data) => {
          if (data && data.error && errorEl) errorEl.textContent = data.error;
        })
        .catch(() => {});
    };
    feedEl.onload = () => {
      if (placeholderEl) placeholderEl.setAttribute("hidden", "");
      if (errorEl) errorEl.hidden = true;
      feedEl.classList.add("workspace-feed-live");
    };
    feedEl.src = streamUrl;
  }

  function loadWorkspaceBaselineStatus() {
    const el = document.getElementById("workspace-baseline-status");
    if (!el) return;
    fetch("/api/workspace/baseline")
      .then((r) => r.json())
      .then((data) => {
        const classes = data.classes || [];
        el.textContent = classes.length
          ? "Baseline (filtered from detection): " + classes.join(", ")
          : "Baseline not set. Clear the workspace to only keyboard/mat, then click Calibrate workstation.";
      })
      .catch(() => { el.textContent = ""; });
  }

  const btnWorkspaceCalibrate = document.getElementById("btn-workspace-calibrate");
  if (btnWorkspaceCalibrate) {
    btnWorkspaceCalibrate.addEventListener("click", () => {
      btnWorkspaceCalibrate.disabled = true;
      fetch("/api/workspace/calibrate", { method: "POST", headers: { "Content-Type": "application/json" } })
        .then((r) => r.json())
        .then((data) => {
          if (data.error) {
            const el = document.getElementById("workspace-baseline-status");
            if (el) el.textContent = "Calibrate failed: " + data.error;
          } else {
            loadWorkspaceBaselineStatus();
            loadWorkspaceStream();
          }
        })
        .catch(() => {
          const el = document.getElementById("workspace-baseline-status");
          if (el) el.textContent = "Calibrate failed.";
        })
        .finally(() => { btnWorkspaceCalibrate.disabled = false; });
    });
  }

  const btnWorkspaceRefresh = document.getElementById("btn-workspace-refresh");
  if (btnWorkspaceRefresh) btnWorkspaceRefresh.addEventListener("click", loadWorkspaceStream);
  const workspaceCameraSel = document.getElementById("workspace-camera");
  if (workspaceCameraSel) workspaceCameraSel.addEventListener("change", loadWorkspaceStream);
  const workspaceOverlayEl = document.getElementById("workspace-overlay");
  if (workspaceOverlayEl) workspaceOverlayEl.addEventListener("change", loadWorkspaceStream);
  const workspaceFlipEl = document.getElementById("workspace-flip");
  if (workspaceFlipEl) workspaceFlipEl.addEventListener("change", loadWorkspaceStream);

  function appendWorkspaceChatMessage(role, text) {
    const container = document.getElementById("workspace-chat-messages");
    if (!container) return;
    const div = document.createElement("div");
    div.className = "msg " + role;
    div.textContent = text;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
  }

  function sendWorkspaceChat() {
    const input = document.getElementById("workspace-chat-input");
    const sendBtn = document.getElementById("workspace-chat-send");
    const messages = document.getElementById("workspace-chat-messages");
    if (!input || !messages) return;
    const message = (input.value || "").trim();
    if (!message) return;
    input.value = "";
    appendWorkspaceChatMessage("user", message);
    input.disabled = true;
    if (sendBtn) sendBtn.disabled = true;
    const placeholder = document.createElement("div");
    placeholder.className = "msg assistant";
    placeholder.textContent = "…";
    placeholder.setAttribute("data-placeholder", "1");
    messages.appendChild(placeholder);
    messages.scrollTop = messages.scrollHeight;

    fetch("/api/workspace/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: message }),
    })
      .then((r) => r.json())
      .then((data) => {
        placeholder.remove();
        const reply = data.error ? "Error: " + data.error : (data.reply || "");
        appendWorkspaceChatMessage("assistant", reply);
        if (data.steps && data.steps.length) {
          window._workspaceProcedureSteps = data.steps;
          window._workspaceCurrentStepIndex = 0;
          if (typeof renderWorkspaceProcedureSteps === "function") renderWorkspaceProcedureSteps();
        }
      })
      .catch((err) => {
        placeholder.remove();
        appendWorkspaceChatMessage("assistant", "Request failed: " + (err.message || "unknown"));
      })
      .finally(() => {
        input.disabled = false;
        if (sendBtn) sendBtn.disabled = false;
        input.focus();
      });
  }

  const workspaceChatInput = document.getElementById("workspace-chat-input");
  const workspaceChatSend = document.getElementById("workspace-chat-send");
  if (workspaceChatInput) {
    workspaceChatInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); sendWorkspaceChat(); } });
  }
  if (workspaceChatSend) workspaceChatSend.addEventListener("click", sendWorkspaceChat);

  function renderWorkspaceProcedureSteps() {
    const wrap = document.getElementById("workspace-procedure-wrap");
    const listEl = document.getElementById("workspace-procedure-steps");
    const currentEl = document.getElementById("workspace-procedure-current");
    if (!wrap || !listEl) return;
    const steps = window._workspaceProcedureSteps;
    const currentIndex = window._workspaceCurrentStepIndex != null ? window._workspaceCurrentStepIndex : 0;
    if (!steps || steps.length === 0) {
      wrap.hidden = true;
      return;
    }
    wrap.hidden = false;
    listEl.innerHTML = steps.map((s, i) => {
      const text = (s.text || "").trim() || "Step " + (i + 1);
      const isCurrent = i === currentIndex;
      return "<li" + (isCurrent ? " class=\"current\"" : "") + ">" + text.replace(/</g, "&lt;").replace(/>/g, "&gt;") + "</li>";
    }).join("");
    if (currentEl) currentEl.textContent = "Step " + (currentIndex + 1) + " of " + steps.length;

    function setStep(index) {
      fetch("/api/workspace/procedure/step", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ index: index }),
      })
        .then((r) => r.json())
        .then((data) => {
          window._workspaceCurrentStepIndex = data.current_index;
          renderWorkspaceProcedureSteps();
        })
        .catch(() => {});
    }
    const prevBtn = document.getElementById("workspace-procedure-prev");
    const nextBtn = document.getElementById("workspace-procedure-next");
    if (prevBtn) prevBtn.onclick = () => setStep(Math.max(0, currentIndex - 1));
    if (nextBtn) nextBtn.onclick = () => setStep(Math.min(steps.length - 1, currentIndex + 1));
  }

  function onWorkspaceTabActive() {
    loadWorkspaceStream();
    loadWorkspaceBaselineStatus();
    fetch("/api/workspace/procedure")
      .then((r) => r.json())
      .then((data) => {
        if (data.steps && data.steps.length) {
          window._workspaceProcedureSteps = data.steps;
          window._workspaceCurrentStepIndex = data.current_index;
          renderWorkspaceProcedureSteps();
        }
      })
      .catch(() => {});
  }

  function onWorkspaceTabHidden() {
    const feedEl = document.getElementById("workspace-feed");
    if (feedEl) { feedEl.src = ""; feedEl.classList.remove("workspace-feed-live"); }
    const ph = document.getElementById("workspace-feed-placeholder");
    if (ph) { ph.removeAttribute("hidden"); }
    const errEl = document.getElementById("workspace-feed-error");
    if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
  }

  return { loadWorkspaceStream, loadWorkspaceBaselineStatus, onWorkspaceTabActive, onWorkspaceTabHidden };
}
