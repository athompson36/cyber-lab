/** The frame: rooms, the top bar, and which screen is showing. */
import { html } from "./modules/utils.js";
import { ic, bind, toast, wait, empty, btn } from "./modules/ui.js";
import { lab, bus, plugged, startLooking, names, looked } from "./modules/state.js";
import { work, percent } from "./modules/work.js";
import { openAsk } from "./modules/ask.js";
import * as boards from "./modules/boards.js";
import * as install from "./modules/install.js";
import * as backups from "./modules/backups.js";
import * as build from "./modules/build.js";
import * as region from "./modules/region.js";
import * as watch from "./modules/watch.js";
import * as addBoard from "./modules/add_board.js";
import * as parts from "./modules/parts.js";
import * as projects from "./modules/projects.js";
import * as bench from "./modules/bench.js";
import * as classroom from "./modules/classroom.js";
import * as settings from "./modules/settings.js";

const ROOMS = [
  ["boards", "Boards", "cpu"], ["bench", "Bench", "camera"], ["parts", "Parts", "package"],
  ["projects", "Projects", "pencil-ruler"], ["class", "Class", "graduation-cap"],
];
const SCREENS = {
  "boards": boards.home, "boards/install": install.view, "boards/wake": boards.wake, "boards/working": boards.working,
  "boards/backups": backups.view, "boards/build": build.view, "boards/region": region.view, "boards/watch": watch.view,
  "boards/add": addBoard.view, "bench": bench.view, "parts": parts.view, "projects": projects.view, "class": classroom.view,
  "settings": settings.view, "more": more,
};

function more(el) {
  el.innerHTML = html`<h1>More</h1><div class="card list" style="margin-top:18px">
    <a class="li" href="#/class"><span class="tile">${ic("graduation-cap")}</span><span class="x b">Class</span>${ic("chevron-right", 18, "m")}</a>
    <a class="li" href="#/settings"><span class="tile">${ic("settings")}</span><span class="x b">Settings</span>${ic("chevron-right", 18, "m")}</a></div>`;
}

/** Screens about the plugged-in board wait until Cyber Lab knows which one it is. */
const NEEDS_BOARD = [install.view, boards.wake, backups.view, build.view, region.view, watch.view];

const main = document.getElementById("main");
let leave = null;
let turn = 0;

async function show() {
  const path = (location.hash.replace(/^#\/?/, "") || "boards").split("/").map(decodeURIComponent);
  const two = path.slice(0, 2).join("/");
  const screen = SCREENS[two] || SCREENS[path[0]] || boards.home;
  const rest = SCREENS[two] ? path.slice(2) : path.slice(1);
  try { leave?.(); } catch (e) { console.warn(e); }
  leave = null;
  document.querySelectorAll("dialog").forEach((d) => d.close());
  const mine = ++turn;
  const el = document.createElement("div");
  el.className = "view";
  el.innerHTML = wait("One moment");
  main.replaceChildren(el);
  main.scrollTop = 0;
  const room = path[0];
  document.querySelectorAll(".rail a").forEach((a) => {
    const on = a.dataset.room === room || (a.dataset.room === "more" && ["class", "settings"].includes(room));
    if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  try {
    await names;
    if (NEEDS_BOARD.includes(screen) && !lab.ready) { el.innerHTML = wait("Looking at the board"); await looked; }
    if (mine !== turn) return;
    const done = await screen(el, rest);
    if (mine !== turn) { done?.(); return; }
    leave = done || null;
  } catch (e) {
    console.warn(e);
    if (mine === turn) el.innerHTML = empty("triangle-alert", "This page didn’t load", e.message, btn("Try again", { icon: "refresh-cw", attrs: 'onclick="location.reload()"' }));
  }
  if (mine === turn) document.title = (el.querySelector("h1")?.textContent || "Cyber Lab") + " · Cyber Lab";
}

const plugEl = document.getElementById("plug");
const workEl = document.getElementById("working");
function drawTop() {
  const b = plugged();
  const n = lab.ports.length;
  plugEl.className = "plug " + (b ? "" : n && !lab.looking ? "ask" : "off");
  plugEl.innerHTML = html`<i class="dot"></i><span>${lab.looking ? "Looking at the board" : b ? `${b.name} plugged in` : n ? "Which board is this?" : "No board plugged in"}</span>`;
  const j = work.job;
  workEl.hidden = !j;
  if (j) {
    const p = percent();
    workEl.style.color = j.over ? (j.error ? "var(--warn)" : "var(--ok)") : "";
    workEl.innerHTML = html`${ic(j.over ? (j.error ? "triangle-alert" : "check") : "refresh-cw", 17)}<span>${j.over ? (j.error ? "It stopped" : "Done") : `${j.step?.doing || "Working"}${p == null ? "" : `, ${p}%`}`}</span>`;
  }
}

document.getElementById("rail").innerHTML = html`${ROOMS.map(([id, name, icon]) => html`<a href="#/${id}" data-room="${id}"${id === "class" ? html` class="wide"` : ""}>${ic(icon, 23)}${name}</a>`)}
  <div class="sp"></div><a href="#/settings" data-room="settings" class="wide">${ic("settings", 23)}Settings</a><a href="#/more" data-room="more" class="more">${ic("ellipsis", 23)}More</a>`;
document.getElementById("find").innerHTML = html`${ic("search")}<span>Find or ask anything</span>${ic("mic", 18, "mic")}`;
bind(document.querySelector(".top"), { click: { find: () => openAsk(), plug: () => boards.chooseBoard() } });
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !e.ctrlKey && !e.metaKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) && !document.querySelector("dialog[open]")) { e.preventDefault(); openAsk(); }
});

let finished = null;
bus.addEventListener("board", drawTop);
bus.addEventListener("work", () => {
  drawTop();
  const j = work.job;
  if (j?.over && finished !== j) {
    finished = j;
    if (!location.hash.startsWith("#/boards/working")) toast(j.error ? `${j.title} stopped. ${j.error}` : j.done, j.error ? "oops" : "good");
  }
});
window.addEventListener("hashchange", show);
drawTop();
startLooking();
show();
