/** Watch it run: the board's own messages, live. */
import { html, api, tryApi } from "./utils.js";
import { ic, btn, row, choose, back, bind, toast } from "./ui.js";
import { lab, device, plugged } from "./state.js";
import { work } from "./work.js";
import { openAsk } from "./ask.js";
import { plainError } from "./words.js";

const GOOD = /\b(ok|success|ready|detected|connected|started)\b/i;
const POOR = /\b(error|fail(ed|ure)?|panic|abort|guru|brownout|not found|timeout)\b/i;

export async function view(el) {
  const s = { on: false, port: "", baud: 115200, lines: [], about: null, stopped: false };
  let timer = null;
  let gone = false;
  const name = () => plugged()?.name || "board";

  const paint = () => {
    const log = el.querySelector(".runlog");
    if (!log) return;
    const low = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    log.innerHTML = s.lines.length ? html`${s.lines.map((l) => html`<div class="${POOR.test(l) ? "warn" : GOOD.test(l) ? "ok" : ""}">${l || "\u00a0"}</div>`)}` : html`<span class="m">${s.on ? "Waiting for the board to say something. Tap RESET on it if nothing comes." : "Not watching."}</span>`;
    if (low) log.scrollTop = log.scrollHeight;
  };
  const draw = () => {
    if (!lab.port) { el.innerHTML = html`${back("Boards", "#/boards")}<h1>Plug in a board first</h1><div class="sub">Then you can watch what it says.</div>`; return; }
    const a = s.about;
    el.innerHTML = html`${back(plugged()?.name || "Boards", "#/boards")}<div class="head"><div class="x"><h1>${s.on ? `The ${name()} is being watched` : `Not watching the ${name()}`}</h1><div class="sub">These are the board’s own messages, as it sends them.</div></div>${btn("Clear", { act: "clear" })}${s.on ? btn("Stop watching", { icon: "square", act: "stop" }) : btn("Start watching", { kind: "p", icon: "activity", act: "start" })}</div>
      <div class="split" style="--side:340px;gap:24px"><div class="card log runlog" role="log" tabindex="0" aria-label="Messages from the board"></div>
      <div><div class="lab">About this board</div><div class="card list">
        ${row({ title: "Chip", right: a?.chip_raw || (lab.port.chip || plugged()?.chip || "Unknown").toUpperCase().replace("ESP32S3", "ESP32-S3") })}
        ${row({ title: "Memory", right: a?.flash_size || plugged()?.memory || "Unknown" })}
        ${a?.features ? row({ title: "Has", right: a.features }) : ""}${a?.crystal ? row({ title: "Crystal", right: a.crystal }) : ""}${a?.mac ? row({ title: "Address", right: html`<span class="num">${a.mac}</span>` }) : ""}${a?.suggested_device_ids?.length ? row({ title: "Boards with this chip", sub: a.suggested_device_ids.map((x) => device(x).name).join(", ") }) : ""}
        ${lab.ports.length > 1 ? html`<div class="li"><div class="x b">Plugged into</div>${choose({ name: "port", label: "Plugged into", bare: true, value: s.port || lab.port.port, options: lab.ports.map((p) => [p.port, p.port]) })}</div>` : row({ title: "Plugged into", right: html`<span class="s">${lab.port.port}</span>` })}
        <div class="li"><div class="x b">Speed</div><div style="width:130px">${choose({ name: "baud", label: "Speed", bare: true, value: s.baud, options: [9600, 57600, 115200, 230400, 460800, 921600].map((b) => [b, b]) })}</div></div></div>
        <div style="margin-top:12px">${btn("Check the board again", { kind: "wide", icon: "scan-search", act: "check" })}</div>
        <div class="lab">Something wrong?</div>${btn("Ask about these messages", { kind: "wide", icon: "message-circle", act: "ask" })}</div></div>`;
    paint();
  };
  const read = async () => {
    const d = await tryApi("/api/debug/serial", null);
    if (!d || gone) return;
    const same = d.lines?.length === s.lines.length && d.lines?.at(-1) === s.lines.at(-1);
    s.lines = d.lines || [];
    if (s.on && !d.active) { s.on = false; draw(); } else if (!same) paint();
  };
  const begin = async () => {
    if (work.job && !work.job.over) throw new Error("The board is busy right now. Watch it when that’s done.");
    try { await api("/api/debug/serial/start", { body: { port: s.port || lab.port.port, baud: s.baud } }); } catch (e) { throw new Error(plainError(e.message)); }
    s.on = true;
    s.lines = [];
    draw();
    clearInterval(timer);
    timer = setInterval(read, 1500);
    await read();
  };
  const end = async () => { clearInterval(timer); s.on = false; await tryApi("/api/debug/serial/stop", null, { method: "POST" }); };

  bind(el, {
    click: {
      start: begin,
      stop: async () => { await end(); draw(); },
      clear: async () => { await api("/api/debug/serial/clear", { method: "POST" }); s.lines = []; paint(); },
      check: async () => {
        const was = s.on;
        if (was) await end();
        const d = await api("/api/fleet/inspect", { body: { port: s.port || lab.port.port, device_id: plugged()?.id, save_snapshot: true } }).catch((e) => { throw new Error(plainError(e.message)); });
        const i = d.inspection || {};
        if (d.ok === false || i.error) { draw(); throw new Error(plainError(i.error || d.error)); }
        s.about = i;
        draw();
        toast("Checked, and saved to its records.");
        if (was) await begin();
      },
      ask: () => openAsk({ say: `Here are the last messages from my ${name()}. Is anything wrong?`, extra: s.lines.slice(-40).join("\n") }),
    },
    change: {
      baud: async (v) => { s.baud = Number(v); if (s.on) { await end(); await begin(); } },
      port: async (v) => { s.port = v; if (s.on) { await end(); await begin(); } },
    },
  });
  draw();
  if (lab.port) begin().catch((e) => { draw(); toast(e.message, "oops"); });
  // Closing the tab lets go of the board too.
  const bye = () => { if (s.on) navigator.sendBeacon("/api/debug/serial/stop"); };
  addEventListener("pagehide", bye);
  return () => { gone = true; removeEventListener("pagehide", bye); clearInterval(timer); if (s.on) end(); };
}
