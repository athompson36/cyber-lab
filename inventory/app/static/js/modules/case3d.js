/** The case in 3D, the circuit board from above, and the wiring drawing. The sizes and rules are Andrew's. */
import { html } from "./utils.js";

export function boardSize(d, g) {
  for (const o of [g?.pcb_outline, d.pcb_outline]) if (o?.length_mm && o?.width_mm) return { w: o.length_mm, h: o.width_mm };
  const text = [d.schematic || "", d.enclosure || ""].join(" ");
  const m = text.match(/(\d+)\s*[x×]\s*(\d+)(?:\s*[x×]\s*(\d+))?\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)/i);
  const fit = (n) => Math.min(200, Math.max(20, parseInt(n, 10)));
  return m ? { w: fit(m[1]), h: fit(m[2]) } : { w: 80, h: 60 };
}

export function caseSize(d, g) {
  const base = { wall: 2.4, lid_h: 3, lid: true, cutouts: [], holes: [] };
  const e = g?.enclosure_params;
  if (e?.inner_length_mm) return { il: e.inner_length_mm, iw: e.inner_width_mm, ih: e.inner_height_mm, wall: e.wall_mm || 2.4, lid_h: e.lid_height_mm || 3, lid: e.lid !== false, cutouts: e.cutouts || [], holes: e.mounting_holes || [] };
  const text = d.enclosure || "";
  const fit = (n, lo, hi) => Math.min(hi, Math.max(lo, parseInt(n, 10)));
  const m = text.match(/(\d+)\s*[x×]\s*(\d+)\s*[x×]\s*(\d+)\s*mm/i) || text.match(/(\d+)\s*mm\s*[x×]\s*(\d+)\s*mm\s*[x×]\s*(\d+)/i);
  if (m) return { ...base, il: fit(m[1], 15, 300), iw: fit(m[2], 15, 300), ih: fit(m[3], 10, 200) };
  const n = text.match(/(\d+)\s*[x×]\s*(\d+)\s*mm/i);
  return n ? { ...base, il: fit(n[1], 15, 300), iw: fit(n[2], 15, 300), ih: 30 } : { ...base, il: 80, iw: 60, ih: 30 };
}
export const outside = (c) => [c.il + 2 * c.wall, c.iw + 2 * c.wall, c.ih + c.wall + (c.lid ? c.lid_h : 0)].map(Math.round);
export const placed = (d, g) => (g?.placements?.length ? g.placements : d.placements) || [];

const PART = ["#2b3238", "#4b3f7a", "#8d9499", "#7a4a2b", "#2b5f7a", "#6b2b3a"];

export function boardDrawing(d, g) {
  const { w, h } = boardSize(d, g);
  const k = Math.min(360 / w, 220 / h);
  const W = w * k, H = h * k, cx = 210, cy = 130;
  const parts = placed(d, g).map((p, i) => ({ x: cx + (p.x_mm || 0) * k, y: cy + (p.y_mm || 0) * k, w: Math.max(12, (p.length_mm || 16) * k), h: Math.max(10, (p.width_mm || 12) * k), name: p.name || p.ref_des || `Part ${i + 1}`, turn: p.rotation_deg || 0, fill: PART[i % PART.length] }));
  const holes = g?.enclosure_params?.mounting_holes || [];
  return html`<svg viewBox="0 0 420 260" role="img" aria-label="The circuit board from above, with ${parts.length} parts"><rect x="${cx - W / 2}" y="${cy - H / 2}" width="${W}" height="${H}" rx="8" fill="var(--pcb)" stroke="var(--pcbl)" stroke-width="2"/>${holes.map((o) => html`<circle cx="${cx + (o.x_mm || 0) * k}" cy="${cy + (o.y_mm || 0) * k}" r="6" fill="var(--panel)" stroke="#dcb65a" stroke-width="3"/>`)}${parts.length > 1 ? html`<polyline points="${parts.map((p) => `${p.x},${p.y}`).join(" ")}" fill="none" stroke="#dcb65a" stroke-width="2"/>` : ""}${parts.map((p) => {
    const room = Math.max(3, Math.floor(Math.max(p.w, 40) / 7.2));
    const label = p.name.length > room ? p.name.split(/[\s(]/)[0].slice(0, room) : p.name;
    return html`<g transform="rotate(${-p.turn} ${p.x} ${p.y})"><rect x="${p.x - p.w / 2}" y="${p.y - p.h / 2}" width="${p.w}" height="${p.h}" rx="4" fill="${p.fill}" stroke="#cfd6cf"/></g><text x="${p.x}" y="${p.y + 4}" font-size="12.5" font-weight="600" fill="#fff" stroke="#111" stroke-width="3" paint-order="stroke" text-anchor="middle"><title>${p.name}</title>${label}</text>`;
  })}</svg>`;
}

const WIRES = ["#58a6e8", "#ebcb4e", "#7fd48f", "#c48ae0", "#f09a5a", "#5fd0c5", "#e88ab4"];
const cut = (s) => { const m = String(s || "").match(/^(.+?)\s*[.:]\s*(.+)$/); return m ? [m[1].trim(), m[2].trim()] : [String(s || "").trim(), ""]; };

/** One row for each wire: {a, ap, b, bp, name, color} */
export function wires(d) {
  let n = 0;
  const color = (t) => (/\b(gnd|ground)\b/i.test(t) ? "#8d9499" : /\b(3v3|3\.3v|5v|vcc|vin|vbus|vbat|power)\b/i.test(t) ? "#e2574c" : WIRES[n++ % WIRES.length]);
  if (d.wiring?.length) {
    return d.wiring.map((w) => {
      const [a, ap] = cut(w.from);
      const [b, bp] = cut(w.to);
      const pin = (d.pin_outs || []).find((p) => ap && String(p.pin).replace(/^GPIO/i, "") === ap.replace(/^(GPIO|IO)/i, ""));
      return { a, ap, b, bp, name: pin?.function || w.net || [w.from, w.to].join(" to "), note: w.net || "", color: color([w.net, ap, bp].join(" ")) };
    });
  }
  return (d.pin_outs || []).map((p) => ({ a: "Board", ap: String(p.pin || ""), b: "", bp: "", name: p.function || "Connection", note: p.notes || "", color: color(`${p.function} ${p.pin}`) }));
}

export function wiringDrawing(list) {
  const rows = list.filter((w) => w.b);
  if (!rows.length) return null;
  const times = {};
  rows.forEach((w) => { times[w.a] = (times[w.a] || 0) + 1; times[w.b] = (times[w.b] || 0) + 1; });
  const hub = Object.entries(times).sort((x, y) => y[1] - x[1])[0][0];
  const direct = rows.filter((w) => (w.a === hub) !== (w.b === hub)).map((w) => (w.a === hub ? w : { ...w, a: w.b, ap: w.bp, b: w.a, bp: w.ap }));
  const groups = [...new Set(direct.map((w) => w.b))].map((name) => ({ name, rows: direct.filter((w) => w.b === name) }));
  const step = 44, gap = 34;
  let y = 50;
  let i = 0;
  const boxes = groups.map((g) => { const top = y; y += Math.max(76, g.rows.length * step + 24) + gap; return { ...g, top, h: y - gap - top }; });
  const tall = Math.max(y - gap + 50, direct.length * 38 + 190);
  const start = 190 + Math.max(0, (tall - 240 - direct.length * 38) / 2);
  const fit = (t, n) => (t.length > n ? t.slice(0, n - 1) + "…" : t);
  return html`<svg viewBox="0 0 800 ${tall}" role="img" aria-label="Wiring drawing" font-weight="600"><rect x="40" y="50" width="210" height="${tall - 100}" rx="14" fill="var(--pcb)" stroke="var(--pcbl)"/><rect x="75" y="74" width="140" height="84" rx="6" fill="#b9bfba"/><text x="145" y="121" font-size="15" text-anchor="middle" fill="#222">${fit(hub, 15)}</text>${boxes.map((b, n) => html`<rect x="560" y="${b.top}" width="200" height="${b.h}" rx="14" fill="${n % 2 ? "var(--raise)" : "#4b3f7a"}" stroke="${n % 2 ? "var(--mute)" : "#8d78c4"}"/><text x="744" y="${b.top + b.h / 2 + 5}" font-size="15" text-anchor="end" fill="#fff">${fit(b.name, 13)}</text>${b.rows.map((w, r) => {
    const from = start + i * 38, to = b.top + b.h / 2 + (r - (b.rows.length - 1) / 2) * step, x = 300 + ((i++ * 26) % 215);
    return html`<path d="M250 ${from}H${x}V${to}H560" fill="none" stroke="${w.color}" stroke-width="5" stroke-linejoin="round"/><circle cx="250" cy="${from}" r="8" fill="#dcb65a"/><circle cx="560" cy="${to}" r="8" fill="#dcb65a"/><text x="234" y="${from + 5}" text-anchor="end" font-size="14" fill="#fff">${fit(w.ap, 10)}</text><text x="576" y="${to + 5}" font-size="13" fill="#fff">${fit(w.bp, 8)}</text>`;
  })}`)}</svg>`;
}

const LOCAL_THREE = "/static/vendor/three/";
const CDN_THREE = "https://cdn.jsdelivr.net/npm/three@0.147.0/";
let loading = null;
const script = (src) => new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => { s.remove(); no(new Error("offline")); }; document.head.append(s); });
const loadScript = (localPath, cdnPath) => script(LOCAL_THREE + localPath).catch(() => script(CDN_THREE + cdnPath));
const three = () => (loading ||= (window.THREE ? Promise.resolve() : loadScript("three.min.js", "build/three.min.js"))
  .then(() => window.THREE.OrbitControls || loadScript("OrbitControls.js", "examples/js/controls/OrbitControls.js"))
  .catch((e) => { loading = null; throw e; }));

/** Draws the case into el. Returns {toggle(name), reset(), update(d, g), stop(), state} or null when 3D can't start. */
export async function show3d(el, design, geometry) {
  const say = (t) => { el.querySelector(".msg")?.remove(); if (t) el.insertAdjacentHTML("beforeend", html`<div class="msg">${t}</div>`); };
  say("Drawing the case");
  try { await three(); } catch { say("Couldn’t load the 3D viewer. The sizes and files still work."); return null; }
  if (!el.isConnected) return null;
  const T = window.THREE;
  let renderer;
  try { renderer = new T.WebGLRenderer({ antialias: true, alpha: true }); } catch { say("This browser can’t draw in 3D. The sizes and files still work."); return null; }
  say("");
  const css = (n) => new T.Color(getComputedStyle(document.documentElement).getPropertyValue(n).trim());
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(48, 1, 0.5, 1500);
  const home = () => {
    const c = caseSize(design, geometry);
    const far = Math.max(1, Math.max(c.il, c.iw, c.ih * 1.6) / 105);
    camera.position.set(100 * far, 90 * far, 120 * far);
    controls?.target.set(0, 15, 0);
    controls?.update();
    camera.lookAt(0, 15, 0);
  };
  renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
  el.prepend(renderer.domElement);
  const controls = T.OrbitControls ? new T.OrbitControls(camera, renderer.domElement) : null;
  if (controls) { controls.enableDamping = true; controls.dampingFactor = 0.06; }
  scene.add(new T.GridHelper(240, 24, css("--raise"), css("--raise")), new T.AmbientLight(0xffffff, 0.65));
  const sun = new T.DirectionalLight(0xffffff, 0.75);
  sun.position.set(80, 140, 90);
  scene.add(sun);
  const group = new T.Group();
  scene.add(group);
  const state = { lid: true, apart: false, outline: false };

  const build = () => {
    group.children.slice().forEach((m) => { group.remove(m); m.geometry?.dispose(); m.material?.dispose(); });
    const c = caseSize(design, geometry);
    const wire = state.outline;
    const lift = state.apart ? 26 : 0;
    const glow = css("--act");
    const mat = (color, opacity = 1) => new T.MeshPhongMaterial({ color, wireframe: wire, side: T.DoubleSide, ...(opacity < 1 && { transparent: true, opacity: wire ? 0.9 : opacity, depthWrite: false }) });
    const box = (l, h, w, x, y, z, m) => { const o = new T.Mesh(new T.BoxGeometry(l, h, w), m); o.position.set(x, y, z); group.add(o); return o; };
    const edge = (l, h, w, y) => { const o = new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(l, h, w)), new T.LineBasicMaterial({ color: glow })); o.position.y = y; group.add(o); };
    const ol = c.il + 2 * c.wall, ow = c.iw + 2 * c.wall, oh = c.ih + c.wall;
    const wall = () => mat(0x7fa3b5, 0.16);
    box(ol, c.wall, ow, 0, c.wall / 2, 0, wall());
    for (const s of [-1, 1]) {
      box(c.wall, c.ih, ow, (s * (c.il + c.wall)) / 2, c.wall + c.ih / 2, 0, wall());
      box(c.il, c.ih, c.wall, 0, c.wall + c.ih / 2, (s * (c.iw + c.wall)) / 2, wall());
    }
    edge(ol, oh, ow, oh / 2);
    c.holes.slice(0, 8).forEach((h) => { const o = new T.Mesh(new T.CylinderGeometry(2.5, 2.5, 4, 16), mat(0xdcb65a)); o.position.set(h.x_mm || 0, c.wall + 2, h.y_mm || 0); group.add(o); });
    const top = oh + c.lid_h / 2 + lift * 1.4;
    if (c.lid && state.lid) { box(ol, c.lid_h, ow, 0, top, 0, mat(glow, 0.2)); edge(ol, c.lid_h, ow, top); }
    c.cutouts.forEach((k) => {
      const w = k.width_mm || 10, h = k.height_mm || 6, x = k.x_mm || c.iw / 2, y = k.y_mm || c.ih / 2;
      const m = new T.MeshBasicMaterial({ color: css("--warn"), transparent: true, opacity: 0.8 });
      const face = (k.face || "left").toLowerCase();
      if (face === "left" || face === "right") box(c.wall + 0.8, h, w, ((face === "left" ? -1 : 1) * (c.il + c.wall)) / 2, c.wall + y, x - c.iw / 2, m);
      else if (face === "front" || face === "back") box(w, h, c.wall + 0.8, x - c.il / 2, c.wall + y, ((face === "front" ? -1 : 1) * (c.iw + c.wall)) / 2, m);
      else if (face === "top" && state.lid) box(w, c.lid_h + 0.8, h, x - c.il / 2, top, y - c.iw / 2, m);
    });
    const b = boardSize(design, geometry);
    const thick = geometry?.pcb_outline?.thickness_mm || 1.6;
    const by = c.wall + 4 + thick / 2 + lift * 0.5;
    box(b.w, thick, b.h, 0, by, 0, mat(css("--pcbl")));
    const colors = [0x4c5a64, 0x8d78c4, 0xc9ccc6, 0xc07a48, 0x4a9cc4, 0xb8505f];
    placed(design, geometry).forEach((p, i) => {
      const l = Math.max(2, p.length_mm || 20), w = Math.max(2, p.width_mm || 15), h = Math.max(1.5, p.height_mm || 8);
      const round = (p.shape || "").toLowerCase() === "cylinder";
      const o = new T.Mesh(round ? new T.CylinderGeometry(l / 2, l / 2, h, 20) : new T.BoxGeometry(l, h, w), mat(colors[i % colors.length]));
      o.position.set(p.x_mm || 0, by + thick / 2 + h / 2 + lift * 0.35, p.y_mm || 0);
      if (p.rotation_deg) o.rotation.y = (p.rotation_deg * Math.PI) / 180;
      group.add(o);
    });
  };
  const size = () => { const w = el.clientWidth || 420, h = el.clientHeight || 280; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); };
  const seen = new ResizeObserver(size);
  seen.observe(el);
  size();
  home();
  build();
  let frame = 0;
  const tick = () => { frame = requestAnimationFrame(tick); controls?.update(); renderer.render(scene, camera); };
  tick();
  return {
    state,
    toggle(n) { state[n] = !state[n]; build(); return state[n]; },
    reset: home,
    update(d, g) { design = d; geometry = g; build(); home(); },
    stop() { cancelAnimationFrame(frame); seen.disconnect(); controls?.dispose(); renderer.dispose(); renderer.forceContextLoss?.(); },
  };
}
