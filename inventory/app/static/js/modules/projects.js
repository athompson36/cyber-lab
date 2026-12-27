/** Project planning: templates, BOM, cost, 2D PCB canvas, 3D Three.js assembly viewer, CAD/PCB exports & maker sites. */
import { escapeHtml, safeUrl, setupVoiceInput } from "./utils.js";

export function initProjects() {
  // --- Project planning ---
  let currentProjectId = "";
  let currentBom = [];
  let currentMessages = [];
  let currentDesign = {
    pin_outs: [],
    wiring: [],
    schematic: "",
    enclosure: "",
    placements: [],
    enclosure_params: {},
    pcb_outline: {},
  };
  let currentGeometry = null;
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
    drawPcbPreview(d, currentGeometry);
    update3dPreview(d, currentGeometry);
  }

  function parseBoardSizeMm(design, geom) {
    if (geom && geom.pcb_outline && geom.pcb_outline.length_mm && geom.pcb_outline.width_mm) {
      return { w: geom.pcb_outline.length_mm, h: geom.pcb_outline.width_mm };
    }
    if (design && design.pcb_outline && design.pcb_outline.length_mm && design.pcb_outline.width_mm) {
      return { w: design.pcb_outline.length_mm, h: design.pcb_outline.width_mm };
    }
    const text = [design.schematic || "", design.enclosure || ""].join(" ");
    const m = text.match(/(\d+)\s*[x×]\s*(\d+)(?:\s*[x×]\s*(\d+))?\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)/i);
    if (m) return { w: Math.min(200, Math.max(20, parseInt(m[1], 10))), h: Math.min(200, Math.max(20, parseInt(m[2], 10))) };
    return { w: 80, h: 60 };
  }

  function drawPcbPreview(design, geom) {
    const canvas = document.getElementById("project-pcb-preview");
    if (!canvas) return;
    const d = design || currentDesign;
    const g = geom || currentGeometry;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const cw = 400;
    const ch = 280;
    if (canvas.width !== cw) canvas.width = cw;
    if (canvas.height !== ch) canvas.height = ch;
    const pad = 24;
    const { w: boardW, h: boardH } = parseBoardSizeMm(d, g);
    const scaleMm = Math.min((cw - pad * 2) / boardW, (ch - pad * 2) / boardH);
    const ox = (cw - boardW * scaleMm) / 2;
    const oy = (ch - boardH * scaleMm) / 2;
    ctx.fillStyle = "#0d1117";
    ctx.fillRect(0, 0, cw, ch);
    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 1;
    ctx.strokeRect(0, 0, cw, ch);
    // PCB solder mask green outline
    ctx.fillStyle = "#123524";
    ctx.strokeStyle = "#3fb950";
    ctx.lineWidth = 2;
    ctx.fillRect(ox, oy, boardW * scaleMm, boardH * scaleMm);
    ctx.strokeRect(ox, oy, boardW * scaleMm, boardH * scaleMm);

    const placements = (g && g.placements && g.placements.length ? g.placements : d.placements) || [];
    const boardCx = ox + (boardW * scaleMm) / 2;
    const boardCy = oy + (boardH * scaleMm) / 2;
    ctx.font = "10px system-ui, sans-serif";

    if (placements.length) {
      const centers = [];
      placements.forEach((p, idx) => {
        const pw = Math.max(10, (p.length_mm || 16) * scaleMm);
        const ph = Math.max(8, (p.width_mm || 12) * scaleMm);
        const px = boardCx + (p.x_mm || 0) * scaleMm;
        const py = boardCy + (p.y_mm || 0) * scaleMm;
        centers.push([px, py]);
        ctx.fillStyle = idx === 0 ? "#1f6feb" : "#238636";
        ctx.strokeStyle = "#79c0ff";
        ctx.lineWidth = 1.2;
        ctx.fillRect(px - pw / 2, py - ph / 2, pw, ph);
        ctx.strokeRect(px - pw / 2, py - ph / 2, pw, ph);
        ctx.fillStyle = "#f0f6fc";
        ctx.textAlign = "center";
        ctx.fillText((p.ref_des || p.name || "U" + (idx + 1)).slice(0, 12), px, py + 3);
      });
      // Ratsnest lines between placed parts
      if (centers.length > 1) {
        ctx.strokeStyle = "rgba(255, 211, 61, 0.7)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let i = 0; i < centers.length - 1; i++) {
          ctx.moveTo(centers[i][0], centers[i][1]);
          ctx.lineTo(centers[i + 1][0], centers[i + 1][1]);
        }
        ctx.stroke();
      }
    } else {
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
      refList.forEach((ref, i) => {
        const x = ox + (boardW * scaleMm - refList.length * (compW + 4)) / 2 + i * (compW + 4) + 2;
        const y = oy + (boardH * scaleMm) / 2 - compH / 2;
        ctx.fillStyle = "#238636";
        ctx.fillRect(x, y, compW, compH);
        ctx.strokeStyle = "#2ea043";
        ctx.strokeRect(x, y, compW, compH);
        ctx.fillStyle = "#c9d1d9";
        ctx.textAlign = "center";
        ctx.fillText(ref, x + compW / 2, y + compH / 2 + 3);
      });
    }
    ctx.fillStyle = "#8b949e";
    ctx.textAlign = "left";
    ctx.fillText(boardW.toFixed(0) + " × " + boardH.toFixed(0) + " mm", ox + 4, oy - 6);
  }

  let scene3d = null;
  let camera3d = null;
  let renderer3d = null;
  let controls3d = null;
  let assemblyGroup3d = null;
  let animationId3d = null;
  let wireframe3d = false;
  let showLid3d = true;
  let exploded3d = false;

  function init3dPreview() {
    const container = document.getElementById("project-3d-preview");
    if (!container || typeof THREE === "undefined") return;
    if (scene3d) return;
    const width = container.clientWidth || 420;
    const height = container.clientHeight || 280;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0d1117);
    const camera = new THREE.PerspectiveCamera(48, width / height, 0.5, 1500);
    camera.position.set(130, 95, 130);
    camera.lookAt(0, 15, 0);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    container.appendChild(renderer.domElement);
    const controls = THREE.OrbitControls ? new THREE.OrbitControls(camera, renderer.domElement) : null;
    if (controls) {
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
    }
    const grid = new THREE.GridHelper(240, 24, 0x30363d, 0x161b22);
    scene.add(grid);
    scene.add(new THREE.AmbientLight(0x606c88, 0.9));
    const dir = new THREE.DirectionalLight(0xffffff, 0.9);
    dir.position.set(80, 140, 90);
    scene.add(dir);
    const fill = new THREE.DirectionalLight(0x58a6ff, 0.35);
    fill.position.set(-70, 50, -60);
    scene.add(fill);
    const group = new THREE.Group();
    scene.add(group);
    scene3d = scene;
    camera3d = camera;
    renderer3d = renderer;
    controls3d = controls;
    assemblyGroup3d = group;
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
    const w = container.clientWidth || 420;
    const h = container.clientHeight || 280;
    renderer3d.setSize(w, h);
    camera3d.aspect = w / h;
    camera3d.updateProjectionMatrix();
  }

  function parseEnclosureMm(design, geom) {
    if (geom && geom.enclosure_params && geom.enclosure_params.inner_length_mm) {
      const e = geom.enclosure_params;
      return {
        il: e.inner_length_mm,
        iw: e.inner_width_mm,
        ih: e.inner_height_mm,
        wall: e.wall_mm || 2.4,
        lid_h: e.lid_height_mm || 3.0,
        lid: e.lid !== false,
        cutouts: e.cutouts || [],
        holes: e.mounting_holes || [],
      };
    }
    const text = (design && design.enclosure) || "";
    const m = text.match(/(\d+)\s*[x×]\s*(\d+)\s*[x×]\s*(\d+)\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)\s*mm\s*[x×]\s*(\d+)/i);
    if (m) {
      return {
        il: Math.min(300, Math.max(15, parseInt(m[1], 10))),
        iw: Math.min(300, Math.max(15, parseInt(m[2], 10))),
        ih: Math.min(200, Math.max(10, parseInt(m[3], 10))),
        wall: 2.4,
        lid_h: 3.0,
        lid: true,
        cutouts: [],
        holes: [],
      };
    }
    const m2 = text.match(/(\d+)\s*[x×]\s*(\d+)\s*mm/i);
    if (m2) {
      return { il: Math.min(300, parseInt(m2[1], 10)), iw: Math.min(300, parseInt(m2[2], 10)), ih: 30, wall: 2.4, lid_h: 3.0, lid: true, cutouts: [], holes: [] };
    }
    return { il: 80, iw: 60, ih: 30, wall: 2.4, lid_h: 3.0, lid: true, cutouts: [], holes: [] };
  }

  function clearGroup3d(group) {
    while (group.children.length > 0) {
      const child = group.children.pop();
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        if (Array.isArray(child.material)) child.material.forEach((m) => m.dispose());
        else child.material.dispose();
      }
    }
  }

  function update3dPreview(design, geom) {
    const container = document.getElementById("project-3d-preview");
    if (!container) return;
    if (typeof THREE === "undefined") {
      init3dPreviewWhenReady(design, geom);
      return;
    }
    if (!scene3d) init3dPreview();
    if (!assemblyGroup3d) return;
    clearGroup3d(assemblyGroup3d);

    const d = design || currentDesign;
    const g = geom || currentGeometry;
    const enc = parseEnclosureMm(d, g);
    const ol = enc.il + 2 * enc.wall;
    const ow = enc.iw + 2 * enc.wall;
    const oh = enc.ih + enc.wall;
    const explodeLift = exploded3d ? 26 : 0;

    // Translucent enclosure walls (Three.js Y = height, X = length, Z = width)
    const wallMat = new THREE.MeshPhongMaterial({
      color: 0x30363d,
      transparent: true,
      opacity: wireframe3d ? 0.9 : 0.35,
      wireframe: wireframe3d,
      side: THREE.DoubleSide,
    });
    const addBox = (lx, hy, wz, cx, cy, cz, mat) => {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(lx, hy, wz), mat);
      mesh.position.set(cx, cy, cz);
      assemblyGroup3d.add(mesh);
      return mesh;
    };

    // Floor + 4 side walls
    addBox(ol, enc.wall, ow, 0, enc.wall / 2, 0, wallMat);
    addBox(enc.wall, enc.ih, ow, -(enc.il + enc.wall) / 2, enc.wall + enc.ih / 2, 0, wallMat);
    addBox(enc.wall, enc.ih, ow, (enc.il + enc.wall) / 2, enc.wall + enc.ih / 2, 0, wallMat);
    addBox(enc.il, enc.ih, enc.wall, 0, enc.wall + enc.ih / 2, -(enc.iw + enc.wall) / 2, wallMat);
    addBox(enc.il, enc.ih, enc.wall, 0, enc.wall + enc.ih / 2, (enc.iw + enc.wall) / 2, wallMat);

    // Outer edge wireframe outline for crisp depth cues
    const outlineGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(ol, oh, ow));
    const outlineLine = new THREE.LineSegments(outlineGeo, new THREE.LineBasicMaterial({ color: 0x58a6ff }));
    outlineLine.position.set(0, oh / 2, 0);
    assemblyGroup3d.add(outlineLine);

    // Corner mounting standoffs
    const standoffMat = new THREE.MeshPhongMaterial({ color: 0xd29922, wireframe: wireframe3d });
    (enc.holes || []).slice(0, 8).forEach((h) => {
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(2.5, 2.5, 4, 16), standoffMat);
      cyl.position.set(h.x_mm || 0, enc.wall + 2, h.y_mm || 0);
      assemblyGroup3d.add(cyl);
    });

    // Optional translucent lid
    if (enc.lid && showLid3d) {
      const lidMat = new THREE.MeshPhongMaterial({
        color: 0x58a6ff,
        transparent: true,
        opacity: wireframe3d ? 0.9 : 0.22,
        wireframe: wireframe3d,
      });
      addBox(ol, enc.lid_h, ow, 0, oh + enc.lid_h / 2 + explodeLift * 1.4, 0, lidMat);
    }

    // Cutout markers (amber glowing pads on wall faces)
    const cutMat = new THREE.MeshBasicMaterial({ color: 0xffa657, transparent: true, opacity: 0.75 });
    (enc.cutouts || []).forEach((c) => {
      const face = (c.face || "left").toLowerCase();
      const cw = c.width_mm || 10;
      const ch = c.height_mm || 6;
      const cx = c.x_mm || enc.iw / 2;
      const cy = c.y_mm || enc.ih / 2;
      if (face === "left") addBox(enc.wall + 0.8, ch, cw, -(enc.il + enc.wall) / 2, enc.wall + cy, cx - enc.iw / 2, cutMat);
      else if (face === "right") addBox(enc.wall + 0.8, ch, cw, (enc.il + enc.wall) / 2, enc.wall + cy, cx - enc.iw / 2, cutMat);
      else if (face === "front") addBox(cw, ch, enc.wall + 0.8, cx - enc.il / 2, enc.wall + cy, -(enc.iw + enc.wall) / 2, cutMat);
      else if (face === "back") addBox(cw, ch, enc.wall + 0.8, cx - enc.il / 2, enc.wall + cy, (enc.iw + enc.wall) / 2, cutMat);
      else if (face === "top" && showLid3d) addBox(cw, enc.lid_h + 0.8, ch, cx - enc.il / 2, oh + enc.lid_h / 2 + explodeLift * 1.4, cy - enc.iw / 2, cutMat);
    });

    // PCB slab seated on standoffs
    const pcbSize = parseBoardSizeMm(d, g);
    const pcbThick = (g && g.pcb_outline && g.pcb_outline.thickness_mm) || 1.6;
    const pcbY = enc.wall + 4 + pcbThick / 2 + explodeLift * 0.5;
    const pcbMat = new THREE.MeshPhongMaterial({ color: 0x1a7f37, wireframe: wireframe3d });
    addBox(pcbSize.w, pcbThick, pcbSize.h, 0, pcbY, 0, pcbMat);

    // Placed BOM parts as color-coded 3D primitives
    const placements = (g && g.placements && g.placements.length ? g.placements : d.placements) || [];
    const palette = [0x1f6feb, 0x8957e5, 0xda3633, 0xd29922, 0x2ea043, 0x39c5cf];
    placements.forEach((p, idx) => {
      const pl = Math.max(2, p.length_mm || 20);
      const pw = Math.max(2, p.width_mm || 15);
      const ph = Math.max(1.5, p.height_mm || 8);
      const pMat = new THREE.MeshPhongMaterial({ color: palette[idx % palette.length], wireframe: wireframe3d });
      let mesh;
      if ((p.shape || "").toLowerCase() === "cylinder") {
        mesh = new THREE.Mesh(new THREE.CylinderGeometry(pl / 2, pl / 2, ph, 20), pMat);
      } else {
        mesh = new THREE.Mesh(new THREE.BoxGeometry(pl, ph, pw), pMat);
      }
      const py = pcbY + pcbThick / 2 + ph / 2 + explodeLift * 0.35;
      mesh.position.set(p.x_mm || 0, py, p.y_mm || 0);
      if (p.rotation_deg) mesh.rotation.y = (p.rotation_deg * Math.PI) / 180;
      assemblyGroup3d.add(mesh);
    });

    const dimsEl = document.getElementById("project-3d-dims");
    if (dimsEl) {
      dimsEl.textContent =
        "Outer: " + ol.toFixed(0) + "×" + ow.toFixed(0) + "×" + (oh + (enc.lid ? enc.lid_h : 0)).toFixed(0) +
        " mm · Wall: " + enc.wall + " mm · Parts: " + placements.length + " · Cutouts: " + (enc.cutouts || []).length;
    }
  }

  function init3dPreviewWhenReady(design, geom) {
    if (typeof THREE !== "undefined") {
      init3dPreview();
      update3dPreview(design, geom);
      return;
    }
    setTimeout(() => init3dPreviewWhenReady(design, geom), 100);
  }

  document.getElementById("btn-3d-wireframe")?.addEventListener("click", () => {
    wireframe3d = !wireframe3d;
    update3dPreview(currentDesign, currentGeometry);
  });
  document.getElementById("btn-3d-lid")?.addEventListener("click", () => {
    showLid3d = !showLid3d;
    update3dPreview(currentDesign, currentGeometry);
  });
  document.getElementById("btn-3d-explode")?.addEventListener("click", () => {
    exploded3d = !exploded3d;
    update3dPreview(currentDesign, currentGeometry);
  });
  document.getElementById("btn-3d-reset")?.addEventListener("click", () => {
    if (camera3d && controls3d) {
      camera3d.position.set(130, 95, 130);
      controls3d.target.set(0, 15, 0);
      controls3d.update();
    }
  });

  function setProjectExportLinks(projectId) {
    const ids = [
      "btn-export-pinout",
      "btn-export-wiring",
      "btn-export-schematic",
      "btn-export-enclosure",
      "btn-export-enclosure-scad",
      "btn-export-enclosure-stl",
      "btn-export-enclosure-3mf",
      "btn-export-enclosure-obj",
      "btn-export-enclosure-step",
      "btn-export-pcb-netlist",
      "btn-export-pcb-kicad",
      "btn-export-pcb-gerber",
    ];
    if (!projectId) {
      ids.forEach((id) => {
        const a = document.getElementById(id);
        if (a) a.href = "#";
      });
      return;
    }
    const base = "/api/projects/" + encodeURIComponent(projectId) + "/export/";
    const map = {
      "btn-export-pinout": base + "pinout",
      "btn-export-wiring": base + "wiring",
      "btn-export-schematic": base + "schematic",
      "btn-export-enclosure": base + "enclosure?format=md",
      "btn-export-enclosure-scad": base + "enclosure?format=scad",
      "btn-export-enclosure-stl": base + "enclosure?format=stl",
      "btn-export-enclosure-3mf": base + "enclosure?format=3mf",
      "btn-export-enclosure-obj": base + "enclosure?format=obj",
      "btn-export-enclosure-step": base + "enclosure?format=step",
      "btn-export-pcb-netlist": base + "pcb?format=netlist",
      "btn-export-pcb-kicad": base + "pcb?format=kicad",
      "btn-export-pcb-gerber": base + "pcb?format=gerber",
    };
    Object.entries(map).forEach(([id, href]) => {
      const a = document.getElementById(id);
      if (a) a.href = href;
    });
  }

  function loadProjectGeometry(projectId) {
    if (!projectId) {
      currentGeometry = null;
      return;
    }
    fetch("/api/projects/" + encodeURIComponent(projectId) + "/geometry")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data && data.geometry) {
          currentGeometry = data.geometry;
          drawPcbPreview(currentDesign, currentGeometry);
          update3dPreview(currentDesign, currentGeometry);
        }
      })
      .catch(() => {});
  }

  function renderMakerLinks(links) {
    const el = document.getElementById("project-maker-links-list");
    if (!el) return;
    const list = links || [];
    if (!list.length) {
      el.innerHTML = '<span style="color:var(--text-muted);font-size:0.8rem;">No maker uploads or links recorded for this project yet.</span>';
      return;
    }
    el.innerHTML = list
      .map((ln) => {
        const href = safeUrl(ln.url);
        const siteLabel = escapeHtml(ln.site_name || ln.site_id || "Site");
        const rev = escapeHtml(ln.revision || "");
        const fileNote = ln.filename ? " · " + escapeHtml(ln.filename) : "";
        return (
          '<div style="display:flex;align-items:center;gap:0.5rem;margin-top:0.3rem;font-size:0.8125rem;">' +
          "<strong>" + siteLabel + "</strong>" +
          (rev ? " <code>" + rev + "</code>" : "") +
          fileNote +
          (href ? ' <a href="' + escapeHtml(href) + '" target="_blank" rel="noopener">Open</a>' : "") +
          ' <button type="button" class="btn-refresh maker-link-del-btn" data-link-id="' + escapeHtml(ln.id || "") + '">Remove</button>' +
          "</div>"
        );
      })
      .join("");
    el.querySelectorAll(".maker-link-del-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lid = btn.getAttribute("data-link-id");
        if (!currentProjectId || !lid) return;
        fetch("/api/projects/" + encodeURIComponent(currentProjectId) + "/maker-links/" + encodeURIComponent(lid), { method: "DELETE" })
          .then(() => loadMakerLinks(currentProjectId))
          .catch(() => {});
      });
    });
  }

  function loadMakerLinks(projectId) {
    if (!projectId) {
      renderMakerLinks([]);
      return;
    }
    fetch("/api/projects/" + encodeURIComponent(projectId) + "/maker-links")
      .then((r) => (r.ok ? r.json() : { links: [] }))
      .then((data) => renderMakerLinks(data.links || []))
      .catch(() => renderMakerLinks([]));
  }

  document.getElementById("btn-maker-prepare")?.addEventListener("click", () => {
    const statusEl = document.getElementById("project-maker-status");
    const siteSel = document.getElementById("project-maker-site-select");
    const site = siteSel ? siteSel.value : "jlcpcb";
    if (!currentProjectId) {
      if (statusEl) statusEl.textContent = "Save the project first before preparing a maker upload.";
      return;
    }
    if (statusEl) statusEl.textContent = "Generating export package for " + site + "…";
    fetch("/api/projects/" + encodeURIComponent(currentProjectId) + "/upload-to", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ site: site }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (!data.success) {
          if (statusEl) statusEl.textContent = "Error: " + (data.error || "failed");
          return;
        }
        const dl = safeUrl(data.download_url);
        const up = safeUrl(data.upload_url);
        if (statusEl) {
          statusEl.innerHTML =
            "Prepared <strong>" + escapeHtml(data.filename || "") + "</strong> (" + escapeHtml(data.revision || "") + "). " +
            (dl ? '<a href="' + escapeHtml(dl) + '" download>Download file</a> · ' : "") +
            (up ? '<a href="' + escapeHtml(up) + '" target="_blank" rel="noopener">Open ' + escapeHtml(data.site?.name || site) + " upload</a>" : "");
        }
        loadMakerLinks(currentProjectId);
      })
      .catch((err) => {
        if (statusEl) statusEl.textContent = "Error: " + err.message;
      });
  });

  document.getElementById("btn-maker-save-link")?.addEventListener("click", () => {
    const statusEl = document.getElementById("project-maker-status");
    const siteSel = document.getElementById("project-maker-site-select");
    const urlInput = document.getElementById("project-maker-link-url");
    if (!currentProjectId) {
      if (statusEl) statusEl.textContent = "Save the project first.";
      return;
    }
    const url = (urlInput?.value || "").trim();
    if (!url) {
      if (statusEl) statusEl.textContent = "Enter a published project URL (https://…).";
      return;
    }
    fetch("/api/projects/" + encodeURIComponent(currentProjectId) + "/maker-links", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ site_id: siteSel ? siteSel.value : "printables", url: url }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          if (urlInput) urlInput.value = "";
          if (statusEl) statusEl.textContent = "Project link saved.";
          loadMakerLinks(currentProjectId);
        } else if (statusEl) {
          statusEl.textContent = "Error: " + (data.error || "invalid link");
        }
      })
      .catch((err) => { if (statusEl) statusEl.textContent = "Error: " + err.message; });
  });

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
      currentGeometry = null;
      currentDesign = { pin_outs: [], wiring: [], schematic: "", enclosure: "", placements: [], enclosure_params: {}, pcb_outline: {} };
      renderProjectMessages([]);
      renderBom([]);
      renderDesign(currentDesign);
      if (digiLink) digiLink.href = "#";
      if (mouserLink) mouserLink.href = "#";
      setProjectExportLinks("");
      renderMakerLinks([]);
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
          placements: proj.placements || [],
          enclosure_params: proj.enclosure_params || {},
          pcb_outline: proj.pcb_outline || {},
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
        loadProjectGeometry(projectId);
        loadMakerLinks(projectId);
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
            if (suggestedDesign && (suggestedDesign.pin_outs?.length || suggestedDesign.wiring?.length || suggestedDesign.schematic || suggestedDesign.enclosure || suggestedDesign.placements?.length)) {
              currentDesign = {
                pin_outs: suggestedDesign.pin_outs || [],
                wiring: suggestedDesign.wiring || [],
                schematic: suggestedDesign.schematic || "",
                enclosure: suggestedDesign.enclosure || "",
                placements: suggestedDesign.placements || [],
                enclosure_params: suggestedDesign.enclosure_params || {},
                pcb_outline: suggestedDesign.pcb_outline || {},
              };
              currentGeometry = null;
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
      placements: currentDesign.placements || [],
      enclosure_params: currentDesign.enclosure_params || {},
      pcb_outline: currentDesign.pcb_outline || {},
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
          loadProjectGeometry(currentProjectId);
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
          loadProjectGeometry(currentProjectId);
          loadMakerLinks(currentProjectId);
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
