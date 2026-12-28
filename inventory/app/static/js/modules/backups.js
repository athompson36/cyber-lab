/** Backups: make one, or put one back. */
import { html, api, when, mid, day, size } from "./utils.js";
import { ic, btn, row, pick, back, bind, open, sure, toast, empty } from "./ui.js";
import { bus, plugged, record, KIND_WORDS } from "./state.js";
import { addressFor } from "./work.js";
import { start } from "./boards.js";

export async function view(el) {
  const s = { kind: "full", name: "" };
  let list = [];
  const load = async () => { list = (await record(plugged()?.id)).backups; };
  const b = () => plugged();

  const draw = () => {
    const x = b();
    const last = list.find((k) => k.at && k.device);
    el.innerHTML = html`${back(x?.name || "Boards", "#/boards")}<h1>${!x ? "Backups" : last ? `Backed up ${/^(Today|Yesterday)/.test(day(last.at)) ? mid(day(last.at)) : "on " + day(last.at)}` : `The ${x.name} has no backup yet`}</h1><div class="sub">A backup is a copy of what’s on the board, so you can put it back.</div>
      <div class="split" style="--side:400px"><div><div class="lab">${x ? "Backups of this board" : "Every backup"}</div><div class="card list">${list.length ? list.map((k) => html`<div class="li tight keep"><span class="tile">${ic("archive")}</span><div class="x"><div class="b">${k.title || (k.at ? when(k.at) : k.name)}</div><div class="m s">${[k.title && k.at && when(k.at), KIND_WORDS[k.kind], size(k.size), !k.device && "board not recorded"].filter(Boolean).join(", ")}</div></div>${btn("Put it back", { icon: "undo-2", act: "restore", arg: k.path, off: !x || x.copy })}${btn(ic("trash-2", 18), { kind: "sq", act: "drop", arg: k.path, title: "Delete this backup" })}</div>`) : empty("archive", "Nothing here yet", "Make the first one before you change anything.")}</div>
        ${x && !x.copy ? html`<div class="gap">${btn("Put back a file from this computer", { icon: "file-up", act: "file" })}<input type="file" accept=".bin" name="upload" hidden></div>` : ""}</div>
      <div class="card">${!x || x.copy ? html`<h2>Back it up now</h2><div class="m" style="margin:8px 0 16px">${x ? `Cyber Lab can’t read a ${x.name}, so it can’t back it up.` : "Plug in a board to back it up."}</div>${btn("Go to Boards", { href: "#/boards" })}` : html`<h2>Back it up now</h2><div class="col" style="margin:16px 0">${pick({ on: s.kind === "full", title: "Everything", sub: x.memory === "16 MB" ? "About 25 minutes" : "Takes several minutes", act: "kind", arg: "full" })}${pick({ on: s.kind === "app", title: "Only the software", sub: "Shorter", act: "kind", arg: "app" })}${pick({ on: s.kind === "nvs", title: "Only its settings", sub: "Shortest", act: "kind", arg: "nvs" })}</div>
        <label class="field"><span class="t">Name</span><input class="in" name="name" maxlength="60" value="${s.name}" placeholder="Such as “Before the update”" autocomplete="off"></label><div class="gap">${btn("Start the backup", { kind: "p wide", icon: "archive", act: "go" })}</div><div class="m s" style="margin-top:14px">The SD card isn’t included. To copy one, take it out and use a card reader.</div>`}</div></div>`;
  };

  const putBack = async ({ path, file, addr, label, kind }) => {
    const x = b();
    // A copy of only the software or settings has its own place. At the very start it would stop the board from starting.
    const address = file ? await addressFor(file) : addr;
    if (!address) throw new Error("That file doesn’t look like a backup of a board, so nothing was sent.");
    const part = address === "0x9000" ? "Its settings" : address === "0x10000" ? "Its software" : "";
    const ok = await sure({ title: `Put this back on the ${x.name}?`, yes: "Put it back", bad: true,
      body: html`<b style="color:var(--text)">${label}</b><div style="margin-top:8px">${part ? `${part} will be replaced with this copy. The rest stays as it is.` : "Everything on the board now will be replaced with this copy."} Keep the cable in until it’s done.</div>${!part && kind === "" && !file ? html`<div class="warn b" style="margin-top:10px">Cyber Lab didn’t make this file, so check it’s for this board.</div>` : ""}` });
    if (!ok) return;
    start({ title: `Putting the backup on the ${x.name}`, done: `The ${x.name} is back to how it was`, board: x, from: "#/boards/backups",
      steps: [{ run: "write", restore: true, label: "Put it back", doing: "Writing it to the board", path, file, address }] });
  };

  bind(el, {
    click: {
      kind: (k) => { s.kind = k; draw(); },
      go: () => {
        const x = b();
        const name = s.name.trim().replace(/[^\w-]+/g, "-").replace(/^-+|-+$/g, "");
        if (name && list.some((k) => k.name.toLowerCase() === name.toLowerCase() + ".bin")) throw new Error("There’s already a backup with that name. Pick another.");
        start({ title: `Backing up the ${x.name}`, done: `The ${x.name} is backed up`, board: x, from: "#/boards/backups", steps: [{ run: "backup", kind: s.kind, name, label: "Back it up", doing: "Backing up" }] });
      },
      restore: (p) => { const k = list.find((y) => y.path === p); return putBack({ path: p, addr: k.addr, kind: k.kind, label: k.title || when(k.at) || k.name }); },
      file: () => el.querySelector("[name=upload]").click(),
      drop: async (p) => {
        const k = list.find((y) => y.path === p);
        if (!(await sure({ title: "Delete this backup?", body: html`<b style="color:var(--text)">${k.title || when(k.at) || k.name}</b><div style="margin-top:8px">It’s gone for good. You won’t be able to put it back.</div>`, yes: "Delete it", bad: true }))) return;
        await api("/api/flash/file", { method: "DELETE", body: { path: p } });
        await load();
        draw();
        toast("Deleted.");
      },
    },
    input: { name: (v) => { s.name = v; } },
    change: { upload: async (_, f) => { const file = f.files[0]; f.value = ""; if (file) await putBack({ file, label: `${file.name}, ${size(file.size)}` }); } },
  });
  await load();
  draw();
  const on = async () => { await load(); draw(); };
  bus.addEventListener("board", on);
  return () => bus.removeEventListener("board", on);
}
