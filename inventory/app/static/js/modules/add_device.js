/** Add Device wizard: vendor catalog, scaffolding, SDK install, and PDF datasheet analyzer. */
import { escapeHtml } from "./utils.js";

export function initAddDevice({ switchTab, openDetail }) {

  (function initAddDeviceWizard() {
    const vendorSelect = document.getElementById("device-wizard-vendor");
    const searchInput = document.getElementById("device-wizard-search");
    const listEl = document.getElementById("device-wizard-list");
    const formWrap = document.getElementById("device-wizard-form-wrap");
    const formId = document.getElementById("device-form-id");
    const formName = document.getElementById("device-form-name");
    const formMcu = document.getElementById("device-form-mcu");
    const formDatasheet = document.getElementById("device-form-datasheet");
    const formSchematic = document.getElementById("device-form-schematic");
    const formReposContainer = document.getElementById("device-form-firmware-repos");
    const btnAddRepo = document.getElementById("device-form-add-repo");
    const btnSubmit = document.getElementById("device-form-submit");
    const btnCancel = document.getElementById("device-form-cancel");
    const resultEl = document.getElementById("device-wizard-result");
    const panelAddDevice = document.getElementById("panel-add-device");
    const checkAddToInventory = document.getElementById("device-form-add-to-inventory");
    const inventoryCategoryWrap = document.getElementById("device-form-inventory-category-wrap");
    const inventoryCategorySelect = document.getElementById("device-form-inventory-category");
    const sdkRow = document.getElementById("device-form-sdk-row");
    const checkInstallSdk = document.getElementById("device-form-install-sdk");
    const sdkHint = document.getElementById("device-form-sdk-hint");
    const showImagesCheckbox = document.getElementById("device-wizard-show-images");
    const previewEl = document.getElementById("device-wizard-preview");
    const previewImg = document.getElementById("device-wizard-preview-img");
    const previewNameEl = document.getElementById("device-wizard-preview-name");

    const FLASHER_IMG_BASE = "https://flasher.meshtastic.org/img/devices";

    if (!listEl || !formWrap) return;

    const dropZone = document.getElementById("datasheet-drop-zone");
    const fileInput = document.getElementById("datasheet-file-input");
    const dropText = document.getElementById("datasheet-drop-text");
    const analyzingEl = document.getElementById("datasheet-analyzing");
    const resultElDs = document.getElementById("datasheet-result");
    if (dropZone && fileInput) {
      dropZone.addEventListener("click", (e) => {
        if (e.target === fileInput) return;
        fileInput.click();
      });
      fileInput.addEventListener("change", () => {
        const file = fileInput.files?.[0];
        if (file && file.type === "application/pdf") doDatasheetUpload(file);
        fileInput.value = "";
      });
      dropZone.addEventListener("dragover", (e) => { e.preventDefault(); dropZone.classList.add("dragover"); });
      dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
      dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropZone.classList.remove("dragover");
        const file = e.dataTransfer?.files?.[0];
        if (file && file.type === "application/pdf") doDatasheetUpload(file);
      });
    }
    function doDatasheetUpload(file) {
      if (!resultElDs || !analyzingEl || !dropText) return;
      resultElDs.hidden = true;
      resultElDs.className = "datasheet-result";
      dropText.hidden = true;
      analyzingEl.hidden = false;
      const fd = new FormData();
      fd.append("file", file);
      fetch("/api/devices/analyze-datasheet", { method: "POST", body: fd })
        .then((r) => r.json().then((j) => ({ ok: r.ok, ...j })))
        .then((data) => {
          dropText.hidden = false;
          analyzingEl.hidden = true;
          resultElDs.hidden = false;
          if (data.error) {
            resultElDs.className = "datasheet-result error";
            resultElDs.innerHTML = "<strong>Error</strong>: " + escapeHtml(data.error);
            return;
          }
          if (data.action === "assign") {
            resultElDs.className = "datasheet-result assign";
            resultElDs.innerHTML = "<strong>Matched</strong>: " + escapeHtml(data.message || "") +
              (data.design_context_path ? " <span class=\"datasheet-result-path\">Context: " + escapeHtml(data.design_context_path) + "</span>" : "") +
              (data.item_id ? " <a href=\"#\" data-tab=\"inventory\" data-open-item=\"" + escapeHtml(data.item_id) + "\">View in inventory</a>" : "");
            resultElDs.querySelector("[data-open-item]")?.addEventListener("click", (e) => {
              e.preventDefault();
              switchTab("inventory");
              openDetail(data.item_id);
            });
          } else {
            resultElDs.className = "datasheet-result create";
            const ex = data.extracted || {};
            let html = "<strong>New device suggested</strong>: " + escapeHtml(ex.name || data.suggested_id || "device") +
              (data.design_context_path ? " <span class=\"datasheet-result-path\">Context: " + escapeHtml(data.design_context_path) + "</span>" : "") +
              "<div class=\"datasheet-result-actions\"><button type=\"button\" class=\"btn-refresh datasheet-create-device-btn\">Create device structure</button></div>";
            resultElDs.innerHTML = html;
            resultElDs.querySelector(".datasheet-create-device-btn")?.addEventListener("click", () => {
              if (formId) formId.value = data.suggested_id || "";
              if (formName) formName.value = (ex.name || data.suggested_id || "").trim();
              if (formMcu) formMcu.value = (ex.mcu || "").trim();
              if (inventoryCategorySelect) inventoryCategorySelect.value = (ex.category || "controller").trim();
              if (checkAddToInventory) checkAddToInventory.checked = true;
              if (inventoryCategoryWrap) inventoryCategoryWrap.hidden = false;
              formWrap.hidden = false;
              resultElDs.scrollIntoView({ behavior: "smooth", block: "nearest" });
            });
          }
        })
        .catch((err) => {
          dropText.hidden = false;
          analyzingEl.hidden = true;
          resultElDs.hidden = true;
          resultElDs.className = "datasheet-result error";
          resultElDs.innerHTML = "<strong>Error</strong>: " + escapeHtml(err.message || "Upload failed");
          resultElDs.hidden = false;
        });
    }

    checkAddToInventory?.addEventListener("change", () => {
      if (inventoryCategoryWrap) inventoryCategoryWrap.hidden = !checkAddToInventory.checked;
    });

    showImagesCheckbox?.addEventListener("change", () => {
      if (!previewEl) return;
      if (showImagesCheckbox.checked) {
        previewEl.hidden = false;
        previewEl.setAttribute("aria-hidden", "false");
        updatePreview(selectedDevice);
      } else {
        previewEl.hidden = true;
        previewEl.setAttribute("aria-hidden", "true");
        selectedDevice = null;
        updatePreview(null);
      }
    });

    let catalogData = { vendors: [], devices: [] };
    let selectedVendor = "";
    let selectedDevice = null;
    let flasherImageBase = FLASHER_IMG_BASE;

    function updatePreview(device) {
      if (!previewEl || !previewImg || !previewNameEl) return;
      if (showImagesCheckbox && !showImagesCheckbox.checked) return;
      if (device && device.flasher_image) {
        previewImg.src = (flasherImageBase || FLASHER_IMG_BASE).replace(/\/$/, "") + "/" + device.flasher_image;
        previewImg.alt = device.name || "";
        previewNameEl.textContent = device.name || "";
        previewImg.hidden = false;
      } else {
        previewImg.removeAttribute("src");
        previewImg.alt = "";
        previewNameEl.textContent = "Select a device";
        previewImg.hidden = true;
      }
    }

    function buildCatalogQuery() {
      const params = new URLSearchParams();
      const v = (vendorSelect?.value || "").trim();
      const q = (searchInput?.value || "").trim();
      if (v) params.set("vendor", v);
      if (q) params.set("q", q);
      return params.toString();
    }

    function renderDeviceList(devices, vendors) {
      const byVendor = {};
      vendors.forEach((vr) => { byVendor[vr.id] = vr.name; });
      devices.forEach((d) => {
        const v = d.vendor || "other";
        if (!byVendor[v]) byVendor[v] = v;
        if (!byVendor[v + "_list"]) byVendor[v + "_list"] = [];
        byVendor[v + "_list"].push(d);
      });
      const vendorOrder = vendors.length ? vendors.map((v) => v.id) : Object.keys(byVendor).filter((k) => !k.endsWith("_list"));
      let html = "";
      vendorOrder.forEach((vid) => {
        const list = byVendor[vid + "_list"] || devices.filter((d) => (d.vendor || "") === vid);
        const label = byVendor[vid] || vid;
        if (!list.length) return;
        html += '<div class="add-device-vendor-group">';
        html += '<button type="button" class="add-device-vendor-toggle" aria-expanded="true" data-vendor="' + escapeHtml(vid) + '">' + escapeHtml(label) + ' <span class="add-device-vendor-count">' + list.length + '</span></button>';
        html += '<div class="add-device-vendor-devices">';
        list.forEach((d) => {
          const inLab = d.already_in_lab;
          const flasherImg = d.flasher_image ? escapeHtml(d.flasher_image) : "";
          html += '<div class="add-device-row" data-id="' + escapeHtml(d.id) + '" data-name="' + escapeHtml(d.name || d.id) + '" data-mcu="' + escapeHtml(d.mcu || "") + '" data-vendor="' + escapeHtml(byVendor[d.vendor] || d.vendor || "") + '" data-vendor-id="' + escapeHtml(d.vendor || "") + '"' + (flasherImg ? ' data-flasher-image="' + flasherImg + '"' : "") + '>';
          html += '<span class="add-device-row-name">' + escapeHtml(d.name || d.id) + '</span>';
          html += ' <span class="add-device-row-mcu">' + escapeHtml(d.mcu || "") + '</span>';
          if (inLab) html += ' <span class="add-device-badge">Already in lab</span>';
          else html += ' <button type="button" class="add-device-row-add btn-refresh">Add</button>';
          html += '</div>';
        });
        html += "</div></div>";
      });
      listEl.innerHTML = html || "<p class=\"add-device-empty\">No devices match. Try another vendor or search.</p>";

      listEl.querySelectorAll(".add-device-vendor-toggle").forEach((btn) => {
        btn.addEventListener("click", () => {
          const expanded = btn.getAttribute("aria-expanded") !== "false";
          btn.setAttribute("aria-expanded", expanded ? "false" : "true");
          btn.nextElementSibling.classList.toggle("add-device-vendor-collapsed", expanded);
        });
      });
      listEl.querySelectorAll(".add-device-row-add").forEach((btn) => {
        btn.addEventListener("click", () => {
          const row = btn.closest(".add-device-row");
          if (!row) return;
          const id = row.getAttribute("data-id");
          const name = row.getAttribute("data-name");
          const mcu = row.getAttribute("data-mcu") || "";
          const vendor = row.getAttribute("data-vendor") || "";
          const vendorId = row.getAttribute("data-vendor-id") || "";
          const flasherImage = row.getAttribute("data-flasher-image") || "";
          if (formId) formId.value = id || "";
          if (formName) formName.value = name || "";
          if (formMcu) formMcu.value = mcu || "";
          if (formDatasheet) formDatasheet.value = "";
          if (formSchematic) formSchematic.value = "";
          if (formReposContainer) {
            formReposContainer.innerHTML = '<input type="url" class="device-form-repo" placeholder="https://github.com/…" autocomplete="off">';
          }
          if (checkAddToInventory) checkAddToInventory.checked = false;
          if (inventoryCategoryWrap) inventoryCategoryWrap.hidden = true;
          if (inventoryCategorySelect) {
            inventoryCategorySelect.value = (vendorId === "raspberry_pi" || vendorId === "pine64") ? "sbc" : "controller";
          }
          const catalogDevice = (catalogData.devices || []).find((d) => (d.id || "") === (id || ""));
          const hasSdk = catalogDevice && catalogDevice.sdk && catalogDevice.sdk.available;
          if (sdkRow) sdkRow.hidden = !hasSdk;
          if (checkInstallSdk) checkInstallSdk.checked = hasSdk && (catalogDevice.sdk.default_install !== false);
          if (sdkHint && hasSdk && catalogDevice.sdk.platform_id) {
            sdkHint.textContent = "PlatformIO platform \"" + (catalogDevice.sdk.platform_id || "") + "\" will be installed so builds work for this device.";
          }
          if (resultEl) resultEl.textContent = "";
          selectedVendor = vendor || "";
          selectedDevice = flasherImage ? { flasher_image: flasherImage, name: name || "" } : null;
          if (showImagesCheckbox && showImagesCheckbox.checked && previewEl) {
            previewEl.hidden = false;
            previewEl.setAttribute("aria-hidden", "false");
            updatePreview(selectedDevice);
          }
          formWrap.hidden = false;
        });
      });
      listEl.querySelectorAll(".add-device-row").forEach((row) => {
        if (row.querySelector(".add-device-row-add")) return;
        row.addEventListener("click", () => {
          const addBtn = row.querySelector(".add-device-row-add");
          if (addBtn) addBtn.click();
        });
      });
      if (showImagesCheckbox && previewEl) {
        listEl.querySelectorAll(".add-device-row[data-flasher-image]").forEach((row) => {
          row.addEventListener("mouseenter", () => {
            if (!showImagesCheckbox.checked) return;
            const img = row.getAttribute("data-flasher-image");
            const name = row.getAttribute("data-name") || "";
            if (img) updatePreview({ flasher_image: img, name: name });
          });
          row.addEventListener("mouseleave", () => {
            if (!showImagesCheckbox.checked) return;
            updatePreview(selectedDevice);
          });
        });
        if (showImagesCheckbox.checked) {
          previewEl.hidden = false;
          previewEl.setAttribute("aria-hidden", "false");
          updatePreview(selectedDevice);
        }
      }
    }

    function loadDeviceCatalog() {
      const query = buildCatalogQuery();
      fetch("/api/devices/catalog" + (query ? "?" + query : ""))
        .then((r) => r.json())
        .then((data) => {
          catalogData = data;
          flasherImageBase = data.flasher_image_base || FLASHER_IMG_BASE;
          const vendors = data.vendors || [];
          const devices = data.devices || [];
          if (vendorSelect) {
            vendorSelect.innerHTML = '<option value="">All vendors</option>' + vendors.map((v) => '<option value="' + escapeHtml(v.id) + '">' + escapeHtml(v.name) + '</option>').join("");
          }
          renderDeviceList(devices, vendors);
        })
        .catch((err) => {
          listEl.innerHTML = "<p class=\"add-device-empty\">Failed to load catalog: " + escapeHtml(err.message) + "</p>";
        });
    }

    function onAddDeviceTabVisible() {
      if (catalogData.vendors.length === 0) loadDeviceCatalog();
    }

    const observer = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "hidden") {
          if (panelAddDevice && !panelAddDevice.hidden) onAddDeviceTabVisible();
        }
      });
    });
    if (panelAddDevice) observer.observe(panelAddDevice, { attributes: true });

    vendorSelect?.addEventListener("change", loadDeviceCatalog);
    searchInput?.addEventListener("input", () => { if (searchInput.value.trim().length >= 2 || searchInput.value.trim() === "") loadDeviceCatalog(); });
    searchInput?.addEventListener("keydown", (e) => { if (e.key === "Enter") loadDeviceCatalog(); });

    btnAddRepo?.addEventListener("click", () => {
      const input = document.createElement("input");
      input.type = "url";
      input.className = "device-form-repo";
      input.placeholder = "https://github.com/…";
      input.setAttribute("autocomplete", "off");
      formReposContainer?.appendChild(input);
    });

    btnCancel?.addEventListener("click", () => {
      formWrap.hidden = true;
    });

    btnSubmit?.addEventListener("click", () => {
      const device_id = (formId?.value || "").trim();
      const name = (formName?.value || "").trim();
      const mcu = (formMcu?.value || "").trim();
      const vendor = selectedVendor.trim();
      if (!device_id && !name) {
        if (resultEl) { resultEl.textContent = "Enter device ID or name."; resultEl.className = "flash-status flash-error"; }
        return;
      }
      const repoInputs = formReposContainer?.querySelectorAll(".device-form-repo") || [];
      const firmware_repos = [];
      repoInputs.forEach((inp) => { const v = (inp.value || "").trim(); if (v) firmware_repos.push(v); });
      const doc_links = {
        datasheet: (formDatasheet?.value || "").trim() || undefined,
        schematic: (formSchematic?.value || "").trim() || undefined,
        firmware_repos: firmware_repos.length ? firmware_repos : undefined,
      };
      if (resultEl) { resultEl.textContent = "Creating…"; resultEl.className = "flash-status"; }
      const add_to_inventory = !!(checkAddToInventory?.checked);
      const inventory_category = (inventoryCategorySelect?.value || "controller").trim();
      const install_sdk = sdkRow && !sdkRow.hidden ? !!(checkInstallSdk?.checked) : false;
      fetch("/api/devices/scaffold", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          device_id: device_id || name,
          name: name || device_id,
          vendor,
          mcu,
          doc_links,
          add_to_inventory,
          inventory_category: add_to_inventory ? inventory_category : undefined,
          install_sdk,
        }),
      })
        .then((r) => r.json().then((data) => ({ ok: r.ok, data })))
        .then(({ ok, data }) => {
          if (ok && data.success) {
            let msg = "Created: " + (data.paths?.device_dir || "") + ".";
            if (data.sdk_message) msg += " SDK: " + data.sdk_message + ".";
            if (data.paths?.sdk_install_error) msg += " (SDK install failed: " + data.paths.sdk_install_error + ")";
            if (data.paths?.inventory_file) msg += " Added to " + data.paths.inventory_file + " and synced to DB.";
            msg += " Add more or refresh the list.";
            if (resultEl) { resultEl.textContent = msg; resultEl.className = "flash-status flash-ok"; }
            formWrap.hidden = true;
            loadDeviceCatalog();
          } else {
            if (resultEl) { resultEl.textContent = data.error || "Failed"; resultEl.className = "flash-status flash-error"; }
          }
        })
        .catch((err) => {
          if (resultEl) { resultEl.textContent = "Error: " + err.message; resultEl.className = "flash-status flash-error"; }
        });
    });
  })();
}
