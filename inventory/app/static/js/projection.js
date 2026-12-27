/** Fullscreen /projection desk overlay + interactive 4-corner homography calibrator (Task 3.5). */

const SVG_NS = "http://www.w3.org/2000/svg";
const THEMES = ["cyber-green", "amber", "high-contrast"];
const CORNER_LABELS = ["TL", "TR", "BR", "BL"];

const svg = document.getElementById("projection-svg");
const stepBanner = document.getElementById("proj-step-banner");
const stepTitle = document.getElementById("proj-step-title");
const stepText = document.getElementById("proj-step-text");
const statusEl = document.getElementById("proj-status");
const controlsEl = document.getElementById("proj-controls");
const btnCalibrate = document.getElementById("proj-btn-calibrate");
const btnSaveCal = document.getElementById("proj-btn-save-cal");
const btnResetCal = document.getElementById("proj-btn-reset-cal");
const btnTheme = document.getElementById("proj-btn-theme");
const btnFullscreen = document.getElementById("proj-btn-fullscreen");

let lastState = null;
let calibrating = new URLSearchParams(window.location.search).get("calibrate") === "1";
let dragIndex = -1;
let projCorners = [
  [0.1, 0.1],
  [0.9, 0.1],
  [0.9, 0.9],
  [0.1, 0.9],
];
let camCorners = [
  [0.1, 0.1],
  [0.9, 0.1],
  [0.9, 0.9],
  [0.1, 0.9],
];
let themeIdx = 0;

function el(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function applyTheme(name) {
  document.body.classList.remove("theme-amber", "theme-high-contrast");
  if (name === "amber") document.body.classList.add("theme-amber");
  if (name === "high-contrast") document.body.classList.add("theme-high-contrast");
  const idx = THEMES.indexOf(name);
  if (idx >= 0) themeIdx = idx;
}

function syncCalibrateUi() {
  if (btnSaveCal) btnSaveCal.hidden = !calibrating;
  if (btnResetCal) btnResetCal.hidden = !calibrating;
  if (controlsEl) controlsEl.classList.toggle("active", calibrating);
  if (btnCalibrate) btnCalibrate.textContent = calibrating ? "Done (C)" : "Calibrate (C)";
}

function render(state) {
  if (!svg || !state) return;
  const W = 1920;
  const H = 1080;
  svg.innerHTML = "";
  applyTheme(state.theme || "cyber-green");

  // Active procedure banner
  if (state.active_step && state.active_step.step) {
    if (stepBanner) stepBanner.hidden = false;
    if (stepTitle) {
      stepTitle.textContent =
        (state.active_step.title || "Procedure") +
        " — Step " +
        (state.active_step.index + 1) +
        " / " +
        state.active_step.total;
    }
    if (stepText) stepText.textContent = state.active_step.step.text || "";
  } else if (stepBanner) {
    stepBanner.hidden = true;
  }

  if (state.enabled !== false) {
    // Render projected object contours/boxes
    (state.detections || []).forEach((d) => {
      const highlighted = Boolean(d.highlighted);
      const invMatch = (d.inventory_matches || [])[0];
      const stroke = highlighted ? "#00ff88" : (invMatch ? "#00d4ff" : "#ffaa00");
      const strokeW = highlighted ? 5 : 3;

      if (d.contour_proj && d.contour_proj.length >= 3) {
        const pts = d.contour_proj.map((p) => (p[0] * W).toFixed(1) + "," + (p[1] * H).toFixed(1)).join(" ");
        svg.appendChild(el("polygon", {
          points: pts,
          fill: highlighted ? "rgba(0,255,136,0.12)" : "none",
          stroke: stroke,
          "stroke-width": strokeW,
        }));
      } else if (d.quad && d.quad.length === 4) {
        const pts = d.quad.map((p) => (p[0] * W).toFixed(1) + "," + (p[1] * H).toFixed(1)).join(" ");
        svg.appendChild(el("polygon", {
          points: pts,
          fill: highlighted ? "rgba(0,255,136,0.12)" : "none",
          stroke: stroke,
          "stroke-width": strokeW,
        }));
      }

      if (d.center_proj && d.center_proj.length === 2) {
        const cx = d.center_proj[0] * W;
        const cy = d.center_proj[1] * H;
        const label = (d.class || "object") + (invMatch ? " [" + invMatch.name + "]" : "");
        const txt = el("text", {
          x: cx,
          y: Math.max(36, cy - 16),
          fill: stroke,
          "font-size": highlighted ? 28 : 22,
          "font-weight": "700",
          "text-anchor": "middle",
        });
        txt.textContent = label;
        svg.appendChild(txt);
      }
    });

    // Render manual desk annotations (pin/part callouts)
    (state.annotations || []).forEach((a) => {
      const ax = (a.x || 0.5) * W;
      const ay = (a.y || 0.5) * H;
      const color = a.color || "#00ff88";
      svg.appendChild(el("circle", { cx: ax, cy: ay, r: 16, fill: "none", stroke: color, "stroke-width": 3 }));
      svg.appendChild(el("line", { x1: ax - 24, y1: ay, x2: ax + 24, y2: ay, stroke: color, "stroke-width": 2 }));
      svg.appendChild(el("line", { x1: ax, y1: ay - 24, x2: ax, y2: ay + 24, stroke: color, "stroke-width": 2 }));
      const txt = el("text", { x: ax + 24, y: ay - 12, fill: color, "font-size": 24, "font-weight": "700" });
      txt.textContent = a.label || "Marker";
      svg.appendChild(txt);
    });
  }

  // Calibration quad & draggable handles
  if (calibrating) {
    const pts = projCorners.map((p) => (p[0] * W).toFixed(1) + "," + (p[1] * H).toFixed(1)).join(" ");
    svg.appendChild(el("polygon", {
      points: pts,
      fill: "rgba(0, 255, 136, 0.05)",
      stroke: "#00ff88",
      "stroke-width": 3,
      "stroke-dasharray": "14 10",
    }));
    projCorners.forEach((p, idx) => {
      const cx = p[0] * W;
      const cy = p[1] * H;
      const g = el("g", { "data-corner": idx });
      g.appendChild(el("circle", { cx: cx, cy: cy, r: 22, class: "cal-handle", "data-corner": idx }));
      g.appendChild(el("line", { x1: cx - 32, y1: cy, x2: cx + 32, y2: cy, stroke: "#00ff88", "stroke-width": 2 }));
      g.appendChild(el("line", { x1: cx, y1: cy - 32, x2: cx, y2: cy + 32, stroke: "#00ff88", "stroke-width": 2 }));
      const lbl = el("text", { x: cx + 28, y: cy + 6, class: "cal-label" });
      lbl.textContent = CORNER_LABELS[idx] + " (" + p[0].toFixed(2) + ", " + p[1].toFixed(2) + ")";
      g.appendChild(lbl);
      svg.appendChild(g);
    });
  }

  if (statusEl) {
    statusEl.textContent =
      (state.calibrated ? "Calibrated" : "Uncalibrated (identity)") +
      " | Detections: " +
      (state.detections || []).length +
      (state.highlight_keyword ? " | Highlight: " + state.highlight_keyword : "") +
      (calibrating ? " | CALIBRATION MODE: drag TL/TR/BR/BL onto workmat corners" : "");
  }
}

svg?.addEventListener("pointerdown", (e) => {
  if (!calibrating) return;
  const idx = e.target?.getAttribute?.("data-corner");
  if (idx != null && idx !== "") {
    dragIndex = parseInt(idx, 10);
    svg.setPointerCapture?.(e.pointerId);
  }
});

svg?.addEventListener("pointermove", (e) => {
  if (!calibrating || dragIndex < 0) return;
  const rect = svg.getBoundingClientRect();
  const nx = Math.max(0.01, Math.min(0.99, (e.clientX - rect.left) / rect.width));
  const ny = Math.max(0.01, Math.min(0.99, (e.clientY - rect.top) / rect.height));
  projCorners[dragIndex] = [Number(nx.toFixed(4)), Number(ny.toFixed(4))];
  if (lastState) render(lastState);
});

svg?.addEventListener("pointerup", () => { dragIndex = -1; });

btnCalibrate?.addEventListener("click", () => {
  calibrating = !calibrating;
  syncCalibrateUi();
  if (lastState) render(lastState);
});

btnSaveCal?.addEventListener("click", () => {
  fetch("/api/projection/calibrate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      camera_points: camCorners,
      projector_points: projCorners,
      projector_resolution: [window.screen.width || 1920, window.screen.height || 1080],
    }),
  })
    .then((r) => r.json())
    .then((data) => {
      if (data.success) {
        calibrating = false;
        syncCalibrateUi();
        loadState();
      } else if (statusEl) {
        statusEl.textContent = "Calibration failed: " + (data.error || "invalid points");
      }
    })
    .catch((err) => { if (statusEl) statusEl.textContent = "Save error: " + err.message; });
});

btnResetCal?.addEventListener("click", () => {
  fetch("/api/projection/reset", { method: "POST" })
    .then((r) => r.json())
    .then(() => {
      projCorners = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]];
      camCorners = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]];
      loadState();
    })
    .catch(() => {});
});

btnTheme?.addEventListener("click", () => {
  themeIdx = (themeIdx + 1) % THEMES.length;
  const nextTheme = THEMES[themeIdx];
  applyTheme(nextTheme);
  fetch("/api/projection/highlight", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ theme: nextTheme }),
  }).catch(() => {});
});

btnFullscreen?.addEventListener("click", () => {
  if (!document.fullscreenElement) {
    document.documentElement.requestFullscreen?.().catch(() => {});
  } else {
    document.exitFullscreen?.().catch(() => {});
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "c" || e.key === "C") {
    calibrating = !calibrating;
    syncCalibrateUi();
    if (lastState) render(lastState);
  } else if (e.key === "f" || e.key === "F") {
    btnFullscreen?.click();
  }
});

function handleStateUpdate(state) {
  if (!state || state.heartbeat) return;
  lastState = state;
  if (!calibrating && Array.isArray(state.projector_points) && state.projector_points.length === 4) {
    projCorners = state.projector_points.map((p) => [p[0], p[1]]);
  }
  if (Array.isArray(state.camera_points) && state.camera_points.length === 4) {
    camCorners = state.camera_points.map((p) => [p[0], p[1]]);
  }
  render(state);
}

function loadState() {
  fetch("/api/projection/state")
    .then((r) => r.json())
    .then(handleStateUpdate)
    .catch(() => {});
}

syncCalibrateUi();
loadState();

if (typeof EventSource !== "undefined") {
  const es = new EventSource("/api/projection/stream");
  es.onmessage = (ev) => {
    try {
      handleStateUpdate(JSON.parse(ev.data));
    } catch (_) {}
  };
  es.onerror = () => {
    es.close();
    setInterval(loadState, 1000);
  };
} else {
  setInterval(loadState, 1000);
}
