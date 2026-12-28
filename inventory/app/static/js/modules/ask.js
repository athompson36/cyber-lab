/** Ask: one box that finds parts as you type and answers questions. It replaces Search, Setup help and the setup wizard's own chat. */
import { html, api, tryApi, stream, listen, canListen } from "./utils.js";
import { ic, btn, row, bind, open } from "./ui.js";
import { loadItems, matches, openPart } from "./parts.js";
import { KIND_ICON } from "./words.js";

let talk = []; // {me, text, items}
let context = null; // what the Region screen has picked so far
export const setContext = (c) => { context = c; };

const PLACES = [["Install software", "#/boards/install", "download"], ["Backups", "#/boards/backups", "archive"], ["Region and name", "#/boards/region", "sliders-horizontal"], ["Watch it run", "#/boards/watch", "activity"], ["Build from source", "#/boards/build", "hammer"], ["Add a board", "#/boards/add", "plus"], ["Wake up a board", "#/boards/wake", "power"], ["Start a project", "#/projects", "pencil-ruler"], ["The assistant’s key", "#/settings/assistant", "key-round"], ["Docker and this server", "#/settings/server", "server"], ["Updates", "#/settings/updates", "refresh-cw"], ["Bench camera", "#/settings/camera", "camera"], ["Class", "#/class", "graduation-cap"]];
/** Questions about the lab's parts or new releases go to the parts assistant. Everything else goes to setup help, which knows the guides and the board's log. */
const aboutParts = (q) => /\b(do (i|we) have|have (i|we) got|in the lab|in stock|on hand|how many|which part|what parts?|parts?|inventory|sensors?|resistors?|capacitors?|chips?|components?|where('s| is| are)|find|updates?|releases?|newest|latest)\b/i.test(q);

export function openAsk({ say, extra, hint } = {}) {
  document.querySelector("dialog.askbox")?.close();
  let busy = false;
  let ctl = null;
  let hasKey = true;
  const d = open(html`<div class="row"><h2 class="x">Ask</h2>${btn("Start over", { act: "clear" })}${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>
    <div class="chat" style="margin-top:16px" aria-live="polite"></div><div class="quick row wrap" style="gap:8px;margin-bottom:14px"></div>
    <form class="say" data-form="ask"><input name="q" placeholder="${hint || "Ask about parts, boards or setup"}" autocomplete="off" aria-label="Ask or find">${canListen ? btn(ic("mic"), { act: "mic", title: "Talk" }) : ""}<button type="submit" class="btn p" aria-label="Ask" title="Ask">${ic("arrow-up", 19)}</button></form>`,
  { cls: "askbox", label: "Ask", on: {
    click: {
      clear: () => { ctl?.abort(); talk = []; draw(); },
      part: (id) => { d.close(); return openPart(id); },
      go: (h) => { d.close(); location.hash = h; },
      quick: (q) => send(q),
      mic: (_, b) => listen(b, (t) => { box.value = (box.value + " " + t).trim(); find(); }),
      all: (n) => { talk[n].all = true; draw(); },
      project: () => { const q = talk.filter((t) => t.me).at(-1); const parts = talk.at(-1).items.slice(0, 6).map((i) => i.name); d.close(); sessionStorage.setItem("cyberlab.idea", `${q.text}\nI’d like to use: ${parts.join(", ")}.`); location.hash = "#/projects"; dispatchEvent(new Event("cyberlab-idea")); },
    },
    input: { q: () => find() },
    submit: { ask: (v) => { if (v.q) return send(v.q); } },
  } });
  const chat = d.querySelector(".chat");
  const quick = d.querySelector(".quick");
  const box = d.querySelector("[name=q]");
  d.addEventListener("close", () => ctl?.abort());

  const partRow = (i) => row({ icon: KIND_ICON[i.category] || "package", title: i.name, sub: i.quantity > 0 ? `${i.quantity} in the lab` : "None on hand", act: "part", arg: i.id });
  const draw = () => {
    chat.innerHTML = html`${talk.map((t, n) => html`<div class="bub ${t.me ? "me" : ""} ${t.err ? "err" : ""}">${t.text || "…"}</div>${t.items?.length ? html`<div class="card raise list" style="padding:4px 16px">${(t.all ? t.items : t.items.slice(0, 5)).map(partRow)}${!t.all && t.items.length > 5 ? html`<button type="button" class="li act b" data-do="all" data-arg="${n}">Show all ${t.items.length}</button>` : ""}</div>${n === talk.length - 1 ? html`<div>${btn("Start a project with these", { icon: "pencil-ruler", act: "project" })}</div>` : ""}` : ""}`)}`;
    quick.innerHTML = talk.length ? "" : html`${["Why won’t my board start?", "Which region do I pick?", "What’s new from MeshCore?"].map((q) => html`<button type="button" class="btn" style="font-size:13.5px;padding:0 14px" data-do="quick" data-arg="${q}">${q}</button>`)}`;
    chat.scrollTop = chat.scrollHeight;
  };
  const find = async () => {
    const q = box.value.trim();
    if (q.length < 2) { draw(); if (!talk.length) notices(); return; }
    const items = await loadItems().catch(() => []);
    if (box.value.trim() !== q) return;
    const l = items.filter((i) => matches(i, q)).sort((a, b) => (b.quantity > 0) - (a.quantity > 0)).slice(0, 6);
    const p = PLACES.filter(([n]) => n.toLowerCase().includes(q.toLowerCase())).slice(0, 3);
    quick.innerHTML = "";
    chat.innerHTML = html`${l.length ? html`<div><div class="lab">In the lab</div><div class="card raise list" style="padding:4px 16px">${l.map(partRow)}</div></div>` : ""}${p.length ? html`<div><div class="lab" style="margin-top:0">Go to</div><div class="card raise list" style="padding:4px 16px">${p.map(([n, h, i]) => row({ icon: i, title: n, act: "go", arg: h }))}</div></div>` : ""}${hasKey ? html`<div class="m s">Press Enter to ask this as a question.</div>` : !l.length && !p.length ? html`<div class="m">Nothing matches that.</div>` : ""}`;
    chat.scrollTop = 0;
  };
  async function send(q, more) {
    if (busy) return;
    busy = true;
    box.value = "";
    const history = talk.filter((t) => !t.err).map((t) => ({ role: t.me ? "user" : "assistant", content: t.text }));
    talk.push({ me: true, text: q });
    const a = { text: "" };
    talk.push(a);
    draw();
    ctl = new AbortController();
    const full = more ? `${q}\n\n${more}` : q;
    try {
      if (context) {
        a.text = (await api("/api/config-wizard/chat", { body: { message: full, ...context }, signal: ctl.signal })).reply;
      } else if (aboutParts(q) && !more) {
        await stream("/api/ai/query/stream", { body: { query: q }, signal: ctl.signal }, (e) => {
          if (e.delta) { a.text += e.delta; const b = chat.querySelectorAll(".bub"); if (b.length) b[b.length - 1].textContent = a.text; chat.scrollTop = chat.scrollHeight; }
          if (e.done) a.items = e.items || [];
        });
        if (/^No matching items/.test(a.text)) a.text = a.items?.length ? "This is what matches in the lab." : "Nothing in the lab matches that.";
      } else {
        a.text = (await api("/api/setup/chat", { body: { message: full, history }, signal: ctl.signal })).reply;
      }
      if (/^Set an API key/.test(a.text)) { a.err = true; a.text = "I can’t answer questions until the assistant has a key. Add one in Settings, The assistant. Finding parts works without it."; }
      else if (/^\((AI error|AI unavailable)/.test(a.text)) { a.err = true; a.text = "The assistant didn’t answer. Check its key in Settings, The assistant, then ask again."; }
      a.text = a.text.trim();
    } catch (e) {
      if (e.name === "AbortError") { talk = talk.filter((t) => t !== a); } else { a.err = true; a.text = e.message; }
    } finally { busy = false; }
    if (d.isConnected) draw();
  }
  async function notices() {
    const c = await tryApi("/api/debug/context");
    if (!d.isConnected || talk.length || box.value || !c.health_problems?.length) return;
    chat.innerHTML = html`<div class="card raise note">${ic("triangle-alert")}<div class="x"><div class="b">Something needs a look</div><ul class="m s" style="margin:4px 0 10px">${c.health_problems.map((p) => html`<li>${words(p)}</li>`)}</ul>${btn("Ask how to fix it", { act: "quick", arg: "What’s wrong with my setup, and how do I fix it?" })}</div></div>`;
  }
  const words = (p) => (/serial ports/i.test(p) ? "No board is plugged in." : /esptool/i.test(p) ? "The installer tool is missing on this server." : /database/i.test(p) ? "The parts list isn’t set up on this server." : /chip detection/i.test(p) ? "A board is plugged in but isn’t answering." : p);

  draw();
  tryApi("/api/settings/ai").then((x) => { hasKey = !!x.api_key_set; });
  if (say) send(say, extra); else if (!talk.length) notices();
  box.focus();
}
