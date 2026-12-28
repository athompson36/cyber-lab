/** The pieces every room is built from, and one way to wire them up. */
import { ICONS } from "./icons.js";
import { Safe, html } from "./utils.js";

export const ic = (name, size = 20, cls = "") =>
  new Safe(`<svg class="ic ${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`);

/** do: an action name. href: a link. Extra attributes go in attrs. */
export const btn = (label, { kind = "", icon, act, arg, href, download, blank, attrs = "", off, title } = {}) => {
  const inner = html`${icon && ic(icon, 18)}${label}`;
  const t = title ? html` title="${title}" aria-label="${title}"` : "";
  if (href) return html`<a class="btn ${kind}" href="${href}"${download ? new Safe(" download") : ""}${blank ? new Safe(' target="_blank" rel="noopener"') : ""}${t}>${inner}</a>`;
  return html`<button type="button" class="btn ${kind}"${act ? html` data-do="${act}"` : ""}${arg != null ? html` data-arg="${arg}"` : ""}${off ? new Safe(" disabled") : ""}${t} ${new Safe(attrs)}>${inner}</button>`;
};

export const row = ({ icon, title, sub, right, act, arg, href, cls = "", blank, download }) => {
  const inner = html`${icon && html`<span class="tile">${ic(icon)}</span>`}<span class="x"><span class="b" style="display:block">${title}</span>${sub && html`<span class="m s" style="display:block">${sub}</span>`}</span>${right != null && right !== false && html`<span class="v">${right}</span>`}`;
  if (href) return html`<a class="li ${cls}" href="${href}"${blank ? new Safe(' target="_blank" rel="noopener"') : ""}${download ? new Safe(" download") : ""}>${inner}${ic(download ? "download" : blank ? "external-link" : "chevron-right", 18, download ? "act" : "m")}</a>`;
  if (act) return html`<button type="button" class="li ${cls}" data-do="${act}"${arg != null ? html` data-arg="${arg}"` : ""}>${inner}${ic("chevron-right", 18, "m")}</button>`;
  return html`<div class="li ${cls}">${inner}</div>`;
};

export const pick = ({ on, title, sub, icon, act, arg }) => html`<button type="button" class="pick" aria-pressed="${on ? "true" : "false"}" data-do="${act}" data-arg="${arg}">
  <span class="row">${icon && ic(icon, 22, on ? "act" : "m")}<span class="b x">${title}</span>${ic("check", 19, "tick")}</span>${sub && html`<span class="m s" style="display:block;margin-top:4px">${sub}</span>`}</button>`;

export const toggle = ({ name, on, title, sub }) => html`<label class="li"><span class="x"><span class="b" style="display:block">${title}</span>${sub && html`<span class="m s" style="display:block">${sub}</span>`}</span><input type="checkbox" role="switch" class="sw" name="${name}"${on ? new Safe(" checked") : ""}></label>`;

export const field = ({ name, label, value = "", hint, type = "text", place = "", area, attrs = "" }) => html`<label class="field"><span class="t">${label}</span>${area
  ? html`<textarea class="in" name="${name}" rows="${area}" placeholder="${place}" ${new Safe(attrs)}>${value}</textarea>`
  : html`<input class="in" type="${type}" name="${name}" value="${value}" placeholder="${place}" autocomplete="off" ${new Safe(attrs)}>`}${hint && html`<span class="h">${hint}</span>`}</label>`;

export const choose = ({ name, label, value, options, hint, bare }) => {
  const sel = html`<select class="in" name="${name}"${bare ? html` aria-label="${label}"` : ""}>${options.map(([v, t]) => html`<option value="${v}"${String(v) === String(value) ? new Safe(" selected") : ""}>${t}</option>`)}</select>`;
  return bare ? sel : html`<label class="field"><span class="t">${label}</span>${sel}${hint && html`<span class="h">${hint}</span>`}</label>`;
};

export const back = (label, href) => html`<a class="back" href="${href}">${ic("chevron-left", 18)}${label}</a>`;
export const empty = (icon, title, sub, more) => html`<div class="empty">${ic(icon, 34)}<div class="b">${title}</div><div>${sub}</div>${more && html`<div class="row" style="justify-content:center;margin-top:18px">${more}</div>`}</div>`;
export const wait = (what) => html`<div class="empty"><div class="bar unknown" style="width:160px;margin:0 auto 14px"><i></i></div>${what}</div>`;

/** Values of every named field inside el. */
export function values(el) {
  const out = {};
  el.querySelectorAll("[name]").forEach((f) => {
    out[f.name] = f.type === "checkbox" ? f.checked : f.type === "file" ? f.files[0] || null : f.value.trim();
  });
  return out;
}

/**
 * bind(el, {click:{save(arg, button){}}, change:{name(value, field){}}, input:{…}, submit:{…}})
 * Buttons carry data-do. While an action runs its button waits, and a failure is said out loud.
 */
export function bind(el, { click = {}, change = {}, input = {}, submit = {} }) {
  const run = async (fn, arg, node) => {
    let job;
    try {
      job = fn(arg, node);
      if (!(job instanceof Promise)) return;
      if (node?.classList?.contains("btn")) { node.setAttribute("aria-busy", "true"); node.disabled = true; }
      await job;
    } catch (e) {
      if (e?.name !== "AbortError") { console.warn(e); toast(e.message || "That didn’t work.", "oops"); }
    } finally {
      if (job instanceof Promise && node?.classList?.contains("btn")) { node.removeAttribute("aria-busy"); node.disabled = false; }
    }
  };
  el.addEventListener("click", (e) => {
    const n = e.target.closest("[data-do]");
    if (n && el.contains(n) && click[n.dataset.do]) { e.stopPropagation(); run(click[n.dataset.do], n.dataset.arg, n); }
  });
  el.addEventListener("change", (e) => { const f = change[e.target.name]; if (f) run(f, e.target.type === "checkbox" ? e.target.checked : e.target.value, e.target); });
  el.addEventListener("input", (e) => { const f = input[e.target.name]; if (f) run(f, e.target.value, e.target); });
  el.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = submit[e.target.dataset.form];
    if (f) run(f, values(e.target), e.submitter || e.target.querySelector("[type=submit]"));
  });
}

export function toast(text, kind = "good") {
  let box = document.querySelector(".toasts");
  if (!box) {
    box = document.createElement("div");
    box.className = "toasts";
    box.setAttribute("role", "status");
    if ("popover" in box) box.popover = "manual";
    document.body.append(box);
  }
  // Shown again each time, so it sits above any open dialog.
  if (box.popover) { try { box.hidePopover(); } catch { /* wasn't open */ } box.showPopover(); }
  const t = document.createElement("div");
  t.className = "toast " + kind;
  t.innerHTML = html`${ic(kind === "good" ? "check" : "triangle-alert")}<span>${text}</span>`;
  box.append(t);
  setTimeout(() => t.remove(), kind === "good" ? 3500 : 8000);
}

/** Opens a dialog. Returns the element. It removes itself when closed. */
export function open(content, { cls = "", on = {}, label } = {}) {
  const d = document.createElement("dialog");
  d.className = cls;
  if (label) d.setAttribute("aria-label", label);
  d.innerHTML = content;
  bind(d, { ...on, click: { close: () => d.close(), ...on.click } });
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  d.addEventListener("close", () => d.remove());
  document.body.append(d);
  d.showModal();
  return d;
}

/** Ask first. Resolves true only when the person presses yes. */
export function sure({ title, body, yes, no = "Cancel", bad }) {
  return new Promise((done) => {
    let said = false;
    const d = open(html`<h2>${title}</h2><div class="m" style="margin-top:10px">${body}</div><div class="foot">${btn(no, { act: "close" })}${btn(yes, { act: "yes", kind: bad ? "p bad" : "p" })}</div>`,
      { label: title, on: { click: { yes: () => { said = true; d.close(); } } } });
    d.addEventListener("close", () => done(said));
  });
}
