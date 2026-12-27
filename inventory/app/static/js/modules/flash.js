/** Flash, backup, restore, firmware release download, and SSE containerized build UI. */
import { consumeSseStream, escapeHtml } from "./utils.js";

export function initFlash() {
  let lastFlashPorts = [];
  function loadFlashPorts(detect) {
    const sel = document.getElementById("flash-port");
    const deviceSel = document.getElementById("flash-device");
    const statusEl = document.getElementById("flash-detect-status");
    if (!sel) return;
    const url = "/api/flash/ports" + (detect ? "?detect=1" : "");
    if (detect && statusEl) { statusEl.textContent = "Detecting…"; statusEl.className = "flash-status"; }
    fetch(url)
      .then((r) => r.json())
      .then((data) => {
        const ports = data.ports || [];
        lastFlashPorts = ports;
        const portValue = (p) => (typeof p === "string" ? p : (p && p.port)) || "";
        const portLabel = (p) => {
          if (typeof p === "string") return p;
          if (!p) return "";
          let label = p.description || p.port || "";
          if (p.chip) label += " — " + p.chip.toUpperCase();
          if (p.suggested_device_ids && p.suggested_device_ids.length) label += " (" + p.suggested_device_ids[0] + ")";
          return label;
        };
        sel.innerHTML = '<option value="">— Select port —</option>' + ports.map((p) => '<option value="' + escapeHtml(portValue(p)) + '">' + escapeHtml(portLabel(p)) + "</option>").join("");
        if (detect && deviceSel && ports.length) {
          const detected = ports.find((p) => p.suggested_device_ids && p.suggested_device_ids.length);
          if (detected && detected.suggested_device_ids) {
            sel.value = portValue(detected);
            loadFlashDevices().then(() => {
              if (deviceSel && detected.suggested_device_ids[0]) deviceSel.value = detected.suggested_device_ids[0];
              updateFlashUf2Notice();
            });
          }
        }
        const noticeEl = document.getElementById("flash-docker-notice");
        if (noticeEl) {
          noticeEl.hidden = !data.in_container_no_usb;
        }
        if (statusEl) {
          if (data.in_container_no_usb && ports.length === 0) {
            statusEl.textContent = "Serial/USB not available (app is in Docker). Run on host for backup/flash.";
            statusEl.className = "flash-status flash-error";
          } else if (detect && ports.length === 0) {
            statusEl.textContent = "No ports found. Connect T-Beam via USB; put in bootloader (hold BOOT, press RESET) then Refresh again.";
            statusEl.className = "flash-status";
          } else {
            statusEl.textContent = "";
          }
        }
      })
      .catch(() => { sel.innerHTML = '<option value="">— Select port —</option>'; if (statusEl) statusEl.textContent = ""; });
  }

  let flashDevicesList = [];
  function loadFlashDevices() {
    const sel = document.getElementById("flash-device");
    if (!sel) return Promise.resolve();
    return fetch("/api/flash/devices?t=" + Date.now())
      .then((r) => r.json())
      .then((data) => {
        const devices = Array.isArray(data.devices) ? data.devices : Object.entries(data.devices || {}).map(([id, d]) => ({ id, ...d }));
        flashDevicesList = devices;
        sel.innerHTML = '<option value="">— Select device —</option>' + devices.map((d) => '<option value="' + escapeHtml(d.id) + '">' + escapeHtml((d.id || "") + " — " + (d.description || d.chip || "")) + "</option>").join("");
        updateFlashUf2Notice();
      })
      .catch(() => { flashDevicesList = []; sel.innerHTML = '<option value="">— Select device —</option>'; updateFlashUf2Notice(); return Promise.resolve(); });
  }
  function isFlashDeviceUf2(deviceId) {
    const d = flashDevicesList.find((x) => (x.id || "") === (deviceId || ""));
    return d && (d.flash_method || "") === "uf2";
  }
  function updateFlashUf2Notice() {
    const deviceId = document.getElementById("flash-device")?.value?.trim();
    const notice = document.getElementById("flash-uf2-notice");
    const uf2 = isFlashDeviceUf2(deviceId);
    if (notice) notice.hidden = !uf2;
    // Only disable Delete selected for UF2 (backup/restore/flash show message on click)
    const disableDelete = uf2;
    ["btn-flash-delete-restore", "btn-flash-delete-flash"].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = disableDelete;
    });
  }
  document.getElementById("flash-device")?.addEventListener("change", updateFlashUf2Notice);

  function loadFlashArtifacts() {
    const restoreSel = document.getElementById("flash-restore-file");
    const flashSel = document.getElementById("flash-flash-file");
    const firmwareTargetSel = document.getElementById("flash-firmware-target");
    if (!restoreSel || !flashSel) return;
    const firmware = (firmwareTargetSel?.value || "").trim();
    const url = "/api/flash/artifacts" + (firmware ? "?firmware=" + encodeURIComponent(firmware) : "");
    fetch(url)
      .then((r) => r.json())
      .then((data) => {
        const list = data.files || data.artifacts || [];
        const opts = '<option value="">— Select file or upload —</option>' + list.map((a) => '<option value="' + escapeHtml(a.path) + '">' + escapeHtml(a.name + (a.type ? " (" + a.type + ")" : "")) + "</option>").join("");
        restoreSel.innerHTML = opts;
        flashSel.innerHTML = opts;
      })
      .catch(() => {
        restoreSel.innerHTML = flashSel.innerHTML = '<option value="">— Select file or upload —</option>';
      });
  }

  let flashBuildConfig = [];
  (function initFlashBuildDropdowns() {
    const deviceSel = document.getElementById("flash-build-device");
    const firmwareSel = document.getElementById("flash-build-firmware");
    const envSel = document.getElementById("flash-build-env");
    if (!deviceSel || !firmwareSel || !envSel) return;
    deviceSel.addEventListener("change", () => {
      const did = deviceSel.value;
      const builds = flashBuildConfig.filter((b) => b.device_id === did);
      firmwareSel.innerHTML = '<option value="">— Select —</option>' + builds.map((b) => '<option value="' + escapeHtml(b.firmware_id) + '">' + escapeHtml(b.firmware_id) + "</option>").join("");
      envSel.innerHTML = "<option value=\"\">— Select —</option>";
      if (builds[0] && builds[0].envs && builds[0].envs.length) {
        envSel.innerHTML += builds[0].envs.map((e) => '<option value="' + escapeHtml(e) + '">' + escapeHtml(e) + "</option>").join("");
      }
    });
    firmwareSel.addEventListener("change", () => {
      const did = deviceSel.value;
      const fid = firmwareSel.value;
      const b = flashBuildConfig.find((x) => x.device_id === did && x.firmware_id === fid);
      envSel.innerHTML = "<option value=\"\">— Select —</option>";
      if (b && b.envs && b.envs.length) {
        envSel.innerHTML += b.envs.map((e) => '<option value="' + escapeHtml(e) + '">' + escapeHtml(e) + "</option>").join("");
      }
      loadFlashPatches(did, fid);
    });
    deviceSel.addEventListener("change", () => {
      const did = deviceSel.value;
      const fid = firmwareSel.value;
      if (did && fid) loadFlashPatches(did, fid);
    });
  })();

  function loadFlashPatches(deviceId, firmwareId) {
    const container = document.getElementById("flash-build-patches");
    if (!container) return;
    if (!deviceId || !firmwareId) {
      container.innerHTML = "—";
      container.replaceChildren();
      return;
    }
    container.innerHTML = "Loading…";
    fetch("/api/flash/patches?device_id=" + encodeURIComponent(deviceId) + "&firmware_id=" + encodeURIComponent(firmwareId))
      .then((r) => r.json())
      .then((data) => {
        const patches = data.patches || [];
        container.innerHTML = "";
        if (patches.length === 0) {
          container.appendChild(document.createTextNode("None"));
          return;
        }
        patches.forEach((p) => {
          const label = document.createElement("label");
          label.className = "flash-patch-check";
          const cb = document.createElement("input");
          cb.type = "checkbox";
          cb.name = "flash-patch";
          cb.value = p.path;
          cb.setAttribute("data-patch-path", p.path);
          label.appendChild(cb);
          label.appendChild(document.createTextNode(" " + (p.name || p.path)));
          container.appendChild(label);
        });
      })
      .catch(() => {
        container.innerHTML = "";
        container.appendChild(document.createTextNode("Error loading patches"));
      });
  }
  function loadFlashBuildConfig() {
    return fetch("/api/flash/build-config")
      .then((r) => r.json())
      .then((data) => {
        flashBuildConfig = data.builds || [];
        const deviceSel = document.getElementById("flash-build-device");
        const firmwareSel = document.getElementById("flash-build-firmware");
        const envSel = document.getElementById("flash-build-env");
        if (!deviceSel || !firmwareSel || !envSel) return;
        const devices = [...new Set(flashBuildConfig.map((b) => b.device_id))];
        deviceSel.innerHTML = '<option value="">— Select —</option>' + devices.map((d) => '<option value="' + escapeHtml(d) + '">' + escapeHtml(d) + "</option>").join("");
        if (devices.length) { deviceSel.value = devices[0]; deviceSel.dispatchEvent(new Event("change")); }
        if (deviceSel.value && firmwareSel.value) loadFlashPatches(deviceSel.value, firmwareSel.value);
      })
      .catch(() => { flashBuildConfig = []; });
  }

  function setFlashStatus(idSuffix, message, isError) {
    const el = document.getElementById("flash-" + idSuffix);
    if (!el) return;
    el.textContent = message || "";
    el.className = "flash-status " + (isError ? "flash-error" : "flash-ok");
  }

  function getDeviceForPort(portVal) {
    const portValClean = (portVal || "").trim();
    if (!portValClean) return null;
    const p = lastFlashPorts.find((x) => ((typeof x === "string" ? x : (x && x.port)) || "").trim() === portValClean);
    const ids = p && p.suggested_device_ids ? p.suggested_device_ids : [];
    for (let i = 0; i < ids.length; i++) {
      if (!isFlashDeviceUf2(ids[i])) return ids[i];
    }
    return ids[0] || null;
  }

  function doBackup() {
    const statusEl = document.getElementById("flash-backup-status");
    if (statusEl) statusEl.textContent = "";
    const port = document.getElementById("flash-port")?.value?.trim();
    let deviceId = document.getElementById("flash-device")?.value?.trim();
    const backupType = document.getElementById("flash-backup-type")?.value || "full";
    const backupName = document.getElementById("flash-backup-name")?.value?.trim() || null;
    const dialog = document.getElementById("backup-progress-dialog");
    const msgEl = document.getElementById("backup-progress-message");
    if (!port) {
      setFlashStatus("backup-status", "Select a port.", true);
      return;
    }
    if (!deviceId) deviceId = getDeviceForPort(port);
    if (!deviceId) {
      setFlashStatus("backup-status", "Select a device (or click Refresh & detect devices).", true);
      return;
    }
    if (isFlashDeviceUf2(deviceId)) {
      const suggested = getDeviceForPort(port);
      if (suggested) {
        deviceId = suggested;
        const deviceSel = document.getElementById("flash-device");
        if (deviceSel) deviceSel.value = deviceId;
        updateFlashUf2Notice();
        setFlashStatus("backup-status", "Using " + deviceId + " (detected on this port). Reading flash…", false);
      } else {
        setFlashStatus("backup-status", "This device uses UF2; backup is not available here. Use the magnetic pogo cable to flash. See FLASHING_UF2.md (link above).", true);
        return;
      }
    }
    function closeBackupDialog() {
      if (dialog) dialog.hidden = true;
    }
    const isFull = backupType === "full";
    if (msgEl) {
      const typeLabel = isFull ? "Full flash — this takes ~20-25 min for 16 MB" : backupType === "app" ? "App partition" : "NVS";
      msgEl.textContent = "Reading " + typeLabel + ". Please wait…";
    }
    if (dialog) dialog.hidden = false;
    setFlashStatus("backup-status", "Reading flash…", false);
    const progressBar = dialog?.querySelector(".backup-progress-bar");
    let progressTimer = null;
    if (isFull && progressBar) {
      progressBar.style.width = "0%";
      progressBar.style.transition = "width 0.5s";
      progressTimer = setInterval(() => {
        fetch("/api/flash/backup/progress").then(r => r.json()).then(d => {
          if (d.pct != null) progressBar.style.width = d.pct + "%";
          if (d.status === "reading" && d.chunk != null && d.total_chunks && msgEl) {
            msgEl.textContent = "Reading chunk " + d.chunk + " / " + d.total_chunks + " (" + d.pct + "%)…";
          } else if (d.status === "assembling" && msgEl) {
            msgEl.textContent = "Assembling backup file…";
          }
        }).catch(() => {});
      }, 3000);
    }
    function stopProgress() { if (progressTimer) { clearInterval(progressTimer); progressTimer = null; } }
    const body = { port, device_id: deviceId, backup_type: backupType };
    if (backupName) body.name = backupName;
    fetch("/api/flash/backup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
      .then((r) => {
        if (!r.ok) {
          return r.text().then((text) => {
            let errMsg = r.statusText;
            try {
              const j = JSON.parse(text);
              if (j && typeof j.error === "string") errMsg = j.error;
            } catch (_) {}
            throw new Error(errMsg);
          });
        }
        return r.blob();
      })
      .then((blob) => {
        stopProgress();
        closeBackupDialog();
        const name = backupName && /^[\w\-_.]+\.bin$/i.test(backupName)
          ? (backupName.toLowerCase().endsWith(".bin") ? backupName : backupName + ".bin")
          : "backup-" + deviceId + "-" + backupType + "-" + new Date().toISOString().slice(0, 19).replace(/[:-]/g, "") + ".bin";
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = name;
        a.click();
        URL.revokeObjectURL(a.href);
        setFlashStatus("backup-status", "Download started." + (backupName ? " File saved in artifacts/backups." : ""), false);
        if (backupName) loadFlashArtifacts();
      })
      .catch((err) => {
        stopProgress();
        closeBackupDialog();
        const msg = err && err.message ? err.message : String(err);
        setFlashStatus("backup-status", msg.length > 280 ? "Error: " + msg.slice(0, 277) + "…" : "Error: " + msg, true);
      });
  }

  let restoreUploadFile = null;
  let flashUploadFile = null;

  document.getElementById("flash-restore-upload")?.addEventListener("change", (e) => {
    restoreUploadFile = e.target.files?.[0] || null;
    const sel = document.getElementById("flash-restore-file");
    if (sel) { sel.value = ""; sel.selectedIndex = 0; }
  });
  document.getElementById("flash-flash-upload")?.addEventListener("change", (e) => {
    flashUploadFile = e.target.files?.[0] || null;
    const sel = document.getElementById("flash-flash-file");
    if (sel) { sel.value = ""; sel.selectedIndex = 0; }
  });

  document.getElementById("btn-flash-restore-choose")?.addEventListener("click", () => document.getElementById("flash-restore-upload")?.click());
  document.getElementById("btn-flash-flash-choose")?.addEventListener("click", () => document.getElementById("flash-flash-upload")?.click());

  function doRestore() {
    const port = document.getElementById("flash-port")?.value?.trim();
    let deviceId = document.getElementById("flash-device")?.value?.trim();
    const pathOpt = document.getElementById("flash-restore-file")?.value?.trim();
    if (!port) {
      setFlashStatus("restore-status", "Select a port.", true);
      return;
    }
    if (!deviceId) deviceId = getDeviceForPort(port);
    if (!deviceId) {
      setFlashStatus("restore-status", "Select a device (or click Refresh & detect devices).", true);
      return;
    }
    if (isFlashDeviceUf2(deviceId)) {
      const suggested = getDeviceForPort(port);
      if (suggested) {
        deviceId = suggested;
        const deviceSel = document.getElementById("flash-device");
        if (deviceSel) deviceSel.value = deviceId;
        updateFlashUf2Notice();
      } else {
        setFlashStatus("restore-status", "This device uses UF2; restore is not available here. Use the magnetic pogo cable. See FLASHING_UF2.md.", true);
        return;
      }
    }
    const fd = new FormData();
    fd.set("port", port);
    fd.set("device_id", deviceId);
    if (restoreUploadFile) {
      fd.set("file", restoreUploadFile);
    } else if (pathOpt) {
      fd.set("path", pathOpt);
    } else {
      setFlashStatus("restore-status", "Select a file or upload one.", true);
      return;
    }
    setFlashStatus("restore-status", "Restoring…", false);
    fetch("/api/flash/restore", { method: "POST", body: fd })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          setFlashStatus("restore-status", data.message || "Restore complete.", false);
        } else {
          setFlashStatus("restore-status", data.error || "Restore failed.", true);
        }
      })
      .catch((err) => setFlashStatus("restore-status", "Error: " + err.message, true));
  }

  function doFlash() {
    const port = document.getElementById("flash-port")?.value?.trim();
    let deviceId = document.getElementById("flash-device")?.value?.trim();
    const pathOpt = document.getElementById("flash-flash-file")?.value?.trim();
    if (!port) {
      setFlashStatus("flash-status", "Select a port.", true);
      return;
    }
    if (!deviceId) deviceId = getDeviceForPort(port);
    if (!deviceId) {
      setFlashStatus("flash-status", "Select a device (or click Refresh & detect devices).", true);
      return;
    }
    if (isFlashDeviceUf2(deviceId)) {
      const suggested = getDeviceForPort(port);
      if (suggested) {
        deviceId = suggested;
        const deviceSel = document.getElementById("flash-device");
        if (deviceSel) deviceSel.value = deviceId;
        updateFlashUf2Notice();
      } else {
        setFlashStatus("flash-status", "This device uses UF2; flash is not available here. Use the magnetic pogo cable. See FLASHING_UF2.md.", true);
        return;
      }
    }
    const fd = new FormData();
    fd.set("port", port);
    fd.set("device_id", deviceId);
    if (flashUploadFile) {
      fd.set("file", flashUploadFile);
    } else if (pathOpt) {
      fd.set("path", pathOpt);
    } else {
      setFlashStatus("flash-status", "Select a file or upload one.", true);
      return;
    }
    setFlashStatus("flash-status", "Flashing…", false);
    fetch("/api/flash/flash", { method: "POST", body: fd })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          setFlashStatus("flash-status", data.message || "Flash complete.", false);
        } else {
          setFlashStatus("flash-status", data.error || "Flash failed.", true);
        }
      })
      .catch((err) => setFlashStatus("flash-status", "Error: " + err.message, true));
  }

  function deleteSelectedFlashFile(selectEl, statusId) {
    const path = selectEl?.value?.trim();
    if (!path) {
      setFlashStatus(statusId, "Select a file from the list to delete.", true);
      return;
    }
    if (!confirm("Delete this file from disk?\n\n" + path)) return;
    setFlashStatus(statusId, "Deleting…", false);
    fetch("/api/flash/file", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          setFlashStatus(statusId, "File deleted.", false);
          loadFlashArtifacts();
        } else {
          setFlashStatus(statusId, data.error || "Delete failed.", true);
        }
      })
      .catch((err) => setFlashStatus(statusId, "Error: " + err.message, true));
  }

  function onFlashSectionClick(e) {
    const id = e.target && e.target.id ? e.target.id : (e.target.closest && e.target.closest("[id]") ? e.target.closest("[id]").id : "");
    if (id === "btn-flash-backup") { e.preventDefault(); doBackup(); return; }
    if (id === "btn-flash-restore") { e.preventDefault(); doRestore(); return; }
    if (id === "btn-flash-flash") { e.preventDefault(); doFlash(); return; }
    if (id === "btn-flash-delete-restore") { e.preventDefault(); deleteSelectedFlashFile(document.getElementById("flash-restore-file"), "restore-status"); return; }
    if (id === "btn-flash-delete-flash") { e.preventDefault(); deleteSelectedFlashFile(document.getElementById("flash-flash-file"), "flash-status"); return; }
  }
  const flashSection = document.getElementById("flash-section");
  if (flashSection) flashSection.addEventListener("click", onFlashSectionClick);
  document.getElementById("btn-flash-backup")?.addEventListener("click", (e) => { e.preventDefault(); doBackup(); });
  document.getElementById("btn-flash-restore")?.addEventListener("click", (e) => { e.preventDefault(); doRestore(); });
  document.getElementById("btn-flash-flash")?.addEventListener("click", (e) => { e.preventDefault(); doFlash(); });
  document.getElementById("btn-flash-delete-restore")?.addEventListener("click", () => {
    deleteSelectedFlashFile(document.getElementById("flash-restore-file"), "restore-status");
  });
  document.getElementById("btn-flash-delete-flash")?.addEventListener("click", () => {
    deleteSelectedFlashFile(document.getElementById("flash-flash-file"), "flash-status");
  });

  document.getElementById("btn-flash-build")?.addEventListener("click", () => {
    const deviceId = document.getElementById("flash-build-device")?.value?.trim();
    const firmwareId = document.getElementById("flash-build-firmware")?.value?.trim();
    const envName = document.getElementById("flash-build-env")?.value?.trim();
    const statusEl = document.getElementById("flash-build-status");
    if (!deviceId || !firmwareId || !envName) {
      setFlashStatus("build-status", "Select device, firmware, and env.", true);
      return;
    }
    const patchPaths = [];
    document.querySelectorAll('#flash-build-patches input[name="flash-patch"]:checked').forEach((cb) => {
      const v = cb.getAttribute("data-patch-path") || cb.value;
      if (v) patchPaths.push(v);
    });
    const clean = document.getElementById("flash-build-clean")?.checked || false;
    const verbose = document.getElementById("flash-build-verbose")?.checked || false;
    const flashAfter = document.getElementById("flash-build-flash-after")?.checked || false;
    let timeout = parseInt(document.getElementById("flash-build-timeout")?.value, 10);
    if (!timeout || timeout < 60) timeout = 300;
    if (timeout > 3600) timeout = 3600;
    const port = document.getElementById("flash-port")?.value?.trim() || "";
    const flashDeviceId = document.getElementById("flash-device")?.value?.trim() || "";
    if (flashAfter && (!port || !flashDeviceId)) {
      setFlashStatus("build-status", "Select port and device above for Flash after build.", true);
      return;
    }
    if (statusEl) statusEl.textContent = "Building…";
    const body = {
      device_id: deviceId,
      firmware_id: firmwareId,
      env_name: envName,
      patch_paths: patchPaths,
      clean,
      verbose,
      timeout,
      flash_after: flashAfter,
    };
    if (flashAfter) {
      body.port = port;
      body.flash_device_id = flashDeviceId;
    }
    fetch("/api/flash/build/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
      .then((r) => r.json().then((j) => ({ ok: r.ok, data: j })))
      .then(({ ok, data }) => {
        if (!ok || !data.success || !data.job?.job_id) {
          setFlashStatus("build-status", data.error || "Failed to start build", true);
          return;
        }
        const jobId = data.job.job_id;
        setFlashStatus("build-status", "Building (job " + jobId + ")…", false);
        return fetch("/api/flash/build/jobs/" + encodeURIComponent(jobId) + "/stream").then((resp) => {
          if (!resp.ok || !resp.body) throw new Error("Could not attach to build log stream");
          return consumeSseStream(resp, (ev) => {
            if (ev.log && statusEl) {
              statusEl.textContent = "[" + jobId + "] " + ev.log.slice(-160);
              statusEl.className = "flash-status";
            }
            if (ev.done && ev.job) {
              const j = ev.job;
              if (j.status === "succeeded") {
                let msg = "Built: " + (j.artifact_path || "");
                if (j.flashed) msg = "Built and flashed: " + (j.artifact_path || "");
                else if (j.flash_error) msg = "Built: " + (j.artifact_path || "") + ". Flash failed: " + j.flash_error;
                setFlashStatus("build-status", msg, !!j.flash_error);
                loadFlashArtifacts();
              } else {
                setFlashStatus("build-status", j.error || "Build failed", true);
              }
            }
          });
        });
      })
      .catch((err) => setFlashStatus("build-status", "Error: " + err.message, true));
  });

  document.getElementById("btn-flash-download")?.addEventListener("click", () => {
    const repoVal = document.getElementById("flash-download-repo")?.value?.trim();
    const tag = document.getElementById("flash-download-tag")?.value?.trim() || null;
    const assetFilter = document.getElementById("flash-download-filter")?.value?.trim() || null;
    const deviceId = document.getElementById("flash-device")?.value?.trim() || null;
    const statusEl = document.getElementById("flash-download-status");
    if (!repoVal || repoVal.indexOf("/") === -1) {
      setFlashStatus("download-status", "Select a repo (owner/repo).", true);
      return;
    }
    const [owner, repo] = repoVal.split("/").map((s) => s.trim());
    if (!owner || !repo) {
      setFlashStatus("download-status", "Invalid repo.", true);
      return;
    }
    if (statusEl) statusEl.textContent = "Downloading…";
    fetch("/api/flash/download-release", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ owner, repo, tag, device_id: deviceId, firmware_id: repo, asset_filter: assetFilter }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          setFlashStatus("download-status", "Saved: " + (data.path || ""), false);
          loadFlashArtifacts();
        } else {
          setFlashStatus("download-status", data.error || "Download failed", true);
        }
      })
      .catch((err) => setFlashStatus("download-status", "Error: " + err.message, true));
  });

  const btnFlashRefresh = document.getElementById("btn-flash-refresh");
  if (btnFlashRefresh) {
    btnFlashRefresh.addEventListener("click", () => {
      loadFlashPorts(true);
      loadFlashArtifacts();
    });
  }
  const flashFirmwareTargetSel = document.getElementById("flash-firmware-target");
  if (flashFirmwareTargetSel) {
    flashFirmwareTargetSel.addEventListener("change", loadFlashArtifacts);
  }

  loadFlashPorts(false);
  loadFlashDevices();
  loadFlashArtifacts();

  return { loadFlashPorts, loadFlashDevices, loadFlashArtifacts, loadFlashBuildConfig };
}
