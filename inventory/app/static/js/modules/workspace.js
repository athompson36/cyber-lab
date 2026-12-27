/** Workspace AI v2: async broadcaster stream, rotation/model settings, clickable inventory hotspots, persisted procedures, and Voice Copilot. */
import { escapeHtml } from "./utils.js";

export function initWorkspace() {
  let hotspotPollTimer = null;
  let lastDetections = [];

  function loadWorkspaceCameras(selectedId) {
    const sel = document.getElementById("workspace-camera");
    if (!sel) return Promise.resolve();
    return fetch("/api/workspace/cameras")
      .then((r) => r.json())
      .then((data) => {
        const list = data.cameras || [];
        const err = data.error || "";
        sel.innerHTML = list.length
          ? list.map((c) => '<option value="' + escapeHtml(String(c.id)) + '">' + escapeHtml(c.name) + "</option>").join("")
          : '<option value="0">Camera 0</option>';
        if (selectedId != null && list.some((c) => String(c.id) === String(selectedId))) sel.value = String(selectedId);
        if (err && list.length === 0) {
          const errEl = document.getElementById("workspace-feed-error");
          if (errEl) { errEl.textContent = err; errEl.hidden = false; }
        }
      })
      .catch(() => {});
  }

  function loadWorkspaceSettingsAndModels() {
    const rotSel = document.getElementById("workspace-rotation");
    const flipEl = document.getElementById("workspace-flip");
    const modelSel = document.getElementById("workspace-model");
    return Promise.all([
      fetch("/api/workspace/settings").then((r) => r.json()).catch(() => ({})),
      fetch("/api/workspace/models").then((r) => r.json()).catch(() => ({})),
    ]).then(([setRes, modRes]) => {
      const settings = setRes.settings || {};
      if (rotSel && settings.rotation_deg != null) {
        rotSel.value = String(settings.rotation_deg);
        if (flipEl) flipEl.checked = Number(settings.rotation_deg) === 180;
      }
      if (modelSel && Array.isArray(modRes.models) && modRes.models.length) {
        modelSel.innerHTML = modRes.models
          .map((m) => '<option value="' + escapeHtml(m.id) + '">' + escapeHtml(m.label || m.id) + "</option>")
          .join("");
        if (settings.model_path) modelSel.value = settings.model_path;
      }
    });
  }

  function saveWorkspaceSetting(patch, reloadAfter = true) {
    fetch("/api/workspace/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    })
      .then((r) => r.json())
      .then(() => { if (reloadAfter) loadWorkspaceStream(); })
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
    const rotSel = document.getElementById("workspace-rotation");
    const flipEl = document.getElementById("workspace-flip");
    const rotation = rotSel ? rotSel.value : (flipEl && flipEl.checked ? "180" : "0");
    const streamUrl =
      "/api/workspace/stream?device=" + encodeURIComponent(device) +
      (overlay ? "&overlay=1" : "") +
      "&rotation=" + encodeURIComponent(rotation) +
      "&t=" + Date.now();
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
      fetch(streamUrl, { credentials: "same-origin" })
        .then((r) => (r.ok ? null : r.json()))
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

  function renderHotspots(detections) {
    const container = document.getElementById("workspace-hotspots");
    if (!container) return;
    lastDetections = detections || [];
    if (!lastDetections.length) {
      container.innerHTML = "";
      return;
    }
    container.innerHTML = lastDetections
      .filter((d) => Array.isArray(d.bbox_norm) && d.bbox_norm.length === 4)
      .map((d, idx) => {
        const [x1, y1, x2, y2] = d.bbox_norm;
        const left = (x1 * 100).toFixed(2);
        const top = (y1 * 100).toFixed(2);
        const width = Math.max(2, (x2 - x1) * 100).toFixed(2);
        const height = Math.max(2, (y2 - y1) * 100).toFixed(2);
        const topMatch = (d.inventory_matches || [])[0];
        const caption = (d.class || "object") + (topMatch ? " · " + topMatch.name : "");
        return (
          '<button type="button" class="workspace-hotspot-btn" data-det-idx="' + idx + '" ' +
          'style="left:' + left + "%;top:" + top + "%;width:" + width + "%;height:" + height + '%;">' +
          '<span class="workspace-hotspot-label">' + escapeHtml(caption) + "</span></button>"
        );
      })
      .join("");

    container.querySelectorAll(".workspace-hotspot-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.getAttribute("data-det-idx") || "-1", 10);
        const det = lastDetections[idx];
        if (!det) return;
        showHotspotCard(det);
      });
    });
  }

  function showHotspotCard(det) {
    const card = document.getElementById("workspace-hotspot-card");
    if (!card) return;
    const matches = det.inventory_matches || [];
    let html =
      "<strong>Detected:</strong> " + escapeHtml(det.class || "object") +
      " (" + Math.round((det.confidence || 0) * 100) + "%) ";
    html +=
      '<button type="button" class="btn-refresh" id="workspace-hotspot-proj-btn">Highlight on projection</button> ' +
      '<button type="button" class="btn-refresh" id="workspace-hotspot-ask-btn">Ask AI</button>';
    if (matches.length) {
      html += "<div style='margin-top:0.35rem;'><strong>Inventory matches:</strong> ";
      html += matches
        .map((m) => escapeHtml(m.name) + (m.location ? " (" + escapeHtml(m.location) + ")" : "") + (m.quantity != null ? " ×" + escapeHtml(String(m.quantity)) : ""))
        .join(" · ");
      html += "</div>";
    } else {
      html += "<div style='margin-top:0.35rem;color:var(--text-muted);'>No direct inventory catalog match yet.</div>";
    }
    card.innerHTML = html;
    card.hidden = false;

    const projBtn = document.getElementById("workspace-hotspot-proj-btn");
    if (projBtn) {
      projBtn.addEventListener("click", () => {
        fetch("/api/projection/highlight", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: true, highlight_keyword: det.class || "" }),
        }).catch(() => {});
      });
    }
    const askBtn = document.getElementById("workspace-hotspot-ask-btn");
    if (askBtn) {
      askBtn.addEventListener("click", () => {
        const input = document.getElementById("workspace-chat-input");
        if (input) {
          input.value = "Tell me about this " + (det.class || "object") + " on the bench.";
          sendWorkspaceChat();
        }
      });
    }
  }

  function pollWorkspaceDetections() {
    fetch("/api/workspace/detections")
      .then((r) => r.json())
      .then((data) => renderHotspots(data.detections || []))
      .catch(() => {});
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
  if (workspaceCameraSel) {
    workspaceCameraSel.addEventListener("change", () => saveWorkspaceSetting({ device: parseInt(workspaceCameraSel.value, 10) || 0 }, true));
  }
  const workspaceOverlayEl = document.getElementById("workspace-overlay");
  if (workspaceOverlayEl) workspaceOverlayEl.addEventListener("change", loadWorkspaceStream);

  const workspaceRotationSel = document.getElementById("workspace-rotation");
  const workspaceFlipEl = document.getElementById("workspace-flip");
  if (workspaceFlipEl) {
    workspaceFlipEl.addEventListener("change", () => {
      const deg = workspaceFlipEl.checked ? 180 : 0;
      if (workspaceRotationSel) workspaceRotationSel.value = String(deg);
      saveWorkspaceSetting({ rotation_deg: deg }, true);
    });
  }
  if (workspaceRotationSel) {
    workspaceRotationSel.addEventListener("change", () => {
      const deg = parseInt(workspaceRotationSel.value, 10) || 0;
      if (workspaceFlipEl) workspaceFlipEl.checked = deg === 180;
      saveWorkspaceSetting({ rotation_deg: deg }, true);
    });
  }
  const workspaceModelSel = document.getElementById("workspace-model");
  if (workspaceModelSel) {
    workspaceModelSel.addEventListener("change", () => saveWorkspaceSetting({ model_path: workspaceModelSel.value }, false));
  }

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
          loadPersistedProcedures();
          renderWorkspaceProcedureSteps();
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

  // --- Voice Copilot ("Computer, ...") ---
  function sendVoiceCommand(transcript) {
    const statusEl = document.getElementById("workspace-voice-status");
    const text = (transcript || "").trim();
    if (!text) return;
    if (statusEl) statusEl.textContent = "Routing: " + text;
    appendWorkspaceChatMessage("user", "[Voice] " + text);
    fetch("/api/voice/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript: text, source: "web-voice" }),
    })
      .then((r) => r.json())
      .then((data) => {
        const reply = data.spoken_reply || data.error || "(no response)";
        appendWorkspaceChatMessage("assistant", "[" + (data.intent || "voice") + "] " + reply);
        if (statusEl) statusEl.textContent = "Intent: " + (data.intent || "done");
        if (data.tts_enabled && typeof window.speechSynthesis !== "undefined" && reply) {
          try {
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(new SpeechSynthesisUtterance(reply));
          } catch (_) {}
        }
        if (data.intent && data.intent.startsWith("procedure_")) {
          loadPersistedProcedures();
        }
      })
      .catch((err) => {
        if (statusEl) statusEl.textContent = "Voice error: " + err.message;
      });
  }

  const voiceInput = document.getElementById("workspace-voice-input");
  const voiceSendBtn = document.getElementById("workspace-voice-send");
  const voiceMicBtn = document.getElementById("workspace-voice-mic");
  if (voiceSendBtn && voiceInput) {
    voiceSendBtn.addEventListener("click", () => {
      const val = voiceInput.value;
      voiceInput.value = "";
      sendVoiceCommand(val);
    });
    voiceInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const val = voiceInput.value;
        voiceInput.value = "";
        sendVoiceCommand(val);
      }
    });
  }
  if (voiceMicBtn) {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      voiceMicBtn.title = "Browser SpeechRecognition unavailable — type a command instead";
    }
    voiceMicBtn.addEventListener("click", () => {
      const statusEl = document.getElementById("workspace-voice-status");
      if (!SpeechRec) {
        if (statusEl) statusEl.textContent = "Browser speech recognition not supported; type 'Computer, ...' in the Voice box.";
        return;
      }
      const rec = new SpeechRec();
      rec.lang = "en-US";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      if (statusEl) statusEl.textContent = "Listening… say 'Computer, …'";
      rec.onresult = (ev) => {
        const spoken = ev.results?.[0]?.[0]?.transcript || "";
        if (voiceInput) voiceInput.value = spoken;
        sendVoiceCommand(spoken);
      };
      rec.onerror = (ev) => {
        if (statusEl) statusEl.textContent = "Mic error: " + (ev.error || "failed");
      };
      rec.start();
    });
  }

  // --- Persisted Procedures ---
  function loadPersistedProcedures() {
    const sel = document.getElementById("workspace-procedure-select");
    fetch("/api/workspace/procedures")
      .then((r) => r.json())
      .then((data) => {
        const list = data.procedures || [];
        const activeId = data.active_id;
        if (sel) {
          sel.innerHTML = list.length
            ? list.map((p) => '<option value="' + escapeHtml(p.id) + '"' + (p.id === activeId ? " selected" : "") + ">" + escapeHtml(p.title || p.id) + "</option>").join("")
            : '<option value="">(no saved procedures)</option>';
        }
        const active = list.find((p) => p.id === activeId);
        if (active && active.steps && active.steps.length) {
          window._workspaceProcedureSteps = active.steps;
          window._workspaceCurrentStepIndex = active.current_index || 0;
          renderWorkspaceProcedureSteps();
        }
      })
      .catch(() => {});
  }

  const procSel = document.getElementById("workspace-procedure-select");
  if (procSel) {
    procSel.addEventListener("change", () => {
      const pid = procSel.value;
      if (!pid) return;
      fetch("/api/workspace/procedures/" + encodeURIComponent(pid) + "/activate", { method: "POST" })
        .then((r) => r.json())
        .then((data) => {
          if (data.procedure) {
            window._workspaceProcedureSteps = data.procedure.steps || [];
            window._workspaceCurrentStepIndex = data.procedure.current_index || 0;
            renderWorkspaceProcedureSteps();
          }
        })
        .catch(() => {});
    });
  }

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
    listEl.innerHTML = steps
      .map((s, i) => {
        const text = (s.text || "").trim() || "Step " + (i + 1);
        const isCurrent = i === currentIndex;
        return "<li" + (isCurrent ? ' class="current"' : "") + ">" + escapeHtml(text) + "</li>";
      })
      .join("");
    if (currentEl) currentEl.textContent = "Step " + (currentIndex + 1) + " of " + steps.length;

    function setStep(index) {
      fetch("/api/workspace/procedure/step", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ index: index, mark_completed: index > currentIndex }),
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
    loadWorkspaceSettingsAndModels().finally(() => loadWorkspaceStream());
    loadWorkspaceBaselineStatus();
    loadPersistedProcedures();
    pollWorkspaceDetections();
    if (hotspotPollTimer === null) {
      hotspotPollTimer = setInterval(pollWorkspaceDetections, 2000);
    }
  }

  function onWorkspaceTabHidden() {
    if (hotspotPollTimer !== null) {
      clearInterval(hotspotPollTimer);
      hotspotPollTimer = null;
    }
    const feedEl = document.getElementById("workspace-feed");
    if (feedEl) { feedEl.src = ""; feedEl.classList.remove("workspace-feed-live"); }
    const ph = document.getElementById("workspace-feed-placeholder");
    if (ph) { ph.removeAttribute("hidden"); }
    const errEl = document.getElementById("workspace-feed-error");
    if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
  }

  return { loadWorkspaceStream, loadWorkspaceBaselineStatus, onWorkspaceTabActive, onWorkspaceTabHidden };
}
