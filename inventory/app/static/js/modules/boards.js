/** Boards: what's plugged in, what you can do to it, and what happened lately. */
import { html, api, tryApi, day, mid, when, count, size, toDate } from "./utils.js";
import { ic, btn, row, pick, back, bind, open, empty, toast } from "./ui.js";
import { lab, bus, device, plugged, setBoard, look, record } from "./state.js";
import { work, run, percent } from "./work.js";
import { shortName, softName, job, KIND_ICON } from "./words.js";
import { openPart, loadItems } from "./parts.js";
import { openAsk } from "./ask.js";

export const picture = (b) => html`<div class="pic">${ic("cpu", 54)}${b?.picture && html`<img src="${b.picture}" alt="" style="background:var(--raise)" onerror="this.remove()">`}</div>`;

const short = (id) => (id ? shortName(device(id).name) : "board");
/** One line of the server's history, as a sentence. */
export function happened(h) {
  const b = short(h.device_id);
  const m = h.flash_method || "";
  if (/^backup/.test(m)) return { icon: "archive", title: h.success ? `Backed up the ${b}` : `A backup of the ${b} stopped` };
  if (m === "restore" || /@0x9000$/.test(m)) return { icon: "undo-2", title: h.success ? `Put a backup on the ${b}` : `Putting a backup on the ${b} failed` };
  const what = h.firmware_id ? softName(h.firmware_id) : "software";
  return { icon: "download", title: h.success ? `Installed ${what}` : `Installing ${what} failed`, sub: b };
}
const installs = (hist) => hist.filter((h) => h.success && /^(usb_direct|(async_)?build_and_flash)/.test(h.flash_method || "") && !/@0x9000$/.test(h.flash_method));

export async function home(el) {
  let others = [];
  const draw = async () => {
    if (!lab.ready) { el.innerHTML = html`<h1>Looking for your board</h1><div class="sub">This takes a few seconds.</div><div class="bar unknown" style="max-width:320px;margin-top:22px"><i></i></div>`; return; }
    const b = plugged();
    const p = lab.port;
    const rec = await record();
    const mine = b ? rec.history.filter((h) => h.device_id === b.id) : [];
    const last = installs(mine)[0];
    const saved = rec.backups.filter((x) => b && x.device === b.id)[0];
    const lastBackup = saved?.at || toDate(mine.find((h) => h.success && /^backup/.test(h.flash_method))?.created_at);
    const built = rec.jobs.find((j) => j.status === "succeeded" && j.artifact_path && (!b || j.device_id === b.id) && !j.flashed
      && !installs(rec.history).some((h) => h.device_id === j.device_id && h.firmware_id === j.firmware_id && toDate(h.created_at) > toDate(j.finished_at)));
    const lately = [
      ...rec.jobs.filter((j) => j.finished_at).map((j) => ({ at: toDate(j.finished_at), icon: "hammer", title: j.status === "succeeded" ? `Built ${softName(j.firmware_id)}` : `Building ${softName(j.firmware_id)} failed`, sub: j === built ? "not installed yet" : "" })),
      ...rec.history.map((h) => ({ at: toDate(h.created_at), ...happened(h) })),
    ].sort((x, y) => (y.at || 0) - (x.at || 0)).slice(0, 4);
    const running = rec.jobs.find((j) => j.status === "running" || j.status === "queued");

    let title, sub, body;
    if (b) {
      title = `Your ${b.name} is plugged in`;
      sub = last ? `Ready when you are. Last installed: ${softName(last.firmware_id) || "software"}, ${mid(day(last.created_at))}.` : "Ready when you are. Nothing has been installed on it from here yet.";
      body = html`<div class="card hero">${picture(b)}<div style="display:flex;flex-direction:column">
        <h2 style="font-size:24px">${b.full}</h2>
        <dl class="facts"><div><dt>Last installed</dt><dd>${last ? softName(last.firmware_id) || "Software" : "Nothing yet"}</dd></div><div><dt>Last backup</dt><dd class="${lastBackup ? "" : "warn"}">${lastBackup ? day(lastBackup) : "None yet"}</dd></div>${b.memory && html`<div><dt>Memory</dt><dd>${b.memory}</dd></div>`}</dl><div class="sp"></div>
        <div class="btns row wrap" style="gap:10px">${btn("Install software", { kind: "p", icon: "download", href: "#/boards/install" })}${btn("Watch it run", { icon: "activity", href: "#/boards/watch" })}${b.copy ? "" : btn("Back it up", { icon: "archive", href: "#/boards/backups" })}${btn("Region and name", { icon: "sliders-horizontal", href: "#/boards/region" })}</div></div></div>`;
    } else if (p) {
      const maybe = p.suggested_device_ids || [];
      title = "Which board is this?";
      sub = p.chip ? "Several boards use the same chip, so pick yours. Cyber Lab remembers it." : "Something is plugged in, but it didn’t say what it is.";
      body = html`<div class="three">${maybe.map((id) => pick({ title: device(id).name, sub: device(id).full, icon: "cpu", act: "is", arg: id }))}</div>
        <div class="row wrap gap">${btn("It’s another one", { act: "choose", icon: "list" })}${!p.chip && btn("Wake it up", { href: "#/boards/wake", icon: "power" })}${btn("Look again", { act: "again", icon: "refresh-cw" })}</div>`;
    } else {
      title = "Plug in a board";
      sub = lab.inDocker ? "This copy of Cyber Lab runs in a container that can’t reach USB. Run it on the computer the board is plugged into instead: python inventory/app/app.py, from Cyber Lab’s folder." : "Use a USB cable to the computer Cyber Lab runs on. It shows up here by itself.";
      body = html`<div class="card note">${ic("cable", 22)}<div class="x"><div class="b">Already plugged in?</div><div class="m s" style="margin-top:3px">Try another cable. Some only charge.</div></div>${btn("Look again", { act: "again", icon: "refresh-cw" })}</div><div class="gap">${btn("Get software ready ahead of time", { href: "#/boards/install", icon: "cloud-download" })}</div>`;
    }
    el.innerHTML = html`<h1>${title}</h1><div class="sub">${sub}</div>
      <div class="split" style="--side:340px;gap:24px"><div>${body}
        <div class="lab">Your other boards</div><div class="others">${others.filter((o) => !b || (shortName(o.name) !== b.name && !(o.used_in || []).includes(b.id) && o.id !== b.id)).map((o) => html`<button type="button" class="card other" data-do="part" data-arg="${o.id}"><span class="tile">${ic(KIND_ICON[o.category])}</span><span><span class="b" style="display:block">${shortName(o.name)}</span><span class="m s">${o.quantity} here</span></span></button>`)}
          <a class="card other new" href="#/boards/add"><span class="tile">${ic("plus")}</span><span class="b">Add a board</span></a></div></div>
      <div>${(running || built || (b && !lastBackup && !b.copy)) && html`<div class="lab">Next</div><div class="card" style="margin-bottom:22px">${running
        ? html`<div class="b">${softName(running.firmware_id)} is being built</div><div class="m s" style="margin:4px 0 14px">For the ${short(running.device_id)}. Started ${mid(when(running.created_at))}.</div>${btn("See how it’s going", { icon: "hammer", href: "#/boards/build" })}`
        : built ? html`<div class="b">${softName(built.firmware_id)} is ready</div><div class="m s" style="margin:4px 0 14px">Built ${mid(day(built.finished_at))} for the ${short(built.device_id)}: ${job(built.env_name)[0].toLowerCase()}.</div>${btn("Install it", { icon: "download", href: "#/boards/install/" + encodeURIComponent(built.artifact_path) })}`
        : html`<div class="b">Make a first backup</div><div class="m s" style="margin:4px 0 14px">Then you can always go back to how the ${b.name} is today.</div>${btn("Back it up", { icon: "archive", href: "#/boards/backups" })}`}</div>`}
        <div class="lab">Lately</div><div class="card list">${lately.length ? lately.map((l) => row({ icon: l.icon, title: l.title, sub: [day(l.at), l.sub].filter(Boolean).join(", ") })) : html`<div class="li m">Nothing yet. What you install and back up shows here.</div>`}</div></div></div>`;
  };
  bind(el, { click: {
    is: (id) => setBoard(lab.port.port, id),
    choose: () => chooseBoard(),
    again: () => look(true),
    part: (id) => openPart(id),
  } });
  const redraw = () => draw().catch(console.warn);
  bus.addEventListener("board", redraw);
  loadItems().then((items) => { others = items.filter((i) => ["controller", "sbc"].includes(i.category) && i.quantity > 0); redraw(); }).catch(() => {});
  await draw();
  return () => bus.removeEventListener("board", redraw);
}

/** Say which plug and which board. Opens from the top bar on any screen. */
export function chooseBoard() {
  const d = open("", { cls: "big", label: "Which board", on: {
    click: {
      port: (p) => { lab.port = lab.ports.find((x) => x.port === p); draw(); },
      is: (id) => { setBoard(lab.port.port, id); d.close(); },
      again: async () => { await look(true); draw(); },
    },
  } });
  const draw = () => {
    const maybe = lab.port?.suggested_device_ids || [];
    const all = [...lab.devices].sort((a, b) => maybe.includes(b.id) - maybe.includes(a.id) || a.description.localeCompare(b.description));
    d.innerHTML = html`<div class="row"><h2 class="x">${lab.ports.length ? "Which board is this?" : "No board is plugged in"}</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>
      ${lab.ports.length > 1 ? html`<div class="lab">Plugged into</div><div class="three">${lab.ports.map((p) => pick({ on: p.port === lab.port?.port, title: p.port, sub: p.description, act: "port", arg: p.port }))}</div>` : lab.port && html`<div class="m" style="margin-top:6px">Plugged into ${lab.port.port}${lab.port.description && !lab.port.description.startsWith(lab.port.port) ? `, ${lab.port.description.replace(/\s*\(COM\d+\)$/, "")}` : ""}. ${lab.port.chip ? `Its chip is an ${lab.port.chip.toUpperCase().replace("ESP32S3", "ESP32-S3")}.` : ""}</div>`}
      ${lab.ports.length ? html`<div class="lab">The board</div><div class="three">${all.map((x) => pick({ on: x.id === lab.id, title: shortName(x.description), sub: maybe.includes(x.id) ? "Matches the chip" : "", act: "is", arg: x.id }))}</div>` : html`<div class="m" style="margin-top:8px">${lab.inDocker ? "This copy of Cyber Lab can’t reach USB. Open it on the computer the board is plugged into." : "Use a USB cable to the computer Cyber Lab runs on. If nothing shows up, try another cable."}</div>`}
      <div class="foot">${btn("Look again", { act: "again", icon: "refresh-cw" })}</div>`;
  };
  draw();
}

const drawing = (boot, reset) => html`<svg viewBox="0 0 260 150" role="img" aria-label="${boot && reset ? "Both buttons marked" : boot ? "The BOOT button marked" : "Neither button marked"}"><rect x="10" y="20" width="240" height="110" rx="10" fill="var(--pcb)" stroke="var(--pcbl)"/><rect x="95" y="42" width="70" height="66" rx="5" fill="#c9ccc6"/>${[...Array(12)].map((_, i) => html`<circle cx="${36 + i * 17}" cy="30" r="3" fill="#dcb65a"/>`)}<rect x="0" y="60" width="24" height="32" rx="4" fill="#b9bdb8"/>${[[48, boot, "BOOT"], [212, reset, "RESET"]].map(([x, on, l]) => html`${on ? html`<circle cx="${x}" cy="75" r="24" fill="none" stroke="var(--act)" stroke-width="3"/>` : ""}<rect x="${x - 13}" y="62" width="26" height="26" rx="4" fill="#ddd"/><circle cx="${x}" cy="75" r="8" fill="${on ? "var(--act)" : "#333"}"/><text x="${x}" y="118" font-size="12" font-weight="700" text-anchor="middle" fill="#fff">${l}</text>`)}</svg>`;

export async function wake(el) {
  const b = plugged();
  const j = work.job;
  const retry = j?.over && j.wake ? j : null;
  el.innerHTML = html`${back(retry ? "Go back" : "Boards", retry?.from || "#/boards")}<h1>The ${b?.name || "board"} isn’t answering</h1><div class="sub">${retry && !retry.touched ? "Nothing was changed on it. " : ""}This wakes it up, using the two small buttons on the board.</div>
    <div class="wake">${[["Hold BOOT", "Keep it held down.", drawing(1, 0)], ["Tap RESET", "Press it once and let go. Keep holding BOOT.", drawing(1, 1)], ["Let go of BOOT", "The board is now waiting.", drawing(0, 0)]].map(([t, s, pic], i) => html`<div class="card" style="padding:22px"><div class="n">${i + 1}</div><h2>${t}</h2><div class="m">${s}</div>${pic}</div>`)}</div>
    <div class="row wrap" style="margin-top:26px">${btn("Try again", { kind: "p", icon: "refresh-cw", act: "again" })}${btn("Ask for help", { icon: "message-circle", act: "ask" })}</div>
    <div class="m s" style="margin-top:18px">Still nothing? Try another cable. Some USB cables only charge.</div>
    <details style="max-width:680px;margin-top:10px"><summary style="min-height:44px;display:flex;align-items:center;cursor:pointer" class="act b">It answers, but won’t start after an install</summary><div class="m" style="margin:4px 0 12px">Install a whole copy again, not one marked “program only.” If that doesn’t help, wipe the board and start clean. This erases everything on it, so back it up first. Run this from Cyber Lab’s folder:</div><div class="card log">ERASE=1 ./scripts/flash.sh ${b?.id || "t_beam_1w"} meshcore</div></details>`;
  bind(el, { click: {
    again: async () => {
      if (retry) { start({ ...retry, steps: retry.steps.filter((s) => s.state !== "done").map(({ state, pct, ...s }) => s) }); return; }
      await look(true);
      location.hash = lab.port?.chip || lab.id ? "#/boards" : "#/boards/wake";
      if (!lab.port?.chip) throw new Error("Still no answer. Go through the three steps once more.");
    },
    ask: () => openAsk({ say: "My board won’t answer when I try to install software. What should I check?" }),
  } });
}

/** Start a job and go watch it. */
export function start(j) {
  run(j).catch((e) => toast(e.message, "oops"));
  location.hash = "#/boards/working";
}

export async function working(el) {
  const j = work.job;
  if (!j) { location.hash = "#/boards"; return; }
  const draw = () => {
    if (work.job.wake && work.job.over) { location.hash = "#/boards/wake"; return; }
    const k = work.job;
    const p = percent();
    const failed = k.steps.find((s) => s.state === "failed");
    const halfway = k.error && k.touched && failed?.run === "write";
    el.innerHTML = html`${back("Boards", "#/boards")}<h1>${!k.over ? k.title : k.error ? (failed?.run === "backup" ? "The backup stopped" : "It didn’t finish") : k.done}</h1>
      <div class="sub">${!k.over ? "Keep the cable in, and keep this page open until it’s done." : k.error ? `${k.error} ${failed?.run === "backup" ? "Nothing was changed on the board." : halfway ? "The board may not start until this works or you put a backup back." : ""}` : "You can unplug it whenever you like."}</div>
      <div class="card list" style="max-width:640px;margin-top:22px">${k.steps.map((s, i) => html`<div class="li" style="min-height:76px"><span class="stepn" style="${s.state === "now" ? "background:var(--act);color:var(--on)" : s.state === "done" ? "color:var(--ok)" : s.state === "failed" ? "color:var(--warn)" : ""}">${s.state === "done" ? ic("check", 17) : s.state === "failed" ? ic("triangle-alert", 17) : i + 1}</span><div class="x"><div class="b">${s.state === "now" ? s.doing : s.label}</div>${s.state === "now" ? html`<div class="bar ${p == null ? "unknown" : ""}" style="margin-top:9px" role="progressbar"${p == null ? "" : html` aria-valuenow="${p}"`}><i style="${p == null ? "" : `width:${Math.max(2, p)}%`}"></i></div>` : html`<div class="m s">${s.state === "done" ? "Done" : s.state === "failed" ? "Stopped here" : s.note || "Waiting"}</div>`}</div>${s.state === "now" && p != null ? html`<span class="b num">${p}%</span>` : ""}</div>`)}</div>
      ${k.saved && html`<div class="row wrap" style="max-width:640px;margin-top:14px"><span class="m s x">The backup is on the server${k.saved.blob.size ? `, ${size(k.saved.blob.size)}` : ""}.</span>${btn("Keep a copy on this computer", { act: "copy", icon: "download" })}</div>`}
      ${k.over && html`<div class="row wrap" style="margin-top:24px">${k.error ? html`${btn("Try again", { kind: "p", icon: "refresh-cw", act: "retry" })}${halfway ? btn("Put a backup back", { href: "#/boards/backups", icon: "undo-2" }) : ""}${btn("Ask for help", { act: "ask", icon: "message-circle" })}` : k.steps.some((s) => s.run === "write") ? html`${btn("Watch it run", { kind: "p", icon: "activity", href: "#/boards/watch" })}${btn("Region and name", { icon: "sliders-horizontal", href: "#/boards/region" })}` : btn("See your backups", { kind: "p", icon: "archive", href: "#/boards/backups" })}</div>`}`;
  };
  bind(el, { click: {
    retry: () => { const k = work.job; start({ ...k, steps: k.steps.filter((s) => s.state !== "done").map(({ state, pct, ...s }) => s) }); draw(); },
    copy: () => { const a = document.createElement("a"); a.href = URL.createObjectURL(work.job.saved.blob); a.download = work.job.saved.file; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); },
    ask: () => openAsk({ say: `This stopped while I was working on my board: ${work.job.error} What should I do?` }),
  } });
  bus.addEventListener("work", draw);
  draw();
  return () => bus.removeEventListener("work", draw);
}
