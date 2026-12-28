/** Parts: what's in the lab, how many, and where. */
import { html, api, tryApi, safeUrl, cap } from "./utils.js";
import { ic, btn, row, bind, open, field, choose, toast, empty } from "./ui.js";
import { KINDS, KIND_ONE, KIND_ICON, kindName, plainError } from "./words.js";

let cache = null;
export const forget = () => { cache = null; };
export function loadItems() {
  cache ||= api("/api/items?limit=5000").then((d) => d.items || []).catch((e) => { cache = null; throw new Error(plainError(e.message)); });
  return cache;
}

const SORTS = { name: "Name", category: "Kind", quantity: "How many", location: "Where", manufacturer: "Maker", part_number: "Part number" };
export const matches = (i, q) => {
  const all = [i.name, i.part_number, i.model, i.manufacturer, i.notes, i.location, ...(i.tags || [])].join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => all.includes(w));
};
let redraw = null;

export async function view(el) {
  const s = { q: "", kind: "", none: false, sort: "name", maker: "", flip: false };
  let items = [];
  const shown = () => {
    const l = items.filter((i) => (s.none ? !(i.quantity > 0) : s.q || i.quantity > 0) && (!s.kind || i.category === s.kind) && (!s.maker || i.manufacturer === s.maker) && (!s.q || matches(i, s.q)));
    l.sort((a, b) => (s.sort === "quantity" ? b.quantity - a.quantity : String(a[s.sort] || "\uffff").localeCompare(String(b[s.sort] || "\uffff"), "en", { numeric: true })) || a.name.localeCompare(b.name));
    return s.flip ? l.reverse() : l;
  };
  const list = () => {
    const l = shown();
    el.querySelector(".all").innerHTML = l.length ? html`${l.map((i) => html`<button type="button" class="li part" data-do="open" data-arg="${i.id}"><span class="tile">${ic(KIND_ICON[i.category] || "package")}</span><span class="x"><span class="b" style="display:block">${i.name}</span><span class="m s">${[KIND_ONE[i.category] || cap(i.category), i.manufacturer, i.part_number].filter(Boolean).join(", ")}</span></span><span class="where">${i.location}</span><span class="many num ${i.quantity > 0 ? "" : "m"}">${i.quantity ?? 0}</span>${ic("chevron-right", 18, "m")}</button>`)}` : empty("search", s.q ? `Nothing here matches “${s.q}”` : "Nothing here", s.q ? "Try fewer letters, or add it." : "Add your first part.");
  };
  const draw = async () => {
    items = await loadItems();
    const have = items.filter((i) => i.quantity > 0).length;
    const kinds = [...new Set([...Object.keys(KINDS), ...items.map((i) => i.category)])].filter((k) => items.some((i) => i.category === k));
    const makers = [...new Set(items.map((i) => i.manufacturer).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    el.innerHTML = html`<div class="head"><div class="x"><h1>${items.length ? `${have} kinds of parts in the lab` : "No parts yet"}</h1><div class="sub">${items.length - have ? `${items.length - have} more ${items.length - have === 1 ? "is" : "are"} on the list with none on hand.` : "Everything on the list is on hand."}</div></div>${btn("Add a part", { kind: "p", icon: "plus", act: "add" })}</div>
      <div class="row wrap" style="margin:20px 0 12px"><input class="in" type="search" name="q" value="${s.q}" style="width:auto;flex:1 1 240px;background-color:var(--panel)" placeholder="Name, number or maker" aria-label="Find a part">
        <div class="seg">${[["", "All"], ...kinds.map((k) => [k, kindName(k)]), ["none", "None on hand"]].map(([k, n]) => html`<button type="button" data-do="kind" data-arg="${k}" aria-pressed="${(k === "none" ? s.none : !s.none && s.kind === k) ? "true" : "false"}">${n}</button>`)}</div></div>
      <div class="row pickers" style="margin-bottom:16px"><div class="mk">${choose({ name: "maker", label: "Maker", bare: true, value: s.maker, options: [["", "Any maker"], ...makers.map((m) => [m, m])] })}</div>
        <div class="sp"></div><div class="row" style="gap:8px"><label class="row s m" style="gap:8px"><span class="word">Sort by</span> <span style="width:140px">${choose({ name: "sort", label: "Sort by", bare: true, value: s.sort, options: Object.entries(SORTS) })}</span></label>${btn(ic("arrow-down-up", 18), { kind: "sq", act: "flip", title: "Turn the order around", attrs: `aria-pressed="${s.flip}"` })}</div></div>
      <div class="card list all"></div>`;
    list();
  };
  bind(el, {
    click: {
      open: (id) => openPart(id), add: () => editPart(),
      flip: (_, b) => { s.flip = !s.flip; b.setAttribute("aria-pressed", s.flip); list(); },
      kind: (k, b) => { s.none = k === "none"; s.kind = s.none ? "" : k; el.querySelectorAll("[data-do=kind]").forEach((x) => x.setAttribute("aria-pressed", x === b)); list(); },
    },
    input: { q: (v) => { s.q = v.trim(); list(); } },
    change: { sort: (v) => { s.sort = v; list(); }, maker: (v) => { s.maker = v; list(); } },
  });
  redraw = () => draw().catch(console.warn);
  await draw();
  return () => { redraw = null; };
}

const SPEC = { voltage: "Power", pins: "Pins", mcu: "Chip", memory: "Memory", flash: "Storage", interfaces: "Connections", length_mm: "Length", width_mm: "Width", height_mm: "Height" };
const specName = (k) => SPEC[k] || cap(k.replace(/_mm$/, "").replace(/_/g, " "));
const specValue = (k, v) => (Array.isArray(v) ? v.map((x) => (typeof x === "object" ? Object.values(x).join(" ") : x)).join(", ") : v && typeof v === "object" ? Object.entries(v).map(([a, b]) => `${a.replace(/_/g, " ")}: ${typeof b === "object" ? JSON.stringify(b) : b}`).join(", ") : /_mm$/.test(k) ? `${v} mm` : v === true ? "Yes" : v === false ? "No" : String(v));

export async function openPart(id) {
  const [i, p] = await Promise.all([api("/api/items/" + encodeURIComponent(id)), tryApi("/api/projects")]);
  const projects = p.projects || [];
  const sp = i.specs || {};
  const dims = sp.length_mm && sp.width_mm ? `${sp.length_mm} × ${sp.width_mm} mm` : "";
  const sheet = safeUrl(i.datasheet_url);
  const rest = Object.entries(sp).filter(([k, v]) => v != null && v !== "" && !["length_mm", "width_mm"].includes(k));
  const d = open(html`<div class="row"><h2 class="x" style="font-size:24px">${i.name}</h2>${btn("Edit", { act: "edit" })}${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>
    <div class="m">${[KIND_ONE[i.category] || cap(i.category), i.model].filter(Boolean).join(", ")}</div>
    <div class="grid" style="grid-template-columns:1fr 1fr;margin:20px 0 6px;gap:12px"><div class="card raise" style="padding:14px 16px"><div class="m s">On hand</div><div class="num" style="font-size:30px;font-weight:700">${i.quantity ?? 0}</div></div><div class="card raise" style="padding:14px 16px"><div class="m s">Where</div><div style="font-size:22px;font-weight:650;margin-top:6px">${i.location || "Not said"}</div></div></div>
    ${i.manufacturer && row({ title: "Made by", right: i.manufacturer })}${i.part_number && row({ title: "Part number", right: i.part_number })}${dims && row({ title: "Size", right: dims })}
    ${rest.slice(0, 3).map(([k, v]) => row({ title: specName(k), right: specValue(k, v) }))}
    ${sheet && row({ title: "Datasheet", href: sheet, blank: true })}
    ${html`<details class="li" style="display:block"><summary style="min-height:42px;display:flex;align-items:center;cursor:pointer" class="b">All details</summary>${rest.slice(3).map(([k, v]) => row({ title: specName(k), right: specValue(k, v) }))}${i.used_in?.length ? row({ title: "Used in", right: i.used_in.join(", ").replace(/_/g, " ") }) : ""}${i.tags?.length ? row({ title: "Tags", right: i.tags.join(", ") }) : ""}${i.notes && html`<div class="li" style="white-space:pre-wrap">${i.notes}</div>`}${row({ title: "ID", right: i.id })}</details>`}
    <div class="lab">Use it in a project</div><form class="row" data-form="use"><div class="x">${choose({ name: "project", label: "Project", bare: true, value: projects[0]?.id || "+", options: [...projects.map((x) => [x.id, x.title]), ["+", "A new project…"]] })}</div><input class="in" type="number" name="n" min="1" value="1" aria-label="How many" style="width:72px;text-align:center"><button type="submit" class="btn p">Add</button></form>`,
  { cls: "side", label: i.name, on: {
    click: { edit: () => { d.close(); editPart(i); } },
    submit: { use: async (v) => {
      let to = projects.find((x) => x.id === v.project);
      if (!to) {
        const title = `${i.name} project`;
        to = { id: (await api("/api/projects", { body: { title, description: "", parts_bom: [], conversation: [] } })).id, title };
        projects.push(to);
        const pickOne = d.querySelector("[name=project]");
        pickOne.add(new Option(title, to.id), pickOne.options.length - 1);
        pickOne.value = to.id;
      }
      await api(`/api/projects/${encodeURIComponent(to.id)}/bom/items`, { body: { item_id: i.id, quantity: Math.max(1, Number(v.n) || 1) } });
      toast(`Added to ${to.title}.`);
    } },
  } });
}

function editPart(i) {
  const d = open(html`<form data-form="save"><div class="row"><h2 class="x">${i ? `Edit ${i.name}` : "Add a part"}</h2></div><div class="col" style="gap:16px;margin-top:18px">
    ${field({ name: "name", label: "Name", value: i?.name, attrs: "required" })}
    <div class="grid" style="grid-template-columns:1fr 1fr">${field({ name: "quantity", label: "How many", type: "number", value: i ? i.quantity ?? 0 : 1, attrs: 'min="0"' })}${field({ name: "location", label: "Where it’s kept", value: i?.location })}</div>
    <div class="grid" style="grid-template-columns:1fr 1fr">${choose({ name: "category", label: "Kind", value: i?.category || "component", options: Object.entries({ ...KIND_ONE, ...(i?.category && !KIND_ONE[i.category] && { [i.category]: cap(i.category) }) }) })}${field({ name: "manufacturer", label: "Made by", value: i?.manufacturer })}</div>
    <div class="grid" style="grid-template-columns:1fr 1fr">${field({ name: "part_number", label: "Part number", value: i?.part_number })}${field({ name: "model", label: "Model", value: i?.model })}</div>
    ${field({ name: "datasheet_url", label: "Datasheet link", type: "url", value: i?.datasheet_url, place: "https://" })}${field({ name: "notes", label: "Notes", area: 3, value: i?.notes })}</div>
    <div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">${i ? "Save" : "Add it"}</button></div></form>`,
  { cls: i ? "side" : "", label: i ? "Edit part" : "Add a part", on: { submit: { save: async (v) => {
    const body = { ...v, quantity: Math.max(0, parseInt(v.quantity, 10) || 0) };
    if (i) await api("/api/items/" + encodeURIComponent(i.id), { method: "PUT", body });
    else await api("/api/items", { body });
    forget();
    d.close();
    redraw?.();
    toast(i ? "Saved." : `${v.name} is in the lab.`);
  } } } });
}
