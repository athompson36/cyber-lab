/** Anything that reads or writes a board runs here, one at a time, and survives moving between screens. */
import { api, tryApi, cap } from "./utils.js";
import { lab, tell, stillThere, FULL, SETTINGS_ONLY } from "./state.js";
import { needsWake, plainError } from "./words.js";

export const work = { job: null };
let poll = null;

window.addEventListener("beforeunload", (e) => { if (work.job && !work.job.over) e.preventDefault(); });

async function backUp(step, { port, id, kind, name }) {
  const progress = async () => {
    const p = await tryApi("/api/flash/backup/progress");
    if (work.job?.step !== step) return;
    step.pct = p.status === "reading" ? p.pct || 0 : p.status === "assembling" ? 100 : null;
    tell("work");
  };
  if (kind === "full") poll = setInterval(progress, 2000);
  try {
    let r;
    try {
      r = await fetch("/api/flash/backup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ port, device_id: id, backup_type: kind, ...(name && { name }) }) });
    } catch { throw new Error("Lost touch with Cyber Lab’s server during the backup."); }
    if (!r.ok || /json/.test(r.headers.get("content-type") || "")) {
      const d = await r.json().catch(() => ({}));
      throw new Error(d.error || "The backup didn’t finish.");
    }
    const file = (r.headers.get("content-disposition") || "").match(/filename="?([^";]+)/)?.[1] || (name || "backup") + ".bin";
    work.job.saved = { file, blob: await r.blob() };
  } finally { clearInterval(poll); }
}

async function write(step, { port, id, path, file, address, restore }) {
  const form = new FormData();
  form.append("port", port);
  form.append("device_id", id);
  if (file) form.append("file", file, /\.bin$/i.test(file.name) ? file.name.replace(/\.bin$/i, ".bin") : file.name);
  else form.append("path", path.replace(/\\/g, "/")); // a Windows server lists them with backslashes
  // The restore route always writes from the start of memory, so partial copies go through flash with their own place.
  const whole = !address || address === "0x0";
  if (!(restore && whole) && address) form.append("addr", address);
  await api(restore && whole ? "/api/flash/restore" : "/api/flash/flash", { form });
}

/**
 * run({title, done, board, steps:[{label, doing, run:"backup"|"write", ...}]})
 * A failed step stops everything after it, so a failed backup never leads to a write.
 */
export async function run(job) {
  if (work.job && !work.job.over) throw new Error("The board is busy. Let it finish first.");
  work.job = { ...job, over: false, error: "", wake: false, step: null, saved: null, touched: false };
  const j = work.job;
  lab.busy = true;
  for (const s of j.steps) {
    j.step = s;
    s.state = "now";
    tell("work");
    try {
      if (s === j.steps[0]) await stillThere(j.board.port);
      if (s.run === "write") j.touched = true;
      await (s.run === "backup" ? backUp : write)(s, { port: j.board.port, id: j.board.id, ...s });
      s.state = "done";
    } catch (e) {
      s.state = "failed";
      j.wake = needsWake(e.message);
      j.error = cap(plainError(e.message));
      if (j.wake) j.touched = false; // it never got through to the board
      break;
    }
  }
  j.step = null;
  j.over = true;
  lab.busy = false;
  tell("work");
}

export const percent = (j = work.job) => (j?.step?.pct == null ? null : Math.round(j.step.pct));

/**
 * Where a file from this computer belongs on an ESP32.
 * A whole copy has the board's partition table at 0x8000. A program on its own goes at 0x10000, and a settings backup at 0x9000.
 */
export async function addressFor(file) {
  if (file.size === SETTINGS_ONLY) return "0x9000";
  if (FULL.includes(file.size)) return "0x0";
  const at = async (n, len) => new Uint8Array(await file.slice(n, n + len).arrayBuffer());
  const table = await at(0x8000, 2);
  if (table[0] === 0xaa && table[1] === 0x50) return "0x0";
  if ((await at(0, 1))[0] === 0xe9) return "0x10000";
  throw new Error("That file doesn’t look like software for this board, so nothing was sent.");
}
