/** Andrew's ids, in words anyone can read. */
import { cap } from "./utils.js";

const MAKERS = /^(LilyGO|Heltec|Pine64|Raspberry Pi Foundation)\s+/i;
/** "LilyGO T-Beam 1W (ESP32-S3)" becomes "T-Beam 1W" */
export const shortName = (n) => String(n || "").replace(/\s*\(.*\)\s*$/, "").replace(MAKERS, "") || String(n || "");
export const fullName = (n) => String(n || "").replace(/\s*\(.*\)\s*$/, "");

export const SOFTWARE = {
  meshcore: ["MeshCore", "Messages that hop from radio to radio", "radio-tower"],
  meshtastic: ["Meshtastic", "Group chat and location, off the grid", "message-circle"],
  launcher: ["Launcher", "Pick between programs on the board", "app-window"],
  lumari_watch: ["Lumari Watch", "Andrew’s own watch software", "code"],
  bruce: ["Bruce", "Radio and network test tools", "code"],
  ghost: ["Ghost ESP", "Radio and network test tools", "code"],
  marauder: ["Marauder", "Wi-Fi and Bluetooth test tools", "code"],
  flipper_firmware: ["Flipper, official", "For the Flipper Zero", "code"],
  unleashed: ["Unleashed", "For the Flipper Zero", "code"],
  roguemaster: ["RogueMaster", "For the Flipper Zero", "code"],
};
export const softName = (id) => SOFTWARE[id]?.[0] || cap(String(id || "").replace(/_/g, " "));

const JOBS = [
  [/repeater/i, "Repeater", "Passes messages along"],
  [/room_server/i, "Room server", "Holds messages for a group"],
  [/companion.*ble/i, "Phone companion", "Pairs with your phone by Bluetooth"],
  [/companion.*usb/i, "Computer companion", "Works over the USB cable"],
  [/companion.*wifi/i, "Wi-Fi companion", "Works over your network"],
];
/** A build "env" is the board's job. Returns [name, what it does]. */
export const job = (env) => {
  const hit = JOBS.find(([re]) => re.test(env || ""));
  return hit ? [hit[1], hit[2]] : [!env || env === "default" ? "Standard" : cap(env.replace(/[_-]+/g, " ")), "The usual version for this board"];
};

export const KINDS = { controller: "Boards", sbc: "Computers", sensor: "Sensors", accessory: "Add-ons", component: "Components" };
export const KIND_ONE = { controller: "Board", sbc: "Computer", sensor: "Sensor", accessory: "Add-on", component: "Component" };
export const KIND_ICON = { controller: "cpu", sbc: "server", sensor: "thermometer", accessory: "plug", component: "circuit-board" };
export const kindName = (k) => KINDS[k] || cap(k);

/** Errors that name old screens, or say things only a developer would, in plain words. */
export function plainError(msg) {
  const m = String(msg || "").toLowerCase();
  if (/busy|in use/.test(m)) return "Something else is using the board. Close anything else that’s talking to it, then try again.";
  if (/bootloader|could not connect|failed to connect|no serial data/.test(m)) return "The board isn’t answering.";
  if (/port not found|disconnected/.test(m)) return "The board went away. Check the cable, then try again.";
  if (/timed out/.test(m)) return "It took too long and stopped. Try again, or back up only the software.";
  if (/database not (found|available)|build_db/.test(m)) return "The parts list hasn’t been set up on this server yet.";
  if (/esptool.*not|no module named .?esptool/.test(m)) return "The installer tool is missing on this server. See Settings, This server.";
  return String(msg || "That didn’t work.");
}
export const needsWake = (msg) => /bootloader|could not connect|failed to connect|no serial data/i.test(msg || "");
export const noKey = (msg) => /api key/i.test(msg || "");
