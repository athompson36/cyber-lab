/** Plumbing: safe HTML, server calls, streams, voice typing, dates. No screens in here. */

export class Safe {
  constructor(s) { this.s = s; }
  toString() { return this.s; }
}

const ENT = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export function escapeHtml(s) {
  return s == null ? "" : String(s).replace(/[&<>"']/g, (c) => ENT[c]);
}

function put(v) {
  if (v == null || v === false || v === true) return "";
  if (v instanceof Safe) return v.s;
  if (Array.isArray(v)) return v.map(put).join("");
  return escapeHtml(v);
}

/** html`<b>${name}</b>`: everything put in is escaped, unless it came from html`` itself. */
export function html(strings, ...vals) {
  let out = strings[0];
  vals.forEach((v, i) => { out += put(v) + strings[i + 1]; });
  return new Safe(out);
}

export function safeUrl(u) {
  if (!u || typeof u !== "string") return "";
  const t = u.trim();
  return /^https?:\/\//i.test(t) || /^\/(?!\/)/.test(t) ? t : "";
}

export const enc = encodeURIComponent;

const TOKEN_KEY = "cyberlab_api_token";
export const getApiToken = () => { try { return (localStorage.getItem(TOKEN_KEY) || "").trim(); } catch { return ""; } };
export const setApiToken = (t) => { try { const v = String(t || "").trim(); if (v) localStorage.setItem(TOKEN_KEY, v); else localStorage.removeItem(TOKEN_KEY); } catch {} };

let tokenPrompt = null;
/** Ask the user for CYBER_LAB_API_TOKEN once when the server answers 401. Returns true if a key was entered. */
export function promptApiToken(message = "") {
  if (tokenPrompt) return tokenPrompt;
  tokenPrompt = new Promise((resolve) => {
    const d = document.createElement("dialog");
    d.setAttribute("aria-label", "Server access key");
    d.innerHTML = html`<form method="dialog"><h2>This server needs its access key</h2><div class="m" style="margin:8px 0 16px">${message || "Enter the CYBER_LAB_API_TOKEN set on the server to unlock changes from this browser."}</div><label class="field"><span class="t">Access key</span><input class="in" type="password" name="token" value="${getApiToken()}" placeholder="Paste CYBER_LAB_API_TOKEN" autocomplete="off" required></label><div class="foot"><button type="button" class="btn" data-cancel>Cancel</button><button type="submit" class="btn p">Save key</button></div></form>`;
    document.body.append(d);
    const done = (ok) => { d.close(); d.remove(); tokenPrompt = null; resolve(ok); };
    d.addEventListener("click", (e) => { if (e.target === d) done(false); });
    d.querySelector("[data-cancel]").addEventListener("click", () => done(false));
    d.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
    d.querySelector("form").addEventListener("submit", (e) => {
      e.preventDefault();
      const val = (d.querySelector("[name=token]").value || "").trim();
      if (!val) return;
      setApiToken(val);
      done(true);
    });
    d.showModal();
    d.querySelector("[name=token]").focus();
  });
  return tokenPrompt;
}

function authHeaders(base = {}) {
  const tok = getApiToken();
  return tok ? { ...base, Authorization: `Bearer ${tok}` } : base;
}

/** Call the server. Throws an Error with a message a person can read. */
export async function api(url, { method, body, form, signal, _retried } = {}) {
  const opt = { method: method || (body !== undefined || form ? "POST" : "GET"), signal };
  if (form) {
    opt.body = form;
    const h = authHeaders();
    if (Object.keys(h).length) opt.headers = h;
  } else if (body !== undefined) {
    opt.headers = authHeaders({ "Content-Type": "application/json" });
    opt.body = JSON.stringify(body);
  } else {
    const h = authHeaders();
    if (Object.keys(h).length) opt.headers = h;
  }
  let r;
  try {
    r = await fetch(url, opt);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error("Cyber Lab’s server isn’t answering. Check that it’s running.");
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && !_retried && typeof document !== "undefined") {
    const entered = await promptApiToken("Your browser needs the server’s access key (CYBER_LAB_API_TOKEN) to do that.");
    if (entered) return api(url, { method, body, form, signal, _retried: true });
  }
  if (!r.ok || data.success === false) {
    throw Object.assign(new Error(data.error || `The server had a problem (${r.status}).`), { data, status: r.status });
  }
  return data;
}

/** The same, for things the page can do without. */
export async function tryApi(url, fallback = {}, opt) {
  try { return await api(url, opt); } catch { return fallback; }
}

export async function consumeSseStream(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const line = (l) => {
    if (!l.startsWith("data: ")) return;
    let d;
    try { d = JSON.parse(l.slice(6)); } catch { return; }
    onEvent(d);
  };
  for (;;) {
    const { done, value } = await reader.read();
    if (value) {
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n");
      buffer = parts.pop() || "";
      parts.forEach(line);
    }
    if (done) break;
  }
  line(buffer);
}

/** Open a stream, with the server's own words if it refuses. */
export async function stream(url, { body, signal, _retried } = {}, onEvent) {
  let r;
  try {
    const h = body === undefined ? authHeaders() : authHeaders({ "Content-Type": "application/json" });
    r = await fetch(url, body === undefined ? { signal, ...(Object.keys(h).length && { headers: h }) } : {
      method: "POST", signal, headers: h, body: JSON.stringify(body),
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error("Cyber Lab’s server isn’t answering. Check that it’s running.");
  }
  if (r.status === 401 && !_retried && typeof document !== "undefined") {
    const entered = await promptApiToken("Your browser needs the server’s access key (CYBER_LAB_API_TOKEN) to start that stream.");
    if (entered) return stream(url, { body, signal, _retried: true }, onEvent);
  }
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || `The server had a problem (${r.status}).`);
  }
  await consumeSseStream(r, onEvent);
}

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
export const canListen = !!Speech;

/** Press to talk, press again to stop. onText gets each finished phrase. */
export function listen(btn, onText, { once = false } = {}) {
  if (!Speech) return;
  if (btn._rec) { btn._rec.stop(); return; }
  const rec = new Speech();
  rec.lang = "en-US";
  rec.continuous = !once;
  rec.onresult = (e) => {
    for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) onText(e.results[i][0].transcript.trim());
  };
  rec.onend = rec.onerror = () => { btn._rec = null; btn.classList.remove("listening"); btn.setAttribute("aria-pressed", "false"); };
  rec.start();
  btn._rec = rec;
  btn.classList.add("listening");
  btn.setAttribute("aria-pressed", "true");
}

export function toDate(v) {
  if (!v) return null;
  let s = String(v);
  if (/^\d{9,}$/.test(s)) return new Date(Number(s) * (s.length > 11 ? 1 : 1000));
  if (/^\d{4}-\d\d-\d\dT[\d:.]+$/.test(s)) s += "Z"; // the server writes UTC
  const d = new Date(s);
  return isNaN(d) ? null : d;
}

/** "Today", "Yesterday", "December 20", "December 20, 2025" */
export function day(v) {
  const d = v instanceof Date ? v : toDate(v);
  if (!d) return "";
  const now = new Date();
  const gap = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
  if (gap === 0) return "Today";
  if (gap === 1) return "Yesterday";
  return d.toLocaleDateString("en-US", { month: "long", day: "numeric", ...(d.getFullYear() !== now.getFullYear() && { year: "numeric" }) });
}
export const clock = (v) => {
  const d = v instanceof Date ? v : toDate(v);
  return d ? d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : "";
};
export const when = (v) => (day(v) ? `${day(v)} at ${clock(v)}` : "");
export const mid = (s) => (/^(Today|Yesterday)/.test(s) ? s[0].toLowerCase() + s.slice(1) : s);

export const size = (n) => (n >= 1048576 ? `${+(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round((n || 0) / 1024))} KB`);
export const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export const money = (n) => "$" + Number(n || 0).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");
