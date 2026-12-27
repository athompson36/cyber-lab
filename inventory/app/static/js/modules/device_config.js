/** Device configuration wizard (pre/post flash presets and AI assist). */
import { escapeHtml } from "./utils.js";

export function initDeviceConfig() {
  // --- Device configuration wizard (pre/post flash, internal or Launcher) ---
  (function initDeviceConfigWizard() {
    const panel = document.getElementById("panel-device-config");
    const stepIndicator = document.getElementById("config-wizard-step-indicator");
    const deviceSel = document.getElementById("config-wizard-device");
    const firmwareSel = document.getElementById("config-wizard-firmware");
    const regionSel = document.getElementById("config-wizard-region");
    const deviceNameInp = document.getElementById("config-wizard-device-name");
    const presetNameInp = document.getElementById("config-wizard-preset-name");
    const reviewEl = document.getElementById("config-wizard-review");
    const resultEl = document.getElementById("config-wizard-result");
    const btnSavePreset = document.getElementById("config-wizard-save-preset");
    const btnGotoFlash = document.getElementById("config-wizard-goto-flash");
    const btnPrev = document.getElementById("config-wizard-prev");
    const btnNext = document.getElementById("config-wizard-next");
    const aiMessages = document.getElementById("config-wizard-ai-messages");
    const aiInput = document.getElementById("config-wizard-ai-input");
    const btnAiSend = document.getElementById("config-wizard-ai-send");

    let wizardContext = { devices: [], firmware_targets: [], rf_presets: [] };
    let currentStep = 1;
    const totalSteps = 5;

    function getStepEl(n) { return document.querySelector(".config-wizard-step[data-step=\"" + n + "\"]"); }
    function getOptions() {
      const when = document.querySelector("input[name=\"config-when\"]:checked");
      return {
        when: when ? when.value : "pre",
        device_id: deviceSel?.value?.trim() || "",
        firmware: firmwareSel?.value?.trim() || "",
        region: regionSel?.value?.trim() || "",
        device_name: deviceNameInp?.value?.trim() || "",
        preset_name: presetNameInp?.value?.trim() || "",
      };
    }

    function renderSteps() {
      for (let i = 1; i <= totalSteps; i++) {
        const el = getStepEl(i);
        if (el) el.style.display = currentStep === i ? "block" : "none";
      }
      if (stepIndicator) stepIndicator.textContent = "Step " + currentStep + " of " + totalSteps;
      if (btnPrev) btnPrev.style.visibility = currentStep > 1 ? "visible" : "hidden";
      if (btnNext) {
        btnNext.textContent = currentStep < totalSteps ? "Next" : "Finish";
        btnNext.style.visibility = "visible";
      }
      if (currentStep === 5 && reviewEl) {
        const o = getOptions();
        reviewEl.textContent = "When: " + (o.when === "pre" ? "Pre-flash" : "Post-flash") + "\nDevice: " + (o.device_id || "—") + "\nFirmware: " + (o.firmware || "—") + "\nRegion: " + (o.region || "—") + "\nDevice name: " + (o.device_name || "—") + "\nPreset name: " + (o.preset_name || "—");
      }
    }

    function loadContext() {
      fetch("/api/config-wizard/context")
        .then((r) => r.json())
        .then((data) => {
          wizardContext = data;
          if (deviceSel) {
            deviceSel.innerHTML = "<option value=\"\">— Select device —</option>" + (data.devices || []).map((d) => "<option value=\"" + escapeHtml(d.id) + "\">" + escapeHtml(d.name || d.id) + "</option>").join("");
          }
          if (regionSel) {
            regionSel.innerHTML = "<option value=\"\">— Select region —</option>" + (data.rf_presets || []).map((p) => "<option value=\"" + escapeHtml(p.id) + "\">" + escapeHtml(p.name || p.id) + " " + (p.legal_warning ? "(" + escapeHtml(p.legal_warning.substring(0, 40)) + "…)" : "") + "</option>").join("");
          }
          renderSteps();
        })
        .catch(() => {});
    }

    deviceSel?.addEventListener("change", () => {
      const id = deviceSel.value;
      const dev = (wizardContext.devices || []).find((d) => d.id === id);
      if (!firmwareSel) return;
      const compat = dev ? (dev.compatible_firmware || []) : [];
      firmwareSel.innerHTML = "<option value=\"\">— Select firmware —</option>" + (wizardContext.firmware_targets || []).filter((f) => compat.indexOf(f.id) >= 0).map((f) => "<option value=\"" + escapeHtml(f.id) + "\">" + escapeHtml(f.name) + (f.internal ? " (internal)" : " (Launcher)") + "</option>").join("");
    });

    btnPrev?.addEventListener("click", () => { if (currentStep > 1) { currentStep--; renderSteps(); } });
    btnNext?.addEventListener("click", () => {
      if (currentStep < totalSteps) { currentStep++; renderSteps(); } else { currentStep = 5; renderSteps(); }
    });

    btnSavePreset?.addEventListener("click", () => {
      const o = getOptions();
      if (!o.device_id || !o.firmware) {
        if (resultEl) { resultEl.textContent = "Select device and firmware first."; resultEl.className = "flash-status flash-error"; }
        return;
      }
      const presetName = o.preset_name || "preset_" + Date.now();
      if (resultEl) resultEl.textContent = "Saving…";
      fetch("/api/config-wizard/presets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          device_id: o.device_id,
          firmware: o.firmware,
          preset_name: presetName,
          options: { region: o.region, device_name: o.device_name },
        }),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.success) {
            if (resultEl) { resultEl.textContent = "Saved: " + (data.path || ""); resultEl.className = "flash-status flash-ok"; }
          } else {
            if (resultEl) { resultEl.textContent = data.error || "Failed"; resultEl.className = "flash-status flash-error"; }
          }
        })
        .catch((err) => { if (resultEl) { resultEl.textContent = "Error: " + err.message; resultEl.className = "flash-status flash-error"; } });
    });

    btnGotoFlash?.addEventListener("click", () => {
      const tab = document.getElementById("tab-btn-flash");
      if (tab) tab.click();
    });

    btnAiSend?.addEventListener("click", () => {
      const msg = (aiInput?.value || "").trim();
      if (!msg || !aiMessages) return;
      const o = getOptions();
      const userDiv = document.createElement("div");
      userDiv.className = "msg";
      userDiv.textContent = "You: " + msg;
      aiMessages.appendChild(userDiv);
      aiMessages.scrollTop = aiMessages.scrollHeight;
      if (aiInput) aiInput.value = "";
      fetch("/api/config-wizard/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: msg,
          step: "step_" + currentStep,
          device_id: o.device_id,
          firmware: o.firmware,
          options: { region: o.region, device_name: o.device_name },
        }),
      })
        .then((r) => r.json())
        .then((data) => {
          const replyDiv = document.createElement("div");
          replyDiv.className = "msg";
          replyDiv.textContent = "AI: " + (data.reply || "(No reply)");
          aiMessages.appendChild(replyDiv);
          aiMessages.scrollTop = aiMessages.scrollHeight;
        })
        .catch((err) => {
          const errDiv = document.createElement("div");
          errDiv.className = "msg";
          errDiv.textContent = "Error: " + err.message;
          aiMessages.appendChild(errDiv);
        });
    });
    aiInput?.addEventListener("keydown", (e) => { if (e.key === "Enter") btnAiSend?.click(); });

    const obs = new MutationObserver((mutations) => {
      mutations.forEach((m) => { if (m.attributeName === "hidden" && panel && !panel.hidden) loadContext(); });
    });
    if (panel) obs.observe(panel, { attributes: true });
  })();
}
