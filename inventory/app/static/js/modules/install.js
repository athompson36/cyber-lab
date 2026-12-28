/** Install software: pick what the board should do, see what it replaces, then do it. */
import { html, api, tryApi, when, mid, size, count } from "./utils.js";
import { ic, btn, row, pick, toggle, back, bind, open, sure, field, choose, values, toast, empty } from "./ui.js";
import { lab, bus, device, plugged, record } from "./state.js";
import { addressFor } from "./work.js";
import { SOFTWARE, softName, job, shortName, plainError } from "./words.js";
import { picture, start } from "./boards.js";

const REPOS = { meshcore: ["meshcore-dev", "MeshCore"], meshtastic: ["meshtastic", "firmware"] };

/** Everything known about one software file, from where the server keeps it. */
export function describe(f) {
  const seg = f.path.split(/[\\/]/);
  const base = seg.pop();
  const dir = seg.pop() || "";
  const stamp = dir.match(/(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)$/) || dir.match(/^(\d{4})-(\d\d)-(\d\d)$/);
  const at = stamp ? new Date(stamp[1], stamp[2] - 1, stamp[3], stamp[4] || 0, stamp[5] || 0) : null;
  const env = dir.match(/^build_(.+)_\d{8}_\d{6}$/)?.[1] || "";
  const got = dir === "ota";
  return { ...f, base, dir, at, env, got, whole: f.addr === "0x0", title: got ? base.replace(/\.bin$/, "").replace(/_/, " ") : at ? `Built here ${mid(stamp[4] ? when(at) : at.toLocaleDateString("en-US", { month: "long", day: "numeric" }))}` : `${dir}, ${base}` };
}

export async function view(el, [ready]) {
  const pickState = { fw: "", env: "", path: ready || "", file: null, first: true };
  let ctx, builds, files;

  const load = async () => { files = (await tryApi("/api/flash/artifacts")).files || []; };
  [ctx, builds] = await Promise.all([tryApi("/api/config-wizard/context"), tryApi("/api/flash/build-config").then((d) => d.builds || [])]);
  await load();

  const board = () => plugged();
  const mine = () => files.filter((f) => f.type === "artifact" && f.device === board()?.id).map(describe);
  const options = () => {
    const known = (ctx.devices || []).find((d) => d.id === board()?.id)?.compatible_firmware || [];
    return [...new Set([...known, ...builds.filter((x) => x.device_id === board()?.id).map((x) => x.firmware_id), ...mine().map((f) => f.firmware)])];
  };
  const envs = () => builds.find((x) => x.device_id === board()?.id && x.firmware_id === pickState.fw)?.envs || [];
  /** Copies to offer. When a build made a whole file and a part of it, only the whole one is offered. */
  const copies = () => {
    const safe = pickState.env.replace(/[^\w-]/g, "_");
    const l = mine().filter((f) => f.firmware === pickState.fw && (!f.env || !safe || f.env === safe));
    return l.filter((f) => f.whole || f.got || !l.some((g) => g !== f && g.dir === f.dir && g.whole)).sort((a, b) => (b.at || 0) - (a.at || 0) || b.path.localeCompare(a.path));
  };
  const settle = () => {
    if (pickState.path) {
      const f = files.map((x) => (x.type === "artifact" ? describe(x) : null)).find((x) => x && x.path === pickState.path);
      if (f && f.device === board()?.id) { pickState.fw = f.firmware; if (f.env) pickState.env = envs().find((e) => e.replace(/[^\w-]/g, "_") === f.env) || pickState.env; }
      else if (!pickState.any) pickState.path = "";
    }
    if (!pickState.fw) pickState.fw = options().find((o) => mine().some((f) => f.firmware === o)) || options()[0] || "file";
    if (pickState.fw !== "file" && !envs().includes(pickState.env)) pickState.env = envs()[0] || "";
    if (!pickState.path && pickState.fw !== "file") pickState.path = copies()[0]?.path || "";
  };

  const draw = () => {
    const b = board();
    if (!b) {
      el.innerHTML = html`${back("Boards", "#/boards")}<h1>${lab.ports.length ? "First, say which board this is" : "Plug in a board first"}</h1><div class="sub">Then you can pick what to install.</div><div class="gap">${btn(lab.ports.length ? "Pick the board" : "Go to Boards", { kind: "p", href: "#/boards" })}</div>
        <div style="max-width:680px;margin-top:34px"><div class="lab">Or get a copy ready ahead of time</div><div class="card list">${row({ icon: "cloud-download", title: "Get a release", sub: "Downloads from MeshCore or Meshtastic on GitHub", act: "release" })}${row({ icon: "hammer", title: "Build one", sub: "From the source code on this server", href: "#/boards/build" })}${row({ icon: "folder", title: "Every file on the server", sub: "For any board, with sizes", act: "all" })}</div></div>`;
      return;
    }
    if (b.copy) {
      el.innerHTML = html`${back(b.name, "#/boards")}<h1>The ${b.name} takes its software as a copied file</h1><div class="sub">Cyber Lab can’t write to this kind of board. You drag a file onto it instead.</div>
        <div class="card list" style="max-width:680px;margin-top:22px">${["Connect it with its magnetic USB cable.", "Double-tap RESET. A drive called HT-n5262 shows up on your computer.", "Copy the .uf2 file onto that drive. The board restarts by itself."].map((t, i) => html`<div class="li"><span class="stepn">${i + 1}</span><span class="x">${t}</span></div>`)}</div>
        <div class="row wrap gap">${btn("Get the software", { kind: "p", icon: "external-link", href: "https://flasher.meshtastic.org", blank: true })}${b.id === "ht_mesh_pocket_10000" ? btn("Andrew’s notes", { icon: "file-text", href: "/api/devices/ht_mesh_pocket_10000/notes/FLASHING_UF2.md", blank: true }) : ""}</div>`;
      return;
    }
    settle();
    const s = pickState;
    const isFile = s.fw === "file";
    const list = isFile ? [] : copies();
    const chosen = isFile ? s.file : files.find((f) => f.path === s.path);
    const env = envs();
    const canBuild = env.length > 0;
    el.innerHTML = html`${back(b.name, "#/boards")}<h1>Install software</h1><div class="sub">Pick what the board should do. The rest is filled in for this board.</div>
      <div class="split"><div>
        <div class="lab">Software</div><div class="three">${options().map((o) => pick({ on: s.fw === o, title: softName(o), sub: SOFTWARE[o]?.[1] || "", icon: SOFTWARE[o]?.[2] || "code", act: "fw", arg: o }))}${pick({ on: isFile, title: "A file of mine", sub: "Choose a .bin from this computer", icon: "file-up", act: "fw", arg: "file" })}</div>
        ${env.length > 1 && !isFile && html`<div class="lab">Its job</div><div class="three">${env.map((e) => pick({ on: s.env === e, title: job(e)[0], sub: job(e)[1], act: "env", arg: e }))}</div>`}
        ${isFile ? html`<div class="lab">Your file</div><button type="button" class="drop" data-do="file" data-drop>${ic("file-up", 28)}<span>${s.file ? html`<span class="b" style="color:var(--text)">${s.file.name}</span>, ${size(s.file.size)}` : "Choose a .bin file, or drop it here"}</span></button><input type="file" accept=".bin" name="upload" hidden>`
        : html`<div class="lab">Which copy</div><div class="card list">${list.slice(0, 4).map((f) => html`<button type="button" class="li ${f.path === s.path ? "on" : ""}" data-do="path" data-arg="${f.path}" aria-pressed="${f.path === s.path ? "true" : "false"}"><span class="tile">${ic(f.got ? "cloud-download" : "check")}</span><span class="x"><span class="b" style="display:block">${f.title}</span><span class="m s">${[f.env && job(f.env)[0], size(f.size), !f.whole && "program only"].filter(Boolean).join(", ")}</span></span>${f.path === s.path ? html`<span class="b act">Picked</span>` : ""}</button>`)}
          ${s.path && !list.slice(0, 4).some((f) => f.path === s.path) ? row({ icon: "check", title: chosen?.name || s.path, sub: "Picked from every file", right: html`<span class="b act">Picked</span>`, cls: "on" }) : ""}
          ${!list.length && !s.path ? html`<div class="li"><span class="tile">${ic("package")}</span><span class="x"><span class="b" style="display:block">No copy on the server yet</span><span class="m s">Get one below, then install it.</span></span></div>` : ""}
          ${REPOS[s.fw] && row({ icon: "cloud-download", title: "Get the latest release", sub: `Downloads from ${softName(s.fw)} on GitHub`, act: "release" })}
          ${canBuild && row({ icon: "hammer", title: "Build a new one", sub: "From the source code on this server", href: `#/boards/build/${s.fw}/${encodeURIComponent(s.env)}` })}
          ${row({ icon: "folder", title: "Every file on the server", sub: "For any board, with sizes", act: "all" })}</div>`}
      </div>
      <div class="card"><div class="row" style="gap:16px"><div style="width:84px;flex:none">${picture(b)}</div><div><h3>${b.name}</h3><div class="s ok b row" style="gap:7px"><i class="dot"></i>Plugged in</div></div></div>
        <div style="margin:14px 0 6px">${row({ title: "Software", right: isFile ? "Your file" : softName(s.fw) })}${!isFile && env.length > 1 ? row({ title: "Job", right: job(s.env)[0] }) : ""}${toggle({ name: "first", on: s.first, title: "Back it up first", sub: b.memory === "16 MB" ? "About 25 minutes" : "Takes several minutes" })}</div>
        ${btn("Install", { kind: "p wide", icon: "download", act: "go", off: !chosen })}
        <div class="m s" style="margin-top:14px">${chosen ? "The board’s SD card is never touched." : isFile ? "Choose your file first." : "Get or build a copy first."}</div></div></div>`;
  };

  const take = (f) => {
    if (!f) return;
    if (!/\.bin$/i.test(f.name)) throw new Error("That needs to be a .bin file.");
    pickState.file = f;
    draw();
  };

  bind(el, {
    click: {
      fw: (v) => { Object.assign(pickState, { fw: v, env: "", path: "", any: false }); draw(); },
      env: (v) => { Object.assign(pickState, { env: v, path: "", any: false }); draw(); },
      path: (v) => { pickState.path = v; draw(); },
      file: () => el.querySelector("[name=upload]").click(),
      release: () => getRelease(),
      all: () => everyFile(),
      go: async () => {
        const b = board();
        const s = pickState;
        const isFile = s.fw === "file";
        const f = isFile ? null : files.find((x) => x.path === s.path);
        const address = isFile ? await addressFor(s.file) : f.addr; // the server reads it from the file itself
        if (!address) throw new Error("That file doesn’t look like software for a board. Get or build another copy.");
        const what = isFile ? s.file.name : `${softName(f.firmware || s.fw)}${s.env && envs().length > 1 ? `, ${job(s.env)[0].toLowerCase()}` : ""}`;
        const other = f && f.device !== b.id;
        const ok = await sure({
          title: `Replace what’s on the ${b.name}?`, yes: s.first ? "Back up and install" : "Install without a backup", bad: !s.first || other,
          body: html`${what} will take the place of the software on it now. ${s.first ? "A backup is made first, so you can go back." : html`<b class="warn">There’s no backup, so you can’t go back.</b>`}
            ${other && html`<div class="warn b" style="margin-top:10px">This file was made for ${f.device ? "the " + device(f.device).name : "another board"}. It may stop the ${b.name} from starting.</div>`}
            ${address === "0x10000" && html`<div style="margin-top:10px">This file is the program only. It relies on the rest of what’s already on the board.</div>`}
            <div class="card raise list" style="margin-top:18px;color:var(--text)">${s.first && row({ icon: "archive", title: "1. Back it up", sub: b.memory === "16 MB" ? "About 25 minutes" : "Several minutes" })}${row({ icon: "download", title: `${s.first ? "2. " : ""}Install ${what}`, sub: "Keep the cable in until it says it’s done" })}</div>`,
        });
        if (!ok) return;
        start({
          title: `Installing on the ${b.name}`, done: `${isFile ? "Your software" : softName(f.firmware || s.fw)} is on the ${b.name}`, board: b, from: "#/boards/install",
          steps: [
            ...(s.first ? [{ run: "backup", kind: "full", label: "Back it up", doing: "Backing up", note: "First" }] : []),
            { run: "write", label: `Install ${what}`, doing: "Installing", path: s.path, file: isFile ? s.file : null, address },
          ],
        });
      },
    },
    change: { first: (v) => { pickState.first = v; }, upload: (_, f) => take(f.files[0]) },
  });
  el.addEventListener("dragover", (e) => { const d = e.target.closest("[data-drop]"); if (d) { e.preventDefault(); d.classList.add("over"); } });
  el.addEventListener("dragleave", (e) => e.target.closest?.("[data-drop]")?.classList.remove("over"));
  el.addEventListener("drop", (e) => { if (e.target.closest("[data-drop]")) { e.preventDefault(); try { take(e.dataTransfer.files[0]); } catch (x) { toast(x.message, "oops"); } } });

  function getRelease() {
    const b = board();
    const ids = lab.devices.map((x) => x.id).filter((x) => !device(x).copy);
    const get = { id: b?.id || (ids.includes("t_beam_1w") ? "t_beam_1w" : ids[0]), fw: b ? pickState.fw : "meshcore" };
    const guess = () => (get.fw === "meshcore" ? (b && pickState.env) || builds.find((x) => x.device_id === get.id && x.firmware_id === "meshcore")?.envs?.[0] || "" : get.id.replace(/_/g, "-").replace(/^t-beam/, "tbeam"));
    const again = () => { d.querySelector("[name=filter]").value = guess(); };
    const d = open(html`<form data-form="get"><h2>${b ? `Get ${softName(get.fw)} for the ${b.name}` : "Get a release"}</h2><div class="m" style="margin:8px 0 18px">It’s downloaded to the server. Nothing goes on the board yet.</div>
      <div class="col" style="gap:16px">${!b && html`<div class="grid" style="grid-template-columns:1fr 1fr">${choose({ name: "id", label: "Board", value: get.id, options: ids.map((x) => [x, device(x).name]) })}${choose({ name: "fw", label: "Software", value: get.fw, options: Object.keys(REPOS).map((x) => [x, softName(x)]) })}</div>`}${field({ name: "tag", label: "Version", place: "Newest", hint: "Leave it empty for the newest one." })}${field({ name: "filter", label: "Only files with this in their name", value: guess(), hint: "This picks the file made for your board." })}</div>
      <div class="foot">${btn("Cancel", { act: "close" })}<button class="btn p" type="submit">${ic("cloud-download", 18)}Download</button></div></form>`,
    { label: "Get the latest release", on: { change: { id: (v) => { get.id = v; again(); }, fw: (v) => { get.fw = v; again(); } }, submit: { get: async (v) => {
      const [owner, repo] = REPOS[get.fw];
      let r;
      try {
        r = await api("/api/flash/download-release", { body: { owner, repo, tag: v.tag, device_id: get.id, firmware_id: get.fw, asset_filter: v.filter } });
      } catch (e) {
        throw new Error(/no matching/i.test(e.message) ? "That release has no file with that in its name. Try fewer letters, or another version." : /404/.test(e.message) ? "GitHub has no version with that name." : `The download didn’t work. ${e.message}`);
      }
      await load();
      pickState.path = r.path;
      d.close();
      draw();
      toast(b ? "Downloaded. It’s picked and ready to install." : `Downloaded. It’s here for when you plug in the ${device(get.id).name}.`);
    } } } });
  }

  function everyFile() {
    let only = "";
    const d = open("", { cls: "big", label: "Every file on the server", on: { click: {
      only: (k) => { only = k; fill(); },
      use: (p) => { Object.assign(pickState, { path: p, any: true }); const f = files.find((x) => x.path === p); if (f.device === board().id) { pickState.fw = f.firmware; pickState.env = ""; } d.close(); draw(); },
      drop: async (p) => {
        if (!(await sure({ title: "Delete this file?", body: "It’s removed from the server for good. If you built it, you’d have to build it again.", yes: "Delete it", bad: true }))) return;
        await api("/api/flash/file", { method: "DELETE", body: { path: p, allow_artifact: true } });
        if (pickState.path === p) pickState.path = "";
        await load();
        fill();
        draw();
      },
    } } });
    const fill = () => {
      const every = files.filter((f) => f.type === "artifact").map(describe);
      const kinds = [...new Set(every.map((f) => f.firmware))];
      const l = every.filter((f) => !only || f.firmware === only);
      d.innerHTML = html`<div class="row"><h2 class="x">${count(every.length, "software file")} on the server</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>${kinds.length > 1 && html`<div class="seg" style="margin-top:16px">${[["", "All"], ...kinds.map((k) => [k, softName(k)])].map(([k, n]) => html`<button type="button" data-do="only" data-arg="${k}" aria-pressed="${k === only ? "true" : "false"}">${n}</button>`)}</div>`}<div style="margin-top:12px">${l.length ? l.map((f) => html`<div class="li tight"><div class="x"><div class="b">${softName(f.firmware)} for the ${shortName(device(f.device).name)}</div><div class="m s">${f.title}. ${f.base}, ${size(f.size)}</div></div>${board() && !board().copy ? btn("Use", { act: "use", arg: f.path }) : ""}${btn(ic("trash-2", 18), { kind: "sq bad", act: "drop", arg: f.path, title: "Delete" })}</div>`) : empty("folder", "Nothing here yet", "Files you download or build show up here.")}</div>`;
    };
    fill();
  }

  const on = () => { if (!document.querySelector("dialog[open]")) draw(); };
  bus.addEventListener("board", on);
  draw();
  return () => bus.removeEventListener("board", on);
}
