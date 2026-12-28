/** Add a board: from the list, from its datasheet, or typed in. */
import { html, api, tryApi, count } from "./utils.js";
import { ic, btn, back, bind, open, field, choose, toggle, toast, values, empty } from "./ui.js";
import { KIND_ONE } from "./words.js";
import { forget, openPart } from "./parts.js";

export async function view(el) {
  const cat = await api("/api/devices/catalog");
  const base = cat.flasher_image_base || "";
  const s = { q: "", maker: "" };
  const maker = (id) => cat.vendors.find((v) => v.id === id)?.name || "";
  const list = () => cat.devices.filter((d) => (!s.maker || d.vendor === s.maker) && [d.name, d.id, d.mcu, d.description, maker(d.vendor)].join(" ").toLowerCase().includes(s.q.toLowerCase()));
  const grid = () => {
    const l = list();
    el.querySelector(".catalog").innerHTML = l.length ? html`${l.map((d) => html`<button type="button" class="card" data-do="pick" data-arg="${d.id}"><span class="pic">${ic("cpu", 44)}${d.flasher_image && html`<img src="${base}/${d.flasher_image}" alt="" loading="lazy" style="background:var(--raise)" onerror="this.remove()">`}</span><span class="b" style="display:block;font-size:14.5px">${d.name}</span><span class="s ${d.already_in_lab ? "ok b" : "m"}">${d.already_in_lab ? "In your lab" : maker(d.vendor)}</span></button>`)}` : html`<div style="grid-column:1/-1">${empty("search", "No board like that on the list", "Drop in its datasheet, or type it in yourself.")}</div>`;
  };
  el.innerHTML = html`${back("Boards", "#/boards")}<h1>Add a board</h1><div class="sub">Pick yours, and Cyber Lab sets up its notes, pins and software links.</div>
    <div class="row wrap" style="margin:20px 0 18px"><input class="in" type="search" name="q" style="width:300px;background:var(--panel)" placeholder="Name or chip" aria-label="Find a board"><div class="seg">${[["", "All"], ...cat.vendors.map((v) => [v.id, v.name.replace(/ \(.*\)/, "").replace("LilyGo", "LilyGO")])].map(([id, n]) => html`<button type="button" data-do="maker" data-arg="${id}" aria-pressed="${s.maker === id ? "true" : "false"}">${n}</button>`)}</div></div>
    <div class="split" style="--side:320px;gap:24px;margin-top:0"><div class="catalog"></div>
    <div class="card"><h3>Not on the list?</h3><div class="m s" style="margin:5px 0 16px">Drop in its datasheet. The size and pins are read from it for you.</div><button type="button" class="drop" data-do="file">${ic("file-text", 28)}<span class="dropsay">Drop a PDF here, or choose one</span></button><input type="file" accept=".pdf,application/pdf" name="pdf" hidden><div class="gap">${btn("Type it in myself", { kind: "wide", icon: "pencil", act: "type" })}</div></div></div>`;
  grid();

  const form = (d = {}) => {
    const fromList = !!d.vendor;
    const kind = ["raspberry_pi", "pine64"].includes(d.vendor) ? "sbc" : d.category || "controller";
    if (d.already_in_lab) {
      open(html`<h2>The ${d.name} is already in your lab</h2><div class="m" style="margin-top:10px">Its notes and software links are set up. To change how many you have, open it in Parts.</div><div class="foot">${btn("Close", { act: "close" })}${btn("Go to Parts", { kind: "p", href: "#/parts" })}</div>`);
      return;
    }
    const dlg = open(html`<form data-form="add"><h2>${d.name ? `Add the ${d.name}` : "Add a board"}</h2>${d.description && html`<div class="m" style="margin-top:6px">${d.description}</div>`}
      <div class="col" style="gap:16px;margin-top:18px">${field({ name: "name", label: "Name", value: d.name || "", place: "Such as T-Beam 1W", attrs: "required" })}${field({ name: "mcu", label: "Chip", value: d.mcu || "", place: "Such as ESP32-S3" })}
      <div class="card raise list">${toggle({ name: "stock", on: true, title: "Add it to Parts too", sub: "So it’s counted with everything else" })}<div class="li"><div class="x b">Kind</div><div style="width:180px">${choose({ name: "kind", label: "Kind", bare: true, value: kind, options: Object.entries(KIND_ONE) })}</div></div>${d.sdk?.available ? toggle({ name: "sdk", on: d.sdk.default_install !== false, title: "Get its building kit", sub: "Lets you build software for it here. Can take a few minutes" }) : ""}</div>
      <details><summary style="min-height:44px;display:flex;align-items:center;cursor:pointer" class="act b">Links and folder name</summary><div class="col" style="gap:16px;margin-top:8px">${field({ name: "datasheet", label: "Datasheet", type: "url", place: "https://" })}${field({ name: "schematic", label: "Circuit drawing", type: "url", place: "https://" })}${field({ name: "repos", label: "Software links", area: 2, place: "One per line" })}${field({ name: "id", label: "Folder name", value: d.id || "", hint: "Leave it empty to use the board’s name.", attrs: fromList ? "readonly" : "" })}</div></details></div>
      <div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">${ic("plus", 18)}Add it</button></div></form>`, { label: "Add a board", on: { submit: { add: async (v) => {
      const r = await api("/api/devices/scaffold", { body: { device_id: v.id || v.name, name: v.name, vendor: d.vendor ? maker(d.vendor) : "", mcu: v.mcu, doc_links: { ...(v.datasheet && { datasheet: v.datasheet }), ...(v.schematic && { schematic: v.schematic }), ...(v.repos && { firmware_repos: v.repos.split(/\s+/).filter(Boolean) }) }, add_to_inventory: v.stock, inventory_category: v.kind, install_sdk: !!v.sdk } });
      forget();
      dlg.close();
      const o = cat.devices.find((x) => x.id === d.id);
      if (o) o.already_in_lab = true;
      grid();
      const bad = r.paths?.sdk_install_error;
      toast(bad ? `${v.name} is added, but its building kit didn’t install. ${String(bad).slice(0, 160)}` : `${v.name} is in your lab.${r.paths?.device_dir ? ` Its notes are in ${r.paths.device_dir}.` : ""}`, bad ? "oops" : "good");
    } } } });
  };
  const readPdf = async (f) => {
    if (!f) return;
    if (!/\.pdf$/i.test(f.name)) throw new Error("That needs to be a PDF.");
    const say = el.querySelector(".dropsay");
    const was = say.textContent;
    say.textContent = "Reading it. This takes a minute.";
    try {
      const fd = new FormData();
      fd.append("file", f);
      const r = await api("/api/devices/analyze-datasheet", { form: fd });
      if (r.action === "assign") {
        const dl = open(html`<h2>You already have this one</h2><div class="m" style="margin-top:10px">Its datasheet is saved with it${r.design_context_path && `, and what was read from it is in ${r.design_context_path}`}.</div><div class="foot">${btn("Close", { act: "close" })}${btn("Open it in Parts", { kind: "p", act: "part" })}</div>`, { label: "Already in Parts", on: { click: { part: () => { dl.close(); return openPart(r.item_id); } } } });
        return;
      }
      const x = r.extracted || {};
      form({ id: r.suggested_id, name: x.name || r.suggested_id, mcu: x.mcu, category: KIND_ONE[x.category] ? x.category : "" });
    } catch (e) {
      throw new Error(/key/i.test(e.message) ? "Reading a datasheet needs the assistant. Add its key in Settings, or type the board in yourself." : e.message);
    } finally { say.textContent = was; }
  };
  bind(el, {
    click: {
      maker: (v, b) => { s.maker = v; el.querySelectorAll("[data-do=maker]").forEach((x) => x.setAttribute("aria-pressed", x === b)); grid(); },
      pick: (id) => form(cat.devices.find((d) => d.id === id)), type: () => form(), file: () => el.querySelector("[name=pdf]").click(),
    },
    input: { q: (v) => { s.q = v; grid(); } },
    change: { pdf: async (_, f) => { const x = f.files[0]; f.value = ""; await readPdf(x); } },
  });
  const drop = el.querySelector(".drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); readPdf(e.dataTransfer.files[0]).catch((x) => toast(x.message, "oops")); });
}
