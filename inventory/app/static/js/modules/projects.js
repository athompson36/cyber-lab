/** Project planning: templates, BOM, cost, 2D PCB canvas, 3D Three.js preview, AI stream, exports. */
import { escapeHtml, setupVoiceInput } from "./utils.js";

export function initProjects() {
  // --- Project planning ---
  let currentProjectId = "";
  let currentBom = [];
  let currentMessages = [];
  let currentDesign = { pin_outs: [], wiring: [], schematic: "", enclosure: "" };
  let projectTemplatesData = { controllers: [], templates_by_controller: {} };

  function loadProjectTemplates() {
    fetch("/api/projects/templates")
      .then((r) => r.json())
      .then((data) => {
        projectTemplatesData.controllers = data.controllers || [];
        projectTemplatesData.templates_by_controller = data.templates_by_controller || {};
        projectTemplatesData.inventory_controller_ids = data.inventory_controller_ids || [];
        const sel = document.getElementById("project-controller");
        if (!sel) return;
        const cur = sel.value;
        const inInv = projectTemplatesData.inventory_controller_ids || [];
        const controllers = projectTemplatesData.controllers || [];
        const ordered = inInv.length
          ? inInv.map((id) => controllers.find((c) => c.id === id)).filter(Boolean).concat(controllers.filter((c) => !inInv.includes(c.id)))
          : controllers;
        sel.innerHTML = '<option value="">— Select —</option>' + ordered.map((c) => '<option value="' + escapeHtml(c.id) + '">' + escapeHtml(c.name || c.id) + (inInv.includes(c.id) ? " ✓" : "") + "</option>").join("");
        if (cur) sel.value = cur;
        else if (inInv.length) sel.value = inInv[0];
        onProjectControllerChange();
      })
      .catch(() => {});
  }

  function onProjectControllerChange() {
    const controllerId = document.getElementById("project-controller")?.value?.trim() || "";
    const wrap = document.getElementById("project-templates-wrap");
    const listEl = document.getElementById("project-templates-list");
    if (!wrap || !listEl) return;
    if (!controllerId) {
      wrap.hidden = true;
      listEl.innerHTML = "";
      return;
    }
    const templates = projectTemplatesData.templates_by_controller[controllerId] || [];
    if (templates.length === 0) {
      wrap.hidden = true;
      listEl.innerHTML = "";
      return;
    }
    wrap.hidden = false;
    listEl.innerHTML = templates
      .map(
        (t) =>
          '<button type="button" class="project-template-card" data-controller="' + escapeHtml(controllerId) + '" data-template-id="' + escapeHtml(t.id) + '">' +
          "<strong>" + escapeHtml(t.name || t.id) + "</strong>" +
          (t.description ? "<span class=\"project-template-desc\">" + escapeHtml(t.description) + "</span>" : "") +
          "</button>"
      )
      .join("");
    listEl.querySelectorAll(".project-template-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cid = btn.getAttribute("data-controller") || "";
        const tid = btn.getAttribute("data-template-id") || "";
        const templatesForController = projectTemplatesData.templates_by_controller[cid] || [];
        const t = templatesForController.find((x) => x.id === tid);
        if (!t) return;
        const titleEl = document.getElementById("project-title");
        const descEl = document.getElementById("project-description");
        const msgEl = document.getElementById("project-message");
        if (titleEl) titleEl.value = t.name || t.id || "";
        if (descEl) descEl.value = t.description || "";
        if (msgEl) msgEl.value = t.prompt || "";
      });
    });
  }

  document.getElementById("project-controller")?.addEventListener("change", onProjectControllerChange);

  function loadProjectsList() {
    const sel = document.getElementById("project-select");
    if (!sel) return;
    fetch("/api/projects")
      .then((r) => r.json())
      .then((data) => {
        const list = data.projects || [];
        const cur = sel.value;
        sel.innerHTML = '<option value="">— New or select —</option>' + list.map((p) => '<option value="' + escapeHtml(p.id) + '">' + escapeHtml(p.title || p.id) + "</option>").join("");
        if (cur) sel.value = cur;
      })
      .catch(() => {});
  }

  const BOM_ADD_CATEGORIES = ["component", "board", "module", "tool", "other"];

  function formatCurrency(n) {
    if (n == null || isNaN(n) || n === "") return "—";
    const num = Number(n);
    if (num === 0) return "$0.00";
    return "$" + num.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function computeBomTotal(bom) {
    const rows = bom || [];
    let total = 0;
    for (let i = 0; i < rows.length; i++) {
      const qty = Number(rows[i].quantity) || 0;
      const up = Number(rows[i].unit_price);
      if (!isNaN(up) && up >= 0) total += qty * up;
    }
    return total;
  }

  function updateProjectCost() {
    const el = document.getElementById("project-cost-summary");
    if (!el) return;
    const total = computeBomTotal(currentBom);
    const hasAnyPrice = (currentBom || []).some((r) => r.unit_price != null && r.unit_price !== "" && !isNaN(Number(r.unit_price)));
    if (!hasAnyPrice && total === 0) {
      el.textContent = "";
      el.className = "project-cost-summary";
      return;
    }
    el.textContent = "Project cost: " + formatCurrency(total);
    el.className = "project-cost-summary project-cost-summary-visible";
  }

  function renderBom(bom) {
    const tbody = document.getElementById("project-bom-tbody");
    if (!tbody) return;
    const rows = bom || [];
    const projectId = currentProjectId;
    tbody.innerHTML = rows
      .map(
        (r, idx) => {
          const catOpts = BOM_ADD_CATEGORIES.map((c) => '<option value="' + escapeHtml(c) + '">' + escapeHtml(c) + "</option>").join("");
          const qty = Number(r.quantity) || 0;
          const up = r.unit_price != null && r.unit_price !== "" ? Number(r.unit_price) : NaN;
          const lineTotal = !isNaN(up) && up >= 0 ? qty * up : null;
          const upVal = (r.unit_price != null && r.unit_price !== "") ? String(r.unit_price) : "";
          return (
            "<tr data-bom-index=\"" + idx + "\">" +
            "<td>" + escapeHtml(r.name || "—") + "</td>" +
            "<td>" + escapeHtml(r.part_number || "—") + "</td>" +
            "<td>" + (r.quantity ?? "—") + "</td>" +
            "<td><input type=\"number\" step=\"0.01\" min=\"0\" placeholder=\"0\" class=\"bom-unit-price\" data-index=\"" + idx + "\" value=\"" + escapeHtml(upVal) + "\" aria-label=\"Unit price for row " + (idx + 1) + "\"></td>" +
            "<td class=\"bom-line-total\">" + (lineTotal != null ? formatCurrency(lineTotal) : "—") + "</td>" +
            "<td>" + (r.qty_on_hand != null ? r.qty_on_hand : "—") + "</td>" +
            "<td>" + (r.shortfall != null && r.shortfall > 0 ? r.shortfall : "—") + "</td>" +
            "<td class=\"bom-actions\">" +
            "<button type=\"button\" class=\"bom-remove-btn\" data-index=\"" + idx + "\">Remove from BOM</button> " +
            "<select class=\"bom-add-category\" data-index=\"" + idx + "\"><option value=\"\">Category</option>" + catOpts + "</select> " +
            "<button type=\"button\" class=\"bom-add-to-inv-btn\" data-index=\"" + idx + "\">Add to inventory</button>" +
            "</td></tr>"
          );
        }
      )
      .join("");
    tbody.querySelectorAll(".bom-unit-price").forEach((input) => {
      const idx = parseInt(input.getAttribute("data-index"), 10);
      input.addEventListener("input", () => {
        const val = input.value.trim();
        if (!currentBom[idx]) return;
        currentBom[idx].unit_price = val === "" ? undefined : (parseFloat(val) || 0);
        const qty = Number(currentBom[idx].quantity) || 0;
        const up = Number(currentBom[idx].unit_price);
        const lineEl = input.closest("tr")?.querySelector(".bom-line-total");
        if (lineEl) lineEl.textContent = (!isNaN(up) && up >= 0) ? formatCurrency(qty * up) : "—";
        updateProjectCost();
      });
      input.addEventListener("change", () => {
        const val = input.value.trim();
        if (!currentBom[idx]) return;
        currentBom[idx].unit_price = val === "" ? undefined : (parseFloat(val) || 0);
        updateProjectCost();
      });
    });
    tbody.querySelectorAll(".bom-remove-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const index = parseInt(btn.getAttribute("data-index"), 10);
        if (!projectId) return;
        fetch("/api/projects/" + encodeURIComponent(projectId) + "/bom/items/" + index, { method: "DELETE" })
          .then((r) => r.json())
          .then((data) => {
            if (data.error) throw new Error(data.error);
            currentBom = data.parts_bom || [];
            renderBom(currentBom);
            updateProjectCost();
          })
          .catch((err) => alert(err.message));
      });
    });
    tbody.querySelectorAll(".bom-add-to-inv-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const index = parseInt(btn.getAttribute("data-index"), 10);
        const row = btn.closest("tr");
        const select = row ? row.querySelector(".bom-add-category") : null;
        const category = (select && select.value || "component").trim();
        if (!projectId) return;
        fetch("/api/inventory/from-bom", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_id: projectId, bom_index: index, category }),
        })
          .then((r) => r.json())
          .then((data) => {
            if (data.error) throw new Error(data.error);
            alert(data.message || "Added to inventory. Run scripts/build_db.py to refresh the database.");
          })
          .catch((err) => alert(err.message));
      });
    });
    updateProjectCost();
  }

  function renderProjectMessages(msgs) {
    const el = document.getElementById("project-messages");
    if (!el) return;
    const list = msgs || [];
    el.innerHTML = list
      .map((m) => '<div class="project-msg project-msg-' + escapeHtml(m.role || "user") + '">' + escapeHtml(m.content || "").slice(0, 2000) + "</div>")
      .join("");
    el.scrollTop = el.scrollHeight;
  }

  function renderDesign(design) {
    const d = design || currentDesign;
    const pinoutTbody = document.getElementById("project-pinout-tbody");
    if (pinoutTbody) {
      const rows = d.pin_outs || [];
      pinoutTbody.innerHTML = rows
        .map((r) => "<tr><td>" + escapeHtml(r.pin || "—") + "</td><td>" + escapeHtml(r.function || "—") + "</td><td>" + escapeHtml(r.notes || "—") + "</td></tr>")
        .join("");
    }
    const wiringTbody = document.getElementById("project-wiring-tbody");
    if (wiringTbody) {
      const rows = d.wiring || [];
      wiringTbody.innerHTML = rows
        .map((r) => "<tr><td>" + escapeHtml(r.from || "—") + "</td><td>" + escapeHtml(r.to || "—") + "</td><td>" + escapeHtml(r.net || "—") + "</td></tr>")
        .join("");
    }
    const schematicEl = document.getElementById("project-schematic-text");
    if (schematicEl) schematicEl.textContent = d.schematic || "";
    const enclosureEl = document.getElementById("project-enclosure-text");
    if (enclosureEl) enclosureEl.textContent = d.enclosure || "";
    drawPcbPreview(d);
    update3dPreview(d);
  }

  function parseBoardSizeMm(design) {
    const text = [design.schematic || "", design.enclosure || ""].join(" ");
    const m = text.match(/(\d+)\s*[x×]\s*(\d+)(?:\s*[x×]\s*(\d+))?\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)/i);
    if (m) return { w: Math.min(200, Math.max(20, parseInt(m[1], 10))), h: Math.min(200, Math.max(20, parseInt(m[2], 10))) };
    return { w: 80, h: 60 };
  }

  function drawPcbPreview(design) {
    const canvas = document.getElementById("project-pcb-preview");
    if (!canvas) return;
    const d = design || currentDesign;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const cw = 400;
    const ch = 280;
    if (canvas.width !== cw) canvas.width = cw;
    if (canvas.height !== ch) canvas.height = ch;
    const pad = 24;
    const { w: boardW, h: boardH } = parseBoardSizeMm(d);
    const scaleMm = Math.min((cw - pad * 2) / boardW, (ch - pad * 2) / boardH);
    const ox = (cw - boardW * scaleMm) / 2;
    const oy = (ch - boardH * scaleMm) / 2;
    ctx.fillStyle = "#0d1117";
    ctx.fillRect(0, 0, cw, ch);
    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 1;
    ctx.strokeRect(0, 0, cw, ch);
    ctx.fillStyle = "#21262d";
    ctx.strokeStyle = "#58a6ff";
    ctx.lineWidth = 2;
    ctx.fillRect(ox, oy, boardW * scaleMm, boardH * scaleMm);
    ctx.strokeRect(ox, oy, boardW * scaleMm, boardH * scaleMm);
    const wiring = d.wiring || [];
    const pinOuts = d.pin_outs || [];
    const refs = new Set();
    wiring.forEach((r) => {
      if (r.from) refs.add(r.from.split(/[.]/)[0] || r.from);
      if (r.to) refs.add(r.to.split(/[.]/)[0] || r.to);
    });
    if (refs.size === 0 && pinOuts.length) refs.add("MCU");
    const refList = Array.from(refs).slice(0, 8);
    const compW = (boardW * scaleMm * 0.9) / Math.max(1, refList.length);
    const compH = Math.min(20, boardH * scaleMm * 0.25);
    ctx.fillStyle = "#388bfd";
    ctx.strokeStyle = "#58a6ff";
    ctx.font = "10px system-ui, sans-serif";
    refList.forEach((ref, i) => {
      const x = ox + (boardW * scaleMm - refList.length * (compW + 4)) / 2 + i * (compW + 4) + 2;
      const y = oy + boardH * scaleMm / 2 - compH / 2;
      ctx.fillStyle = "#238636";
      ctx.fillRect(x, y, compW, compH);
      ctx.strokeStyle = "#2ea043";
      ctx.strokeRect(x, y, compW, compH);
      ctx.fillStyle = "#c9d1d9";
      ctx.textAlign = "center";
      ctx.fillText(ref, x + compW / 2, y + compH / 2 + 3);
    });
    ctx.textAlign = "left";
  }

  let scene3d = null;
  let camera3d = null;
  let renderer3d = null;
  let controls3d = null;
  let enclosureMesh3d = null;
  let animationId3d = null;

  function init3dPreview() {
    const container = document.getElementById("project-3d-preview");
    if (!container || typeof THREE === "undefined") return;
    if (scene3d) return;
    const width = container.clientWidth;
    const height = container.clientHeight || 280;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0d1117);
    const camera = new THREE.PerspectiveCamera(50, width / height, 1, 1000);
    camera.position.set(120, 80, 120);
    camera.lookAt(0, 0, 0);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    container.appendChild(renderer.domElement);
    const controls = new THREE.OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.05;
    const ambient = new THREE.AmbientLight(0x404060);
    scene.add(ambient);
    const dir = new THREE.DirectionalLight(0xffffff, 0.8);
    dir.position.set(40, 60, 40);
    scene.add(dir);
    const geo = new THREE.BoxGeometry(80, 30, 60);
    const mat = new THREE.MeshPhongMaterial({ color: 0x21262d, transparent: true, opacity: 0.95 });
    const box = new THREE.Mesh(geo, mat);
    box.position.set(0, 0, 0);
    scene.add(box);
    scene3d = scene;
    camera3d = camera;
    renderer3d = renderer;
    controls3d = controls;
    enclosureMesh3d = box;
    function animate() {
      animationId3d = requestAnimationFrame(animate);
      if (controls3d) controls3d.update();
      if (renderer3d && scene3d && camera3d) renderer3d.render(scene3d, camera3d);
    }
    animate();
    window.addEventListener("resize", on3dPreviewResize);
  }

  function on3dPreviewResize() {
    const container = document.getElementById("project-3d-preview");
    if (!container || !renderer3d || !camera3d) return;
    const w = container.clientWidth;
    const h = container.clientHeight || 280;
    renderer3d.setSize(w, h);
    camera3d.aspect = w / h;
    camera3d.updateProjectionMatrix();
  }

  function parseEnclosureMm(design) {
    const text = design.enclosure || "";
    const m = text.match(/(\d+)\s*[x×]\s*(\d+)\s*[x×]\s*(\d+)\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)\s*mm\s*[x×]\s*(\d+)/i);
    if (m) return { w: Math.min(300, Math.max(10, parseInt(m[1], 10))), d: Math.min(300, Math.max(10, parseInt(m[2], 10))), h: Math.min(200, Math.max(10, parseInt(m[3], 10))) };
    const m2 = text.match(/(\d+)\s*[x×]\s*(\d+)\s*mm/i);
    if (m2) return { w: Math.min(300, parseInt(m2[1], 10)), d: Math.min(300, parseInt(m2[2], 10)), h: 30 };
    return { w: 80, d: 60, h: 30 };
  }

  function update3dPreview(design) {
    const container = document.getElementById("project-3d-preview");
    if (!container) return;
    if (typeof THREE === "undefined") {
      init3dPreviewWhenReady(design);
      return;
    }
    if (!scene3d) init3dPreview();
    if (!enclosureMesh3d) return;
    const dim = parseEnclosureMm(design || currentDesign);
    enclosureMesh3d.geometry.dispose();
    enclosureMesh3d.geometry = new THREE.BoxGeometry(dim.w, dim.h, dim.d);
    enclosureMesh3d.position.set(0, 0, 0);
  }

  function init3dPreviewWhenReady(design) {
    if (typeof THREE !== "undefined") {
      init3dPreview();
      update3dPreview(design);
      return;
    }
    setTimeout(() => init3dPreviewWhenReady(design), 100);
  }

  function setProjectExportLinks(projectId) {
    if (!projectId) {
      ["btn-export-pinout", "btn-export-wiring", "btn-export-schematic", "btn-export-enclosure"].forEach((id) => {
        const a = document.getElementById(id);
        if (a) a.href = "#";
      });
      return;
    }
    const base = "/api/projects/" + encodeURIComponent(projectId) + "/export/";
    const pinout = document.getElementById("btn-export-pinout");
    if (pinout) pinout.href = base + "pinout";
    const wiring = document.getElementById("btn-export-wiring");
    if (wiring) wiring.href = base + "wiring";
    const schematic = document.getElementById("btn-export-schematic");
    if (schematic) schematic.href = base + "schematic";
    const enclosure = document.getElementById("btn-export-enclosure");
    if (enclosure) enclosure.href = base + "enclosure";
  }

  function openProject(projectId) {
    currentProjectId = projectId || "";
    const titleEl = document.getElementById("project-title");
    const descEl = document.getElementById("project-description");
    const digiLink = document.getElementById("btn-bom-digikey");
    const mouserLink = document.getElementById("btn-bom-mouser");
    if (!projectId) {
      if (titleEl) titleEl.value = "";
      if (descEl) descEl.value = "";
      currentMessages = [];
      currentBom = [];
      currentDesign = { pin_outs: [], wiring: [], schematic: "", enclosure: "" };
      renderProjectMessages([]);
      renderBom([]);
      renderDesign(currentDesign);
      if (digiLink) digiLink.href = "#";
      if (mouserLink) mouserLink.href = "#";
      setProjectExportLinks("");
      return;
    }
    fetch("/api/projects/" + encodeURIComponent(projectId))
      .then((r) => {
        if (!r.ok) throw new Error("Not found");
        return r.json();
      })
      .then((proj) => {
        if (titleEl) titleEl.value = proj.title || "";
        if (descEl) descEl.value = proj.description || "";
        currentMessages = proj.conversation || [];
        currentBom = proj.parts_bom || [];
        currentDesign = {
          pin_outs: proj.pin_outs || [],
          wiring: proj.wiring || [],
          schematic: proj.schematic || "",
          enclosure: proj.enclosure || "",
        };
        const controllerSel = document.getElementById("project-controller");
        if (controllerSel) {
          const preferred = (proj.controller || "").trim() || (projectTemplatesData.inventory_controller_ids || [])[0];
          if (preferred && Array.from(controllerSel.options).some((o) => o.value === preferred)) controllerSel.value = preferred;
          onProjectControllerChange();
        }
        renderProjectMessages(currentMessages);
        renderBom(currentBom);
        renderDesign(currentDesign);
        updateProjectCost();
        if (digiLink) digiLink.href = "/api/projects/" + encodeURIComponent(projectId) + "/bom/digikey";
        if (mouserLink) mouserLink.href = "/api/projects/" + encodeURIComponent(projectId) + "/bom/mouser";
        setProjectExportLinks(projectId);
      })
      .catch(() => {
        currentMessages = [];
        currentBom = [];
        currentDesign = { pin_outs: [], wiring: [], schematic: "", enclosure: "" };
        const controllerSel = document.getElementById("project-controller");
        if (controllerSel && (projectTemplatesData.inventory_controller_ids || []).length) {
          const def = projectTemplatesData.inventory_controller_ids[0];
          if (Array.from(controllerSel.options).some((o) => o.value === def)) controllerSel.value = def;
          onProjectControllerChange();
        }
        renderProjectMessages([]);
        renderBom([]);
        renderDesign(currentDesign);
        updateProjectCost();
      });
  }

  document.getElementById("project-select")?.addEventListener("change", (e) => openProject((e.target.value || "").trim()));
  document.getElementById("btn-project-new")?.addEventListener("click", () => {
    const sel = document.getElementById("project-select");
    if (sel) sel.value = "";
    openProject("");
  });

  const panelProjects = document.getElementById("panel-projects");
  if (panelProjects) {
    const obsProjects = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "hidden" && !panelProjects.hidden && currentProjectId) {
          openProject(currentProjectId);
        }
      });
    });
    obsProjects.observe(panelProjects, { attributes: true });
  }

  document.getElementById("btn-project-send")?.addEventListener("click", () => {
    const input = document.getElementById("project-message");
    const msg = (input?.value || "").trim();
    if (!msg) return;
    if (input) input.value = "";
    currentMessages.push({ role: "user", content: msg });
    renderProjectMessages(currentMessages);
    currentMessages.push({ role: "assistant", content: "" });
    renderProjectMessages(currentMessages);
    const messagesEl = document.getElementById("project-messages");
    const streamDiv = messagesEl?.lastElementChild;
    if (streamDiv) streamDiv.textContent = "";
    fetch("/api/projects/ai/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, project_id: currentProjectId || undefined }),
    })
      .then((r) => {
        if (!r.ok) return r.json().then((j) => { throw new Error(j.error || r.statusText); });
        return r.body.getReader();
      })
      .then((reader) => {
        const decoder = new TextDecoder();
        let buffer = "";
        let fullReply = "";
        let suggestedBom = [];
        let suggestedDesign = null;
        function pump() {
          return reader.read().then(({ done, value }) => {
            if (value) {
              buffer += decoder.decode(value, { stream: true });
              const lines = buffer.split("\n");
              buffer = lines.pop() || "";
              for (const line of lines) {
                if (line.startsWith("data: ")) {
                  try {
                    const data = JSON.parse(line.slice(6));
                    if (data.delta) {
                      fullReply += data.delta;
                      if (streamDiv) streamDiv.appendChild(document.createTextNode(data.delta));
                      if (messagesEl) messagesEl.scrollTop = messagesEl.scrollHeight;
                    }
                    if (data.done && data.suggested_bom) suggestedBom = data.suggested_bom;
                    if (data.done && data.suggested_design) suggestedDesign = data.suggested_design;
                  } catch (e) { /* skip */ }
                }
              }
            }
            if (!done) return pump();
            if (buffer.startsWith("data: ")) {
              try {
                const data = JSON.parse(buffer.slice(6));
                if (data.delta) {
                  fullReply += data.delta;
                  if (streamDiv) streamDiv.appendChild(document.createTextNode(data.delta));
                }
                if (data.done && data.suggested_bom) suggestedBom = data.suggested_bom || [];
                if (data.done && data.suggested_design) suggestedDesign = data.suggested_design;
              } catch (e) { /* skip */ }
            }
            currentMessages[currentMessages.length - 1].content = fullReply;
            if (suggestedBom.length) {
              currentBom = suggestedBom;
              renderBom(currentBom);
              updateProjectCost();
            }
            if (suggestedDesign && (suggestedDesign.pin_outs?.length || suggestedDesign.wiring?.length || suggestedDesign.schematic || suggestedDesign.enclosure)) {
              currentDesign = {
                pin_outs: suggestedDesign.pin_outs || [],
                wiring: suggestedDesign.wiring || [],
                schematic: suggestedDesign.schematic || "",
                enclosure: suggestedDesign.enclosure || "",
              };
              renderDesign(currentDesign);
            }
          });
        }
        return pump();
      })
      .catch((err) => {
        const errMsg = "Error: " + err.message;
        if (streamDiv) streamDiv.textContent = errMsg;
        currentMessages[currentMessages.length - 1].content = errMsg;
        renderProjectMessages(currentMessages);
      });
  });
  document.getElementById("project-message")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.getElementById("btn-project-send")?.click();
    }
  });

  document.getElementById("btn-project-check-inv")?.addEventListener("click", () => {
    if (!currentProjectId) {
      const st = document.getElementById("project-save-status");
      if (st) { st.textContent = "Save the project first, or get a BOM from the AI."; st.className = "flash-status flash-error"; }
      return;
    }
    fetch("/api/projects/" + encodeURIComponent(currentProjectId) + "/check-inventory")
      .then((r) => r.json())
      .then((data) => {
        if (data.bom) {
          const prev = currentBom;
          currentBom = (data.bom || []).map((row, i) => ({
            ...row,
            unit_price: (prev[i] && (prev[i].unit_price != null && prev[i].unit_price !== "")) ? prev[i].unit_price : row.unit_price,
          }));
          renderBom(currentBom);
          updateProjectCost();
        }
      })
      .catch(() => {});
  });

  document.getElementById("btn-project-save")?.addEventListener("click", () => {
    const title = (document.getElementById("project-title")?.value || "").trim();
    const description = (document.getElementById("project-description")?.value || "").trim();
    const statusEl = document.getElementById("project-save-status");
    const parts_bom = currentBom.map((r) => {
      const out = { name: r.name, part_number: r.part_number || "", quantity: r.quantity ?? 0 };
      if (r.unit_price != null && r.unit_price !== "" && !isNaN(Number(r.unit_price))) out.unit_price = Number(r.unit_price);
      return out;
    });
    const controllerVal = document.getElementById("project-controller")?.value?.trim() || undefined;
    const payload = {
      title: title || "Untitled project",
      description,
      parts_bom,
      conversation: currentMessages,
      pin_outs: currentDesign.pin_outs,
      wiring: currentDesign.wiring,
      schematic: currentDesign.schematic,
      enclosure: currentDesign.enclosure,
      controller: controllerVal,
    };
    if (currentProjectId) {
      fetch("/api/projects/" + encodeURIComponent(currentProjectId), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.error) throw new Error(data.error);
          if (statusEl) { statusEl.textContent = "Saved."; statusEl.className = "flash-status flash-ok"; }
        })
        .catch((err) => {
          if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
        });
    } else {
      fetch("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.error) throw new Error(data.error);
          currentProjectId = data.id;
          if (statusEl) { statusEl.textContent = "Saved as " + data.id + "."; statusEl.className = "flash-status flash-ok"; }
          loadProjectsList();
          const sel = document.getElementById("project-select");
          if (sel) sel.value = currentProjectId;
          const digiLink = document.getElementById("btn-bom-digikey");
          const mouserLink = document.getElementById("btn-bom-mouser");
          if (digiLink) digiLink.href = "/api/projects/" + encodeURIComponent(currentProjectId) + "/bom/digikey";
          if (mouserLink) mouserLink.href = "/api/projects/" + encodeURIComponent(currentProjectId) + "/bom/mouser";
          setProjectExportLinks(currentProjectId);
        })
        .catch((err) => {
          if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
        });
    }
  });

  setupVoiceInput(document.getElementById("project-message"), document.getElementById("btn-project-voice"));
  loadProjectsList();
  loadProjectTemplates();

  function onProjectsTabActive() {
    if (typeof THREE !== "undefined" && !scene3d) init3dPreview();
    if (currentDesign) update3dPreview(currentDesign);
    drawPcbPreview(currentDesign);
  }

  return { loadProjectsList, loadProjectTemplates, openProject, onProjectsTabActive };
}
