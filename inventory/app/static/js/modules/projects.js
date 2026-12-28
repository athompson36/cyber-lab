/** Projects: say what you want to make, then get the parts, wiring, case and files. Everything saves itself. */
import { html, api, tryApi, stream, listen, canListen, count, money, safeUrl, size, enc, cap } from "./utils.js";
import { ic, btn, row, back, bind, open, sure, field, choose, toast, empty } from "./ui.js";
import { loadItems, forget } from "./parts.js";
import { KIND_ONE, KIND_ICON, noKey } from "./words.js";
import { show3d, boardDrawing, wiringDrawing, wires, boardSize, caseSize, outside, placed } from "./case3d.js";

const TABS = [["plan", "Plan"], ["parts", "Parts"], ["wiring", "Wiring"], ["case", "Case and board"], ["make", "Make it"]];
const T_ICON = [[/midi|audio|mixer|synth|music|sound/i, "music"], [/mesh|lora|radio/i, "radio-tower"], [/sensor|environment|weather|air/i, "thermometer"], [/led|display|light|screen/i, "lightbulb"], [/custom|firmware/i, "code"], [/art|install/i, "sparkles"], [/server|cloud|nas|gateway/i, "server"], [/camera|vision/i, "camera"], [/usb|hid/i, "usb"]];
const DESIGN = { pin_outs: [], wiring: [], schematic: "", enclosure: "", placements: [], enclosure_params: {}, pcb_outline: {} };
/** The assistant ends its answers with lists meant for the computer. People don't need to see those. */
const spoken = (t) => String(t || "").replace(/(^|\n)[\s*#`]*(BOM|DESIGN|PINOUTS|WIRING):[\s\S]*$/i, "").trim();
const cost = (bom) => (bom || []).reduce((n, r) => n + (Number(r.unit_price) || 0) * (Number(r.quantity) || 0), 0);
const short = (r) => r.shortfall ?? (Number(r.quantity) || 0);
let opening = null; // the idea to send once a new project opens

export async function view(el, [id, tab]) {
  return id ? project(el, id, TABS.some(([t]) => t === tab) ? tab : "plan") : start(el);
}

/** Boards to build around, the ones in the lab first. */
const byLab = (t) => {
  const have = t.inventory_controller_ids || [];
  return [...(t.controllers || [])].sort((a, b) => have.includes(b.id) - have.includes(a.id)).map((c) => ({ ...c, name: have.includes(c.id) ? `${c.name || c.id}, in your lab` : c.name || c.id }));
};

async function start(el) {
  const [t, p] = await Promise.all([tryApi("/api/projects/templates"), api("/api/projects")]);
  const controllers = byLab(t);
  let on = (t.inventory_controller_ids || [])[0] || controllers[0]?.id || "esp32";
  let list = p.projects || [];
  const full = await Promise.all(list.map((x) => tryApi("/api/projects/" + enc(x.id), x)));
  const idea = sessionStorage.getItem("cyberlab.idea") || "";
  sessionStorage.removeItem("cyberlab.idea");
  const draw = () => {
    el.innerHTML = html`<h1>What do you want to make?</h1><div class="sub">Say it in your own words. You get a parts list, the wiring and a case to print.</div>
      <form class="card idea" data-form="go" style="padding:18px;margin-top:22px"><textarea name="idea" rows="3" placeholder="A small weather sensor for the porch that sends to my server…" aria-label="What you want to make">${idea}</textarea><div class="row wrap"><label class="row m s" style="gap:8px">Built around ${choose({ name: "controller", label: "Built around", bare: true, value: on, options: controllers.map((c) => [c.id, c.name]) })}</label><div class="sp"></div>${canListen ? btn(ic("mic"), { kind: "sq", act: "mic", title: "Talk" }) : ""}<button type="submit" class="btn p">Start${ic("arrow-right", 18)}</button></div></form>
      ${list.length ? html`<div class="lab">Your projects</div><div class="card list">${list.map((x, i) => row({ icon: T_ICON.find(([re]) => re.test(x.title))?.[1] || "box", title: x.title, sub: [count((full[i].parts_bom || []).length, "part"), cost(full[i].parts_bom) ? `${money(cost(full[i].parts_bom))} in all` : ""].filter(Boolean).join(", "), href: "#/projects/" + enc(x.id) }))}</div>` : ""}
      <div class="lab">Or start from one of these</div><div class="templates"></div>`;
    ideas();
  };
  let templates = [];
  const ideas = async () => {
    templates = (await tryApi("/api/projects/templates?controller=" + enc(on))).templates || [];
    el.querySelector(".templates").innerHTML = html`${templates.map((x) => html`<button type="button" class="card template" data-do="template" data-arg="${x.id}"><span class="tile" style="width:48px;height:48px">${ic(T_ICON.find(([re]) => re.test(x.name))?.[1] || "circuit-board", 23)}</span><span><span class="b" style="display:block">${x.name}</span><span class="m s">${x.description}</span></span></button>`)}<button type="button" class="card template" data-do="blank"><span class="tile" style="width:48px;height:48px">${ic("plus", 23)}</span><span><span class="b" style="display:block">An empty project</span><span class="m s">Add the parts and the plan yourself</span></span></button>`;
  };
  const make = async (title, first, description = "") => {
    const r = await api("/api/projects", { body: { title, description, parts_bom: [], conversation: [], controller: on } });
    if (first) opening = { id: r.id, say: first };
    location.hash = "#/projects/" + enc(r.id);
  };
  bind(el, {
    click: {
      template: (x) => { const k = templates.find((y) => y.id === x); return make(k.name, k.prompt || k.description, k.description); },
      blank: () => make("New project"),
      mic: (_, b) => listen(b, (said) => { const a = el.querySelector("[name=idea]"); a.value = (a.value + " " + said).trim(); }),
    },
    change: { controller: (v) => { on = v; return ideas(); } },
    submit: { go: async (v) => {
      if (!v.idea) throw new Error("Say what you want to make first.");
      const name = v.idea.split("\n")[0].replace(/^(i('d| would)? (like|want|need)( to (make|build|have))?|make|build)\s+(me\s+)?(an?\s+)?/i, "").replace(/^(an?|the)\s+/i, "").split(/[.,;…]|\s+(that|which|so)\s+/)[0].trim().slice(0, 48).replace(/\s+\S*$/, (m) => (v.idea.length > 48 && m.length < 12 ? "" : m)) || v.idea.slice(0, 40);
      await make(name[0].toUpperCase() + name.slice(1), v.idea);
    } },
  });
  const again = () => { if (location.hash.replace(/\/$/, "") === "#/projects") dispatchEvent(new Event("hashchange")); };
  addEventListener("cyberlab-idea", again);
  draw();
  return () => removeEventListener("cyberlab-idea", again);
}

async function project(el, id, tab) {
  const url = "/api/projects/" + enc(id);
  const p = await api(url).catch((e) => { throw new Error(e.status === 404 ? "That project isn’t here any more." : e.message); });
  const design = () => Object.fromEntries(Object.entries(DESIGN).map(([k, v]) => [k, p[k] || v]));
  p.parts_bom ||= [];
  p.conversation ||= [];
  let g = null;
  let sites = [];
  let links = [];
  let v3 = null;
  let ctl = null;
  let timer = null;
  let gone = false;

  const recheck = async () => {
    if (!p.parts_bom.length) return;
    const d = await tryApi(url + "/check-inventory");
    if (d.bom?.length) p.parts_bom = d.bom.map((r, i) => ({ ...r, unit_price: p.parts_bom[i]?.unit_price ?? r.unit_price }));
  };
  const shape = async () => { g = (await tryApi(url + "/geometry")).geometry || null; };
  const mark = (t) => { const m = el.querySelector(".saved"); if (m) m.innerHTML = t === "ok" ? html`${ic("check", 17)}Saved` : t === "now" ? "Saving" : html`<span class="warn">Not saved</span>`; };
  const save = async () => {
    clearTimeout(timer);
    timer = null;
    mark("now");
    const bom = p.parts_bom.map((r) => ({ name: r.name, part_number: r.part_number || "", quantity: Number(r.quantity) || 0, ...(r.unit_price != null && r.unit_price !== "" && !isNaN(Number(r.unit_price)) && { unit_price: Number(r.unit_price) }) }));
    try {
      await api(url, { method: "PUT", body: { title: p.title, description: p.description || "", parts_bom: bom, conversation: p.conversation, controller: p.controller, ...design() } });
      mark("ok");
    } catch (e) { mark("bad"); throw e; }
  };
  const soon = () => { clearTimeout(timer); mark("now"); timer = setTimeout(() => save().catch((e) => toast(e.message, "oops")), 700); };

  const head = (title, sub, right) => html`${back("Projects", "#/projects")}<div class="head"><div class="x"><h1>${title}</h1><div class="sub">${sub}</div></div><span class="ok s b row saved" style="gap:7px;min-height:46px">${ic("check", 17)}Saved</span>${right || ""}</div>
    <nav class="seg" style="margin:18px 0 20px" aria-label="Parts of this project">${TABS.map(([t, n]) => html`<a href="#/projects/${enc(id)}/${t}"${t === tab ? html` aria-current="page"` : ""}>${n}</a>`)}</nav>`;
  const buy = () => p.parts_bom.filter((r) => short(r) > 0);

  const screens = {
    plan() {
      const w = wires(design());
      const o = outside(caseSize(design(), g));
      const got = p.parts_bom.length - buy().length;
      const shaped = placed(design(), g).length || p.enclosure;
      el.innerHTML = html`${head(p.title, p.description || "Say what you’d like, and change it as you go.", html`${btn("Edit", { act: "rename", icon: "pencil" })}${btn(ic("trash-2", 18), { kind: "sq", act: "remove", title: "Delete this project" })}`)}
        <div class="split" style="--side:430px;margin-top:0"><div class="card plan"><div class="chat" aria-live="polite"></div><form class="say" data-form="say"><input name="q" placeholder="Change something, or ask for parts" autocomplete="off" aria-label="Message">${canListen ? btn(ic("mic"), { act: "mic", title: "Talk" }) : ""}<button type="submit" class="btn p" title="Send" aria-label="Send">${ic("arrow-up", 19)}</button></form></div>
        <div class="col" style="gap:16px">${shaped ? html`<div class="card stage3d small"></div>` : ""}<div class="card list">${p.parts_bom.length ? row({ icon: "package", title: count(p.parts_bom.length, "part"), sub: `${got} on hand, ${buy().length} to buy`, right: cost(p.parts_bom) ? html`<span class="b num">${money(cost(p.parts_bom))}</span>` : null, href: `#/projects/${enc(id)}/parts` }) : row({ icon: "package", title: "No parts yet", sub: "Ask for a list, or add your own", href: `#/projects/${enc(id)}/parts` })}${row({ icon: "cable", title: w.length ? count(w.length, "connection") : "No wiring yet", sub: w.length ? "Follow the colors" : "It comes with the plan", href: `#/projects/${enc(id)}/wiring` })}${row({ icon: "box", title: shaped ? `Case, ${o[0]} × ${o[1]} mm` : "No case yet", sub: shaped ? "Ready to print" : "It comes with the plan", href: `#/projects/${enc(id)}/case` })}</div></div></div>`;
      chat();
      const s = el.querySelector(".stage3d");
      if (s) show3d(s, design(), g).then((x) => { if (gone || !s.isConnected) x?.stop(); else v3 = x; });
    },
    parts() {
      const b = buy();
      const total = cost(p.parts_bom);
      const priced = p.parts_bom.every((r) => Number(r.unit_price) > 0);
      el.innerHTML = html`${head(!p.parts_bom.length ? "No parts yet" : b.length ? `${count(b.length, "part")} to buy` : "You have every part", !p.parts_bom.length ? "Ask for a list in Plan, or add parts from your lab." : total ? `The whole project comes to ${money(total)}${priced ? "" : ", with some prices missing"}.` : "Type in prices to see what it comes to.", html`${btn("Add a part", { icon: "plus", act: "add" })}${btn("Look in the lab again", { icon: "refresh-cw", act: "check" })}`)}
        <div class="split" style="--side:340px;gap:24px;margin-top:0"><div class="card list buy">${p.parts_bom.length ? p.parts_bom.map((r, i) => html`<div class="li tight" style="min-height:78px"><span class="tile">${ic(KIND_ICON[r.category] || "circuit-board")}</span><div class="x" style="min-width:130px"><div class="b">${r.name}</div><div class="m s">${[r.part_number, r.qty_on_hand ? `${r.qty_on_hand} in the lab` : "", r.quantity > 1 && r.unit_price > 0 ? `${money(r.quantity * r.unit_price)} for ${r.quantity}` : ""].filter(Boolean).join(", ")}</div></div><label class="row s m" style="gap:6px">× <input class="in num" type="number" min="1" name="qty:${i}" value="${r.quantity}" aria-label="How many ${r.name}" style="width:66px;padding:0 10px;min-height:46px"></label><div class="price"><input class="in num" name="price:${i}" inputmode="decimal" value="${r.unit_price != null && r.unit_price !== "" ? Number(r.unit_price).toFixed(2) : ""}" placeholder="0.00" aria-label="Price of one ${r.name}"></div><div class="need ${short(r) ? "warn" : "ok"}">${short(r) ? `Buy ${short(r)}` : "Have it"}</div>${btn(ic("trash-2", 18), { kind: "sq", act: "drop", arg: i, title: `Take ${r.name} off the list` })}</div>`) : empty("package", "Nothing on the list", "Ask for parts in Plan, or add them from your lab.", btn("Go to Plan", { kind: "p", href: `#/projects/${enc(id)}/plan` }))}</div>
        <div><div class="lab">Get the parts</div><div class="card list">${row({ icon: "shopping-cart", title: "List for Digi-Key", sub: "A file to upload there", href: url + "/bom/digikey", download: true })}${row({ icon: "shopping-cart", title: "List for Mouser", sub: "A file to upload there", href: url + "/bom/mouser", download: true })}</div>${p.parts_bom.length ? html`<div class="card gap"><div class="b">When they arrive</div><div class="m s" style="margin:4px 0 14px">Add them to your lab, so they’re counted.</div>${btn("They’re here", { icon: "package-check", act: "arrived" })}</div>` : ""}</div></div>`;
    },
    wiring() {
      const w = wires(design());
      const pic = wiringDrawing(w);
      const notes = p.schematic;
      const pins = p.wiring?.length ? p.pin_outs || [] : []; // without wiring, the pins are the list itself
      const about = notes ? html`<div class="card gap"><div class="b">Notes</div><div class="m s" style="white-space:pre-wrap;margin-top:4px">${notes}</div></div>` : "";
      el.innerHTML = html`${head(w.length ? count(w.length, "wire") : "No wiring yet", w.length ? "Follow the colors. Each wire is one row." : "Ask for the wiring in Plan and it shows up here.")}
        ${w.length ? html`<div class="split" style="${pic ? "--side:440px;gap:24px" : "grid-template-columns:minmax(0,640px)"};margin-top:0">${pic ? html`<div class="card wires" style="padding:10px">${pic}</div>` : ""}<div><div class="card list">${w.map((x) => html`<div class="li"><i class="wire" style="background:${x.color}"></i><div class="x"><div class="b">${x.name}</div><div class="m s">${x.b ? `${x.b}${x.bp ? `, ${x.bp}` : ""}` : x.note}</div></div><div class="b v">${x.ap ? `Pin ${x.ap.replace(/^(GPIO|IO)(?=\d)/i, "")}` : x.a}</div></div>`)}</div>${about}${pins.length ? html`<details class="card gap"${pins.some((x) => x.notes) ? html` open` : ""}><summary style="min-height:44px;display:flex;align-items:center;cursor:pointer" class="act b">What each pin does</summary>${pins.map((x) => row({ title: x.function || "Not said", sub: x.notes, right: html`<span class="b">Pin ${String(x.pin || "").replace(/^(GPIO|IO)(?=\d)/i, "")}</span>` }))}</details>` : ""}<div class="gap row wrap">${btn("Save the wiring", { icon: "download", href: url + "/export/wiring", download: true })}${btn("Save the pins", { icon: "download", href: url + "/export/pinout", download: true })}</div></div></div>` : html`<div class="card">${empty("cable", "Nothing to connect yet", "", btn("Go to Plan", { kind: "p", href: `#/projects/${enc(id)}/plan` }))}</div>${about}`}`;
    },
    case() {
      const c = caseSize(design(), g);
      const o = outside(c);
      const b = boardSize(design(), g);
      const n = placed(design(), g).length;
      el.innerHTML = html`${head(`It fits in ${/^(8|11$|18$)/.test(String(o[0])) ? "an" : "a"} ${o[0]} × ${o[1]} × ${o[2]} mm case`, [n ? `${count(n, "part")} on the board` : "A starting size, until the plan has parts", c.cutouts.length ? `with ${count(c.cutouts.length, "opening")}` : ""].filter(Boolean).join(", ") + ".")}
        <div class="split" style="--side:430px;gap:24px;margin-top:0"><div class="card stage3d"><div class="tools" style="z-index:1">${btn("Lid", { kind: "r", icon: "box", act: "lid", attrs: 'aria-pressed="true"' })}${btn("Pull apart", { kind: "r", icon: "unfold-vertical", act: "apart", attrs: 'aria-pressed="false"' })}${btn("Outline", { kind: "r", icon: "scan", act: "outline", attrs: 'aria-pressed="false"' })}<div class="sp"></div>${btn("Reset view", { kind: "r", icon: "rotate-ccw", act: "reset" })}</div></div>
        <div class="col" style="gap:16px"><div><div class="lab">The circuit board, ${Math.round(b.w)} × ${Math.round(b.h)} mm</div><div class="card pcb" style="padding:6px">${boardDrawing(design(), g)}</div></div><div class="card list">${row({ title: "Walls", right: `${c.wall} mm` })}${row({ title: "Screw posts", right: c.holes.length })}${c.cutouts.map((k) => row({ title: cap(String(k.name || "Opening").replace(/_/g, " ").replace(/\busb\b/i, "USB")), sub: `On the ${k.face || "left"}`, right: `${k.width_mm || 10} × ${k.height_mm || 6} mm` }))}</div>${p.enclosure ? html`<div class="card"><div class="b">Notes</div><div class="m s" style="white-space:pre-wrap;margin-top:4px">${p.enclosure}</div></div>` : ""}</div></div>`;
      const s = el.querySelector(".stage3d");
      show3d(s, design(), g).then((x) => { if (gone || !s.isConnected) x?.stop(); else v3 = x; });
    },
    make() {
      const shop = (kind) => sites.filter((s) => (kind === "pcb" ? /pcb|fab/i.test(s.kind) : !/pcb|fab/i.test(s.kind)));
      const saveRow = (icon, title, sub, list) => html`<div class="li tight"><span class="tile">${ic(icon)}</span><div class="x"><div class="b">${title}</div><div class="m s">${sub}</div></div>${btn("Save", { icon: "download", act: "files", arg: list })}</div>`;
      el.innerHTML = html`${head("Make it", "Send it to a shop, print it yourself, or save the files.")}
        <div class="split" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px;margin-top:0"><div><div class="lab">Have the circuit board made</div><div class="card list">${shop("pcb").map((s) => html`<div class="li"><span class="tile">${ic("circuit-board")}</span><div class="x"><div class="b">${s.name}</div><div class="m s">Gets the files ready to upload</div></div>${btn("Get ready", { act: "ready", arg: s.id })}</div>`)}</div>
        <div class="lab">Share the case</div><div class="card list">${shop("3d").map((s) => html`<div class="li"><span class="tile">${ic("box")}</span><div class="x"><div class="b">${s.name}</div><div class="m s">Gets the files ready to upload</div></div>${btn("Get ready", { act: "ready", arg: s.id })}</div>`)}</div></div>
        <div><div class="lab">Save the files</div><div class="card list">${saveRow("printer", "Case, to 3D print", "3MF. Also STL, OBJ, STEP, OpenSCAD", "case")}${saveRow("circuit-board", "Circuit board, to order", "Gerber. Also KiCad and netlist", "board")}${saveRow("cable", "Wiring and pins", "Spreadsheets", "wires")}${saveRow("file-text", "Notes", "Circuit and case", "notes")}</div>
        <div class="lab">Where you’ve shared it</div><div class="card">${links.map((l) => html`<div class="li tight"><div class="x"><div class="b">${l.site_name || l.site_id}</div><div class="m s">${[l.status === "prepared" ? `Files made ready${l.filename ? `: ${l.filename}` : ""}` : l.url, l.revision && `version ${l.revision}`].filter(Boolean).join(", ")}</div></div>${safeUrl(l.url) ? btn("Open", { icon: "external-link", href: safeUrl(l.url), blank: true }) : ""}${btn(ic("trash-2", 18), { kind: "sq", act: "unlink", arg: l.id, title: "Take this off the list" })}</div>`)}<form class="row wrap" data-form="link" style="${links.length ? "margin-top:12px" : ""}"><div style="width:150px">${choose({ name: "site", label: "Site", bare: true, options: sites.map((s) => [s.id, s.name]) })}</div><input class="in x" type="url" name="url" style="min-width:180px" placeholder="Paste the page’s address" aria-label="Address" required><button type="submit" class="btn">Add</button></form></div></div></div>`;
    },
  };
  const chat = () => {
    const c = el.querySelector(".chat");
    if (!c) return;
    c.innerHTML = p.conversation.length ? html`${p.conversation.map((m) => html`<div class="bub ${m.role === "user" ? "me" : ""}">${m.role === "user" ? m.content : spoken(m.content) || (m.live ? "Thinking" : "Done. The parts, wiring and case are up to date.")}</div>`)}` : html`<div class="empty" style="margin:auto">${ic("message-circle", 34)}<div class="b">What should it do?</div><div>Say it in your own words. You get parts, wiring and a case.</div></div>`;
    c.scrollTop = c.scrollHeight;
  };
  const draw = () => { v3?.stop(); v3 = null; screens[tab](); };

  async function say(q) {
    if (ctl) return;
    ctl = new AbortController();
    const a = { role: "assistant", content: "", live: true };
    p.conversation.push({ role: "user", content: q }, a);
    if (tab === "plan") chat();
    let end = {};
    let text = "";
    try {
      await stream("/api/projects/ai/stream", { body: { message: q, project_id: id }, signal: ctl.signal }, (e) => {
        if (e.delta) { text += e.delta; a.content = text; const b = [...el.querySelectorAll(".chat .bub")].at(-1); if (b) { b.textContent = spoken(text) || "Thinking"; b.parentNode.scrollTop = b.parentNode.scrollHeight; } }
        if (e.done) end = e;
      });
      if (noKey(text) && text.length < 120) throw new Error("The assistant needs a key first. Add one in Settings, The assistant.");
      if (/^\(AI error/.test(text)) throw new Error("The assistant didn’t answer. Check its key in Settings, The assistant.");
      if (!text) throw new Error("The assistant didn’t answer. Try again.");
    } catch (e) {
      p.conversation.splice(-2);
      ctl = null;
      if (gone) return;
      if (tab === "plan") { chat(); const f = el.querySelector("[name=q]"); if (f && !f.value) f.value = q; }
      throw e;
    }
    delete a.live;
    ctl = null;
    if (end.suggested_bom?.length) {
      const old = Object.fromEntries(p.parts_bom.map((r) => [r.name.toLowerCase(), r.unit_price]));
      p.parts_bom = end.suggested_bom.map((r) => ({ ...r, unit_price: r.unit_price ?? old[String(r.name).toLowerCase()] }));
    }
    const d = end.suggested_design;
    if (d && (d.pin_outs?.length || d.wiring?.length || d.schematic || d.enclosure || d.placements?.length)) Object.entries(DESIGN).forEach(([k, v]) => { p[k] = d[k] || v; });
    await save();
    if (gone) return;
    await Promise.all([recheck(), shape()]);
    if (!gone) draw();
  }

  bind(el, {
    click: {
      mic: (_, b) => listen(b, (t) => { const f = el.querySelector("[name=q]"); f.value = (f.value + " " + t).trim(); }),
      rename: async () => { const boards = byLab(await tryApi("/api/projects/templates")); const d = open(html`<form data-form="name"><h2>Edit this project</h2><div class="col" style="gap:16px;margin-top:18px">${field({ name: "title", label: "Name", value: p.title, attrs: "required" })}${field({ name: "description", label: "What it does", value: p.description, area: 3 })}${boards.length ? choose({ name: "controller", label: "Built around", value: p.controller || "", options: [...(boards.some((c) => c.id === p.controller) ? [] : [[p.controller || "", p.controller || "Not picked"]]), ...boards.map((c) => [c.id, c.name])], hint: "The assistant plans for this board." }) : ""}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save</button></div></form>`, { on: { submit: { name: async (v) => { Object.assign(p, v); await save(); d.close(); draw(); } } } }); },
      remove: async () => {
        if (!(await sure({ title: `Delete ${p.title}?`, body: "Its plan, parts list, wiring and case go with it. You can’t get them back.", yes: "Delete it", bad: true }))) return;
        clearTimeout(timer);
        timer = null;
        await api(url, { method: "DELETE" });
        location.hash = "#/projects";
      },
      check: async () => { if (timer) await save(); await recheck(); draw(); toast("Checked against your lab."); },
      drop: async (i) => { if (timer) await save(); const n = p.parts_bom[i].name; await api(`${url}/bom/items/${i}`, { method: "DELETE" }); p.parts_bom.splice(i, 1); draw(); toast(`${n} is off the list.`); },
      add: () => addPart(),
      arrived: () => arrived(),
      lid: (_, b) => v3 && b.setAttribute("aria-pressed", v3.toggle("lid")),
      apart: (_, b) => v3 && b.setAttribute("aria-pressed", v3.toggle("apart")),
      outline: (_, b) => v3 && b.setAttribute("aria-pressed", v3.toggle("outline")),
      reset: () => v3?.reset(),
      files: (which) => {
        const e = url + "/export/";
        const all = { case: ["Case, to 3D print", [["3MF", "Best for most printers", "enclosure?format=3mf"], ["STL", "Works everywhere", "enclosure?format=stl"], ["STEP", "To change in CAD", "enclosure?format=step"], ["OBJ", "For 3D art tools", "enclosure?format=obj"], ["OpenSCAD", "The case as code", "enclosure?format=scad"]]], board: ["Circuit board, to order", [["Gerber", "What board shops ask for", "pcb?format=gerber"], ["KiCad", "To change the board", "pcb?format=kicad"], ["Netlist", "Just the connections", "pcb?format=netlist"]]], wires: ["Wiring and pins", [["Wiring", "Every connection", "wiring"], ["Pins", "What each pin does", "pinout"]]], notes: ["Notes", [["Circuit", "Text", "schematic"], ["Case", "Text", "enclosure?format=md"]]] }[which];
        open(html`<div class="row"><h2 class="x">${all[0]}</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin-top:10px">${all[1].map(([n, s, u]) => row({ title: n, sub: s, href: e + u, download: true }))}</div>`, { label: all[0] });
      },
      ready: async (site) => {
        const r = await api(url + "/upload-to", { body: { site } });
        const n = sites.find((s) => s.id === site)?.name || site;
        links = (await tryApi(url + "/maker-links")).links || [];
        draw();
        open(html`<h2>Ready for ${n}</h2><div class="m" style="margin-top:8px">${r.instructions}</div><div class="card raise list" style="margin-top:18px">${row({ icon: "download", title: "1. Save the file", sub: `${r.filename}, ${size(r.size_bytes)}`, href: r.download_url, download: true })}${row({ icon: "external-link", title: `2. Upload it to ${n}`, sub: "Opens their site", href: safeUrl(r.upload_url), blank: true })}</div><div class="m s" style="margin-top:14px">Nothing has been sent or ordered.</div><div class="foot">${btn("Done", { act: "close", kind: "p" })}</div>`, { label: `Ready for ${n}` });
      },
      unlink: async (l) => { if (!(await sure({ title: "Take this off the list?", body: "Only this note goes. Whatever is on their site stays there.", yes: "Take it off" }))) return; await api(`${url}/maker-links/${enc(l)}`, { method: "DELETE" }); links = links.filter((x) => x.id !== l); draw(); },
    },
    submit: {
      say: async (v) => { if (!v.q) return; el.querySelector("[name=q]").value = ""; await say(v.q); },
      link: async (v) => { await api(url + "/maker-links", { body: { site_id: v.site, url: v.url } }); links = (await tryApi(url + "/maker-links")).links || []; draw(); toast("Added."); },
    },
  });
  el.addEventListener("change", (e) => {
    const [k, i] = (e.target.name || "").split(":");
    if (k === "price") { const n = e.target.value.replace(/[^\d.]/g, ""); p.parts_bom[i].unit_price = n === "" ? null : Number(n) || 0; }
    else if (k === "qty") { const r = p.parts_bom[i]; r.quantity = Math.max(1, parseInt(e.target.value, 10) || 1); r.shortfall = Math.max(0, r.quantity - (r.qty_on_hand || 0)); }
    else return;
    const at = e.target.name;
    soon();
    draw();
    mark("now");
    // Keep the keyboard where the person was headed.
    const f = [...el.querySelectorAll(".buy input")];
    (f[f.findIndex((x) => x.name === at) + 1] || f.at(-1))?.focus({ preventScroll: true });
  });

  async function addPart() {
    const items = await loadItems();
    const d = open(html`<div class="row"><h2 class="x">Add a part</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><input class="in" type="search" name="find" placeholder="Name or number" aria-label="Find a part" style="margin-top:16px"><div class="found" style="margin-top:8px;height:380px;overflow:auto"></div>`, { label: "Add a part", on: {
      click: {
        take: async (i) => { if (timer) await save(); const r = await api(url + "/bom/items", { body: { item_id: i, quantity: 1 } }); const old = p.parts_bom; p.parts_bom = r.parts_bom.map((x, n) => ({ ...x, unit_price: x.unit_price ?? old[n]?.unit_price })); await recheck(); d.close(); draw(); },
        own: async () => { p.parts_bom.push({ name: d.querySelector("[name=find]").value.trim(), quantity: 1 }); await save(); await recheck(); d.close(); draw(); },
      },
      input: { find: () => list() },
    } });
    const list = () => {
      const q = d.querySelector("[name=find]").value.trim();
      const l = items.filter((i) => !q || [i.name, i.part_number, i.model].join(" ").toLowerCase().includes(q.toLowerCase())).slice(0, 40);
      d.querySelector(".found").innerHTML = html`${l.map((i) => row({ icon: KIND_ICON[i.category], title: i.name, sub: i.quantity > 0 ? `${i.quantity} in the lab` : "None on hand", act: "take", arg: i.id }))}${q ? row({ icon: "plus", title: `Add “${q}” anyway`, sub: "Something you don’t have in the lab", act: "own" }) : ""}`;
    };
    list();
    d.querySelector("input").focus();
  }

  function arrived() {
    const l = p.parts_bom.map((r, i) => ({ r, i }));
    const d = open(html`<form data-form="in"><h2>What arrived?</h2><div class="m" style="margin-top:6px">Parts you already have get their count raised. New ones are added to Parts.</div><div style="margin-top:14px">${l.map(({ r, i }) => html`<div class="li tight"><input type="checkbox" role="switch" class="sw" name="on:${i}" aria-label="${r.name}"${short(r) ? html` checked` : ""}><div class="x"><div class="b">${r.name}</div><div class="m s">${r.quantity} for this project${r.qty_on_hand ? ` · ${r.qty_on_hand} in the lab now` : ""}</div></div><div style="width:150px">${choose({ name: `kind:${i}`, label: `Kind of ${r.name}`, bare: true, value: "component", options: Object.entries(KIND_ONE) })}</div></div>`)}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Add to the lab</button></div></form>`, { cls: "big", label: "What arrived", on: { submit: { in: async (v) => {
      const on = l.filter(({ i }) => v[`on:${i}`]);
      if (!on.length) throw new Error("Tick at least one.");
      if (timer) await save();
      for (const { i } of on) await api("/api/inventory/from-bom", { body: { project_id: id, bom_index: i, category: v[`kind:${i}`] } });
      forget();
      await recheck();
      d.close();
      draw();
      toast(`${count(on.length, "part")} updated in the lab.`);
    } } } });
  }

  await Promise.all([recheck(), shape(), tab === "make" ? Promise.all([tryApi("/api/maker-sites"), tryApi(url + "/maker-links")]).then(([a, b]) => { sites = a.sites || []; links = b.links || []; }) : null]);
  draw();
  if (opening?.id === id) { const { say: first } = opening; opening = null; say(first).catch((e) => toast(e.message, "oops")); }
  return () => { gone = true; v3?.stop(); if (timer) save().catch(() => toast("The last change wasn’t saved.", "oops")); };
}
