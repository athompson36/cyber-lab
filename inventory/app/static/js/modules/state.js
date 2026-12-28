/** Which board is plugged in. Picked once here, and every screen reads it. */
import { tryApi, toDate } from "./utils.js";
import { shortName, fullName } from "./words.js";

export const bus = new EventTarget();
export const tell = (name) => bus.dispatchEvent(new Event(name));

export const lab = {
  ready: false, // the first look has finished
  looking: false, // asking a board what it is
  inDocker: false,
  ports: [], // [{port, description, chip, suggested_device_ids}]
  port: null, // the one in use
  id: null, // which board that is
  sure: false, // false when several boards share the chip and nobody has said which
  devices: [],
  pictures: {},
  busy: false, // something is reading or writing the board
};

const SAID = "cyberlab.board."; // what the person told us, by the board's own hardware number
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private window */ } },
};
const keep = () => { try { sessionStorage.setItem("cyberlab.ports", JSON.stringify(lab.ports)); } catch { /* fine */ } };

export const device = (id = lab.id) => {
  const d = lab.devices.find((x) => x.id === id);
  if (!id) return null;
  const desc = d?.description || id;
  return { id, name: shortName(desc), full: fullName(desc), chip: d?.chip || "", memory: (d?.flash_size || "").replace(/(\d)MB/, "$1 MB"), copy: d?.flash_method === "uf2", picture: lab.pictures[id] || "" };
};
export const plugged = () => (lab.port && lab.id ? { ...device(), port: lab.port.port } : null);

function settle() {
  const p = lab.ports.find((x) => x.port === lab.port?.port) || lab.ports.find((x) => x.chip) || lab.ports[0] || null;
  lab.port = p;
  lab.id = null;
  lab.sure = false;
  if (!p) return;
  // Two kinds of board can share a chip and a plug, so only the hardware number is trusted from one time to the next.
  const said = p.said || (p.mac && store.get(SAID + p.mac));
  const maybe = p.suggested_device_ids || [];
  if (said && lab.devices.some((d) => d.id === said) && (!maybe.length || maybe.includes(said) || device(said).chip === p.chip)) {
    lab.id = said;
    lab.sure = true;
  } else if (maybe.length === 1) {
    lab.id = maybe[0];
    lab.sure = true;
  }
}

/** The person says which plug and which board. */
export function setBoard(port, id) {
  lab.port = lab.ports.find((p) => p.port === port) || lab.port;
  lab.id = id;
  lab.sure = true;
  if (lab.port) {
    lab.port.said = id;
    if (lab.port.mac) store.set(SAID + lab.port.mac, id);
    store.set(SAID + lab.port.port, id);
    keep();
  }
  tell("board");
}

/** Look at what's plugged in. detect asks each board for its chip, which restarts it, so it only happens for a new plug or when asked. */
export async function look(detect = false) {
  if (lab.looking || lab.busy) return;
  if (!detect) {
    const d = await tryApi("/api/flash/ports", null);
    if (!d || lab.looking || lab.busy) return;
    lab.inDocker = !!d.in_container_no_usb;
    const names = (d.ports || []).map((p) => p.port).sort().join();
    const before = lab.ports.map((p) => p.port).sort().join();
    if (names === before && lab.ready) return;
    const fresh = (d.ports || []).some((p) => !lab.ports.some((q) => q.port === p.port));
    if (!fresh) {
      lab.ports = lab.ports.filter((p) => d.ports.some((q) => q.port === p.port));
      settle();
      lab.ready = true;
      tell("board");
      return;
    }
    // Leave a board that's being watched alone.
    const s = await tryApi("/api/debug/serial", {});
    if (s.active) {
      const seen = remembered();
      lab.ports = d.ports.map((p) => lab.ports.find((q) => q.port === p.port) || seen.find((q) => q.port === p.port) || { ...p, said: store.get(SAID + p.port) }); // it can't be asked now, and it hasn't been unplugged
      settle();
      lab.ready = true;
      tell("board");
      return;
    }
    const seen = remembered();
    if (!lab.ready && d.ports.every((p) => seen.some((q) => q.port === p.port))) {
      lab.ports = d.ports.map((p) => seen.find((q) => q.port === p.port));
      settle();
      lab.ready = true;
      tell("board");
      return;
    }
  }
  lab.looking = true;
  tell("board");
  const d = await tryApi("/api/flash/ports?detect=1", null);
  lab.looking = false;
  if (d) {
    lab.ports = d.ports || [];
    lab.inDocker = !!d.in_container_no_usb;
    keep();
    settle();
    if (lab.port && lab.sure) store.set(SAID + lab.port.port, lab.id);
  }
  lab.ready = true;
  tell("board");
}
/** Right before anything is written: is it still the same board? Someone may have swapped it since. */
export async function stillThere(port) {
  const was = lab.ports.find((p) => p.port === port);
  const d = await tryApi("/api/flash/ports?detect=1", null);
  const now = d?.ports?.find((p) => p.port === port);
  if (d && !now) throw new Error("The board isn’t plugged in any more. Nothing was sent.");
  if (!was?.mac || !now?.mac || was.mac === now.mac) return;
  lab.ports = d.ports;
  keep();
  settle();
  tell("board");
  throw new Error("A different board is plugged in now, so nothing was sent. Check which one it is, then start again.");
}
const remembered = () => { try { return JSON.parse(sessionStorage.getItem("cyberlab.ports")) || []; } catch { return []; } };

let firstLook;
let gotNames;
/** Resolves once board names have loaded, and once the first look at the plugs is done. */
export const names = new Promise((ok) => { gotNames = ok; });
export const looked = new Promise((ok) => { firstLook = ok; });

export async function startLooking() {
  const [dev, cat] = await Promise.all([tryApi("/api/flash/devices"), tryApi("/api/devices/catalog")]);
  lab.devices = dev.devices || [];
  const base = cat.flasher_image_base || "";
  (cat.devices || []).forEach((d) => { if (d.flasher_image) lab.pictures[d.id] = base + "/" + d.flasher_image; });
  lab.pictures.ht_mesh_pocket_10000 ||= lab.pictures.heltec_meshpocket_10000 || "";
  gotNames();
  await look();
  firstLook();
  setInterval(() => look(), 5000);
}

/** History, builds and files, put together the way people think of them. */
export async function record(id) {
  const [h, j, f] = await Promise.all([
    tryApi("/api/fleet/flash-history?limit=200" + (id ? "&device_id=" + encodeURIComponent(id) : "")),
    tryApi("/api/flash/build/jobs"),
    tryApi("/api/flash/artifacts"),
  ]);
  const history = h.history || [];
  return { history, jobs: (j.jobs || []).filter((x) => !id || x.device_id === id), files: f.files || [], backups: backups(f.files || [], history, id) };
}

export const FULL = [4, 8, 16].map((n) => n * 1048576);
export const SOFTWARE_ONLY = 0x180000;
export const SETTINGS_ONLY = 0x6000;
export const backupKind = (n) => (n === SOFTWARE_ONLY ? "app" : n === SETTINGS_ONLY ? "nvs" : FULL.includes(n) ? "full" : "");
export const KIND_WORDS = { full: "Everything on the board", app: "Only the software", nvs: "Only its settings", "": "A file someone added" };

function backups(files, history, id) {
  return files.filter((f) => f.type === "backup").map((f) => {
    const made = history.find((h) => h.success && /^backup_/.test(h.flash_method) && h.message === f.name);
    const auto = f.name.match(/^backup_(.+)_(full|app|nvs)_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)\.bin$/);
    return {
      ...f,
      device: made?.device_id || auto?.[1] || null,
      kind: backupKind(f.size) || auto?.[2] || "",
      at: made ? toDate(made.created_at) : auto ? new Date(auto[3], auto[4] - 1, auto[5], auto[6], auto[7], auto[8]) : null,
      title: auto ? "" : f.name.replace(/\.bin$/i, "").replace(/[_-]+/g, " "),
    };
  }).filter((b) => !id || !b.device || b.device === id).sort((a, b) => (b.at || 0) - (a.at || 0));
}
