/** Settings: one page for each thing, in plain words. */
import { html, api, tryApi, when, day, mid, safeUrl, enc, count, cap, getApiToken, setApiToken } from "./utils.js";
import { ic, btn, row, bind, open, sure, field, choose, toggle, toast, empty, values } from "./ui.js";
import { cameraForm } from "./bench.js";
import { openAsk } from "./ask.js";
import { happened } from "./boards.js";
import { device } from "./state.js";
import { softName, shortName } from "./words.js";

const PAGES = [["assistant", "The assistant"], ["voice", "Voice"], ["camera", "Bench camera"], ["server", "This server"], ["updates", "Updates"], ["class", "Class"]];

export async function view(el, [page]) {
  if (!PAGES.some(([p]) => p === page)) page = "assistant";
  el.innerHTML = html`<div class="set"><nav aria-label="Settings">${PAGES.map(([p, n]) => html`<a href="#/settings/${p}"${p === page ? html` aria-current="page"` : ""}>${n}</a>`)}</nav><div class="page"></div></div>`;
  const here = el.querySelector("[aria-current]");
  here.parentNode.scrollLeft = here.offsetLeft - 16; // on a phone the pages are a sideways strip
  await pages[page](el.querySelector(".page"));
}
const line = (icon, title, sub, right) => html`<div class="li tight"><span class="tile">${ic(icon)}</span><div class="x" style="min-width:180px"><div class="b">${title}</div><div class="m s">${sub}</div></div>${right}</div>`;

const pages = {
  async assistant(el) {
    let s = await api("/api/settings/ai");
    let st = await tryApi("/api/settings/ai/status", null);
    let changing = !s.api_key_set;
    const draw = () => {
      el.innerHTML = html`<div style="max-width:760px"><h1>${!s.api_key_set ? "The assistant needs a key" : st?.connected ? "The assistant is working" : "The assistant isn’t answering"}</h1><div class="sub">${!s.api_key_set || st?.connected ? "It answers questions, plans projects and reads datasheets." : "Its key or web address may be wrong. Change them below, then test it."}</div>${s.api_key_set && st && !st.connected && st.message ? html`<div class="m s" style="margin-top:8px">It said: ${st.message}</div>` : ""}
        <form data-form="ai"><div class="card list" style="margin-top:22px">
          ${changing ? line("key-round", "Key", s.api_key_set ? "Type the new one" : "From platform.openai.com, or your own service", html`<input class="in" type="password" name="api_key" placeholder="Paste it here" aria-label="Key" autocomplete="off">`) : line("key-round", "Key", "Saved. It’s never shown again", html`${btn("Change", { act: "change" })}${btn("Remove", { act: "remove" })}`)}
          ${line("sparkles", "Model", "Which one answers you", html`<input class="in" name="model" value="${s.model || "gpt-4o-mini"}" aria-label="Model" autocomplete="off" style="width:230px">`)}
          ${line("link", "Use a different service", "Any that works like OpenAI. Leave empty if you’re not sure", html`<input class="in" name="base_url" value="${s.base_url || ""}" placeholder="Web address" aria-label="Web address" autocomplete="off" style="width:230px">`)}</div>
        <div class="row" style="margin-top:18px"><button type="submit" class="btn p">Save</button>${s.api_key_set ? btn("Test it", { act: "test" }) : ""}</div></form><div class="m s" style="margin-top:20px">Without a key, everything else still works.</div></div>`;
    };
    const test = async () => { st = await tryApi("/api/settings/ai/status", null); draw(); };
    bind(el, {
      click: {
        change: () => { changing = true; draw(); el.querySelector("[name=api_key]").focus(); },
        remove: async () => { if (!(await sure({ title: "Remove the key?", body: "The assistant stops answering until you add one again.", yes: "Remove it", bad: true }))) return; s = await api("/api/settings/ai", { body: { api_key: "" } }); changing = true; await test(); },
        test: async () => { await test(); toast(st?.connected ? "It’s working." : "It didn’t answer.", st?.connected ? "good" : "oops"); },
      },
      submit: { ai: async (v) => {
        if (v.base_url !== (s.base_url || "") && s.api_key_set && !v.api_key) { changing = true; s = { ...s, base_url: s.base_url }; const keep = v; draw(); el.querySelector("[name=base_url]").value = keep.base_url; el.querySelector("[name=model]").value = keep.model; throw new Error("To change the web address, type the key again too."); }
        s = await api("/api/settings/ai", { body: { model: v.model, base_url: v.base_url, ...(v.api_key && { api_key: v.api_key }) } });
        changing = !s.api_key_set;
        await test();
        toast("Saved.");
      } },
    });
    draw();
  },

  async voice(el) {
    const c = (await api("/api/voice/config")).config;
    const h = (await tryApi("/api/voice/history?limit=5")).history || [];
    const word = c.wake_word[0].toUpperCase() + c.wake_word.slice(1);
    el.innerHTML = html`<div style="max-width:760px"><h1>Say “${word},” then what you need</h1><div class="sub">Works on the Bench, by voice or typed.</div>
      <form data-form="v"><div class="card list" style="margin-top:22px">
        ${line("mic", "Wake word", "What you say first", html`<input class="in" name="wake_word" value="${c.wake_word}" maxlength="32" aria-label="Wake word" autocomplete="off" style="width:230px">`)}
        ${line("message-circle", "How you talk to it", "", html`<div style="width:230px">${choose({ name: "mode", label: "How you talk to it", bare: true, value: c.mode, options: [["hybrid", "Voice or typing"], ["voice", "Voice only"], ["text", "Typing only"]] })}</div>`)}
        ${toggle({ name: "tts_enabled", on: c.tts_enabled, title: "Answer out loud", sub: "Turn off to read the answers instead" })}
        ${line("sliders-horizontal", "Hearing", "Bigger ones hear better and take longer", html`<div style="width:230px">${choose({ name: "stt_model", label: "Hearing", bare: true, value: c.stt_model, options: [...new Map([["tiny.en", "Quickest"], ["base.en", "Balanced"], ["small.en", "Careful"], ["medium.en", "Most careful"], [c.stt_model, { "tiny.en": "Quickest", "base.en": "Balanced", "small.en": "Careful", "medium.en": "Most careful" }[c.stt_model] || c.stt_model]])] })}</div>`)}
        ${line("mic", "Its voice", "The name of a Piper voice", html`<input class="in" name="tts_voice" value="${c.tts_voice}" aria-label="Its voice" autocomplete="off" style="width:230px">`)}</div>
      <div style="margin-top:18px"><button type="submit" class="btn p">Save</button></div></form>
      ${h.length ? html`<div class="lab">Last things it heard</div><div class="card list">${h.map((x) => row({ title: x.transcript || x.command || x.raw || "", sub: x.spoken_reply || x.reply || "" }))}</div>` : ""}</div>`;
    bind(el, { submit: { v: async (v) => { await api("/api/voice/config", { body: v }); toast("Saved."); } } });
  },

  async camera(el) {
    el.innerHTML = html`<div style="max-width:760px"><h1>Bench camera</h1><div class="sub">The camera that looks down at your desk.</div><div class="card list cs" style="margin-top:22px"></div><div style="margin-top:18px">${btn("See the picture", { icon: "camera", href: "#/bench" })}</div></div>`;
    await cameraForm(el.querySelector(".cs"));
  },

  async server(el) {
    const NAMES = [[/mcp/i, "Link to coding tools", "plug-zap"], [/voice/i, "Voice", "mic"], [/platformio/i, "Software builder", "hammer"], [/redis/i, "Message relay", "server"], [/web|inventory/i, "Cyber Lab", "app-window"]];
    const nameOf = (c) => NAMES.find(([re]) => re.test(c.name)) || [0, c.name, "box"];
    const state = (c) => { const t = String(c.status || ""); const on = c.state === "running"; const ago = t.replace(/^Up\s+/, "").replace(/^Exited \(\d+\)\s+/, "").replace(/About an? /i, "1 ").replace(/\s*\(.*\)$/, ""); return on ? `Running for ${ago}` : /^Exited/.test(t) ? `Stopped ${ago}` : "Not started"; };
    let d;
    const load = async () => {
      const [docker, cont, tools, health, paths, hist, up, reg, fleet, auth] = await Promise.all([tryApi("/api/docker/status"), tryApi("/api/docker/containers"), tryApi("/api/docker/tools"), tryApi("/api/debug/tools/health"), tryApi("/api/settings/paths/status"), tryApi("/api/fleet/flash-history?limit=200"), tryApi("/api/ota/upstream-status?offline=1"), tryApi("/api/registry/validate", null), tryApi("/api/fleet/status", null), tryApi("/api/auth/status", { token_required: false, authenticated: true })]);
      d = { docker, cont: cont.containers || [], tools: tools.tools || [], health: health.checks || [], paths: paths.paths || {}, hist: hist.history || [], up, reg, fleet, auth, tips: health.suggestions || [] };
    };
    const HEALTH = { esptool: ["Installer tool", "Puts software on boards"], serial_ports: ["USB", "Finding plugged-in boards"], chip_detect: ["Board check", "Asking a board what it is"], database: ["Parts list", ""] };
    const draw = () => {
      const off = d.cont.filter((c) => c.state !== "running");
      const bad = d.health.filter((h) => !h.ok && !["serial_ports", "chip_detect"].includes(h.name));
      const kits = d.tools.filter((t) => t.type === "docker" && /build|SDR|rust/i.test(t.name));
      const KIT = { "platformio-lab": ["PlatformIO", "Meshtastic, MeshCore, Arduino"], "esp-idf-lab": ["ESP-IDF", "Watches and custom software"], "rust-embedded-lab": ["Rust", "PineTime and other small boards"], "rf-lab": ["Radio tools", "Looking at radio signals"] };
      const P = Object.entries(d.paths);
      const found = P.filter(([, p]) => p.exists).length;
      const regOk = d.reg && (d.reg.ok ?? d.reg.valid ?? !(d.reg.errors || []).length);
      const recordsOk = regOk && d.fleet?.db_ok !== false;
      const notes = (d.reg?.errors || []).length + (d.reg?.warnings || []).length;
      const found_ = (h) => (h.name === "serial_ports" ? String(h.message || "").replace(/ port\(s\) found/, " plugged in") : h.name === "database" ? "" : h.message || "");
      const patches = (d.up.submodules || []).flatMap((s) => s.patches || []);
      el.innerHTML = html`<div class="head"><div class="x"><h1>${bad.length ? `${count(bad.length, "thing")} here ${bad.length === 1 ? "needs" : "need"} a look` : !d.docker.docker_available ? "Cyber Lab is running, without Docker" : off.length === 1 ? `${nameOf(off[0])[1]} is off. The rest is running` : off.length ? `${off.length} pieces are off` : "Everything is running"}</h1><div class="sub">These are the pieces that make Cyber Lab work.</div></div>${btn("Check again", { icon: "refresh-cw", act: "again" })}</div>
        <div class="split" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:22px"><div><div class="lab">Running on this server</div><div class="card list">${!d.docker.docker_available ? html`<div class="li"><span class="tile">${ic("server")}</span><div class="x"><div class="b">Docker isn’t reachable</div><div class="m s">Cyber Lab uses it to run its other pieces and to build software.</div></div></div>` : d.cont.length ? d.cont.map((c) => { const n = nameOf(c); const on = c.state === "running"; const self = n[1] === "Cyber Lab"; return line(n[2], n[1], html`<span class="${on ? "" : "warn"}">${state(c)}</span>`, on ? html`${btn("Restart", { act: "docker", arg: `${c.id}|restart|${n[1]}` })}${self ? "" : btn("Stop", { act: "docker", arg: `${c.id}|stop|${n[1]}` })}` : btn("Start", { kind: "p", act: "docker", arg: `${c.id}|start|${n[1]}` })); }) : html`<div class="li m">Nothing from Cyber Lab is set up in Docker.</div>`}</div>
          <div class="lab">Kits for building software</div><div class="card list">${kits.map((t) => line("hammer", KIT[t.id]?.[0] || t.name, KIT[t.id]?.[1] || t.description, t.available ? html`<span class="ok b s">Ready</span>` : btn("Set up", { act: "kit", arg: t.id })))}</div></div>
        <div>${bad.length && d.tips.length ? html`<div class="card note" style="margin-bottom:22px">${ic("triangle-alert")}<div class="x"><div class="b">What to try</div><ul class="m s" style="margin:4px 0 12px;padding-left:18px">${d.tips.map((t) => html`<li>${t}</li>`)}</ul>${btn("Ask how to fix it", { icon: "message-circle", act: "ask" })}</div></div>` : ""}<div class="lab">Health</div><div class="card list">${d.health.map((h) => row({ title: HEALTH[h.name]?.[0] || h.name, sub: h.ok ? found_(h) : h.name === "serial_ports" || h.name === "chip_detect" ? "" : h.message, right: h.ok ? html`<span class="ok b s">Good</span>` : ["serial_ports", "chip_detect"].includes(h.name) ? html`<span class="m b s">No board</span>` : html`<span class="warn b s">Needs a look</span>` }))}${row({ title: "Docker", sub: d.docker.docker_available ? [d.docker.docker_message && `Version ${d.docker.docker_message}`, d.docker.images?.length && count(d.docker.images.length, "image")].filter(Boolean).join(", ") : d.docker.docker_message || "", right: d.docker.docker_available ? html`<span class="ok b s">Good</span>` : html`<span class="m b s">Not reachable</span>`, act: "docks" })}${row({ title: "Board records", act: "records", sub: d.fleet?.db_ok === false ? "Its storage isn’t working" : notes ? count(notes, "thing") + " to read" : "", right: d.reg ? (recordsOk ? html`<span class="ok b s">Good</span>` : html`<span class="warn b s">Needs a look</span>`) : html`<span class="m b s">Unknown</span>` })}</div>
          <div class="lab">For Andrew</div><div class="card list">${row({ icon: "key-round", title: "Server access key", sub: d.auth?.token_required ? (d.auth.authenticated ? "Required and working in this browser" : "Required — enter CYBER_LAB_API_TOKEN to unlock buttons") : getApiToken() ? "Saved in this browser (not required right now)" : "Not turned on (set CYBER_LAB_API_TOKEN to lock changes)", right: d.auth?.token_required ? (d.auth.authenticated ? html`<span class="ok b s">Unlocked</span>` : html`<span class="warn b s">Locked</span>`) : null, act: "accesskey" })}${row({ icon: "folder", title: "Where things are kept", sub: P.some(([, p]) => p.path) ? `${found} of ${P.filter(([, p]) => p.path).length} found` : "Not set", act: "paths" })}${row({ icon: "list", title: "Everything installed, ever", sub: count(d.hist.length, "record"), act: "history" })}${row({ icon: "git-branch", title: "Source code and patches", sub: patches.length ? (d.up.all_patches_compatible ? "Every patch still fits" : "Some patches don’t fit") : "What’s changed upstream", act: "source" })}${row({ icon: "cpu", title: "Board checks", sub: "What each check found", act: "checks" })}${row({ icon: "code", title: "Commands", sub: "To run or build each piece by hand", act: "commands" })}</div></div></div>`;
    };
    const top = (t) => html`<div class="row"><h2 class="x">${t}</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>`;
    const card = (rows) => html`<div class="card raise list">${rows}</div>`;
    bind(el, { click: {
      again: async () => { await load(); draw(); toast("Checked."); },
      accesskey: () => {
        const dl = open(html`<form data-form="ak"><h2>Server access key</h2><div class="m" style="margin:8px 0 16px">Stored only in this browser and sent with changes when CYBER_LAB_API_TOKEN is set on the server.</div>${field({ name: "token", label: "Access key", type: "password", value: getApiToken(), place: "Leave empty to clear" })}<div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save</button></div></form>`, { on: { submit: { ak: async (v) => { setApiToken(v.token); dl.close(); await load(); draw(); toast(v.token ? (d.auth?.token_required && !d.auth?.authenticated ? "Saved, but the server didn’t accept that key." : "Access key saved.") : "Access key cleared.", d.auth?.token_required && !d.auth?.authenticated ? "oops" : "good"); } } } });
      },
      ask: () => openAsk({ say: "What’s wrong with my setup, and how do I fix it?" }),
      docks: () => open(html`${top("Docker")}<div class="m" style="margin:6px 0 4px">${d.docker.docker_available ? `Version ${d.docker.docker_message}.` : `Cyber Lab can’t reach it. ${d.docker.docker_message || ""}`}</div>${d.docker.docker_available ? "" : html`<div class="m s" style="margin-top:8px">If Cyber Lab itself runs in a container, start it with <span class="num">-v /var/run/docker.sock:/var/run/docker.sock</span> so it can see the rest.</div>`}${d.cont.length ? html`<div class="lab">Pieces</div>${card(d.cont.map((c) => row({ title: c.name, sub: `From ${c.image}`, right: state(c) })))}` : ""}${d.docker.images?.length ? html`<div class="lab">Images on this server</div>${card(d.docker.images.map((i) => row({ title: i })))}` : ""}`, { cls: "big", label: "Docker" }),
      records: () => {
        const f = d.fleet || {};
        const c = f.counts || {};
        const g = d.reg?.summary || {};
        const NAME = { devices: "Boards seen", firmware: "Software", flash_history: "Installs and backups", hardware_snapshots: "Board checks", map_builds: "Map builds", rf_presets: "Radio rules", registry_devices: "Boards on file", device_dirs: "Boards with notes", registry_firmware: "Software on file" };
        const list = (o) => Object.entries(o).map(([k, v]) => row({ title: NAME[k] || cap(k.replace(/_/g, " ")), right: html`<span class="num b">${v}</span>` }));
        const said = [...(d.reg?.errors || []).map((x) => ["Wrong", x, "warn"]), ...(d.reg?.warnings || []).map((x) => ["Worth a look", x, "m"])];
        open(html`${top("Board records")}${said.length ? html`<div class="lab">To read</div>${card(said.map(([w, x, k]) => row({ title: x, right: html`<span class="${k} b s">${w}</span>` })))}` : ""}<div class="lab">Where they’re kept</div>${card([row({ title: "Storage", sub: f.db_error || "", right: html`${f.backend === "sqlite" ? "SQLite, on this server" : cap(f.backend || "Unknown")}${f.db_ok === false ? html` <span class="warn b s">Not working</span>` : ""}` }), row({ title: "Message relay", sub: f.redis?.configured && !f.redis?.connected ? f.redis.message : "Redis. Cyber Lab works without it", right: f.redis?.connected ? "Connected" : f.redis?.configured ? html`<span class="warn b s">Not answering</span>` : "Not set up" })])}<div class="lab">What’s saved</div>${card(list(c))}<div class="lab">What’s on file</div>${card(list(g))}`, { cls: "big", label: "Board records" });
      },
      commands: () => open(html`${top("Commands")}<div class="m" style="margin-top:6px">Run these from Cyber Lab’s folder. Put that folder’s path in place of REPO, and the board’s job in place of ENV.</div>${d.tools.map((t) => html`<div class="lab">${t.name}</div><div class="m s" style="margin:-4px 0 8px">${t.description}</div>${t.command ? html`<div class="card log">${t.command}</div>` : ""}${t.build ? html`<div class="m s" style="margin:8px 0 6px">To build it</div><div class="card log">${t.build}</div>` : ""}`)}`, { cls: "big", label: "Commands" }),
      docker: async (a) => {
        const [id, action, name] = a.split("|");
        if (action !== "start" && !(await sure({ title: `${action === "stop" ? "Stop" : "Restart"} ${name}?`, body: name === "Cyber Lab" ? "This page stops working for a moment. Don’t do this while something is being installed or built." : action === "stop" ? "It stays off until you start it again." : "It’s off for a moment.", yes: action === "stop" ? "Stop it" : "Restart it" }))) return;
        await api(`/api/docker/containers/${enc(id)}/${action}`, { method: "POST" });
        await load();
        draw();
        toast(`${name} ${{ start: "started", stop: "stopped", restart: "restarted" }[action]}.`);
      },
      kit: (id) => { const t = d.tools.find((x) => x.id === id); open(html`<h2>Set up ${t.name.split(" /")[0]}</h2><div class="m" style="margin:8px 0 14px">Run this once on the server, from Cyber Lab’s folder.</div><div class="card log" style="background:var(--bg)">${t.build || t.command}</div><div class="foot">${btn("Close", { act: "close", kind: "p" })}</div>`); },
      paths: async () => {
        const p = await api("/api/settings/paths");
        const mark = (k) => (d.paths[k]?.path ? (d.paths[k].exists ? "Found." : "Not found on this server.") : "");
        const dl = open(html`<form data-form="p"><h2>Where things are kept</h2><div class="col" style="gap:16px;margin-top:18px">${[["frontend_path", "Screens"], ["backend_path", "Server"], ["database_path", "Parts list"], ["mcp_server_path", "Link to coding tools"], ["docker_container", "Docker name"]].map(([k, n]) => field({ name: k, label: n, value: p[k] || "", hint: mark(k) }))}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save</button></div></form>`, { cls: "big", on: { submit: { p: async (v) => { await api("/api/settings/paths", { body: v }); dl.close(); await load(); draw(); toast("Saved."); } } } });
      },
      history: () => open(html`<div class="row"><h2 class="x">Everything installed, ever</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin-top:10px">${d.hist.length ? d.hist.map((h) => { const x = happened(h); return row({ icon: x.icon, title: x.title, sub: [when(h.created_at), x.sub, /build_and_flash/.test(h.flash_method || "") && "right after building", h.port, !h.success && h.message].filter(Boolean).join(", ") }); }) : empty("list", "Nothing yet", "Everything you install or back up is kept here.")}</div>`, { cls: "big" }),
      source: () => open(html`<div class="row"><h2 class="x">Source code and patches</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div>${(d.up.submodules || []).map((s) => html`<div class="lab">${s.name}</div><div class="card raise list">${row({ title: "Version here", right: s.submodule_present === false ? "Not downloaded" : s.local_describe || (s.local_commit || "").slice(0, 10) || "Unknown" })}${row({ title: "Changed by hand", right: s.submodule_present === false ? "Unknown" : s.clean ? "No" : "Yes" })}${s.local_commit && s.local_describe ? row({ title: "Commit", right: html`<span class="num">${s.local_commit.slice(0, 10)}</span>` }) : ""}${(s.patches || []).map((p) => row({ title: String(p.file || "").split("/").pop().replace(/\.patch$/, "").replace(/[-_]/g, " "), sub: p.error || "", right: p.already_applied ? html`<span class="ok b s">Already in</span>` : p.compatible ? html`<span class="ok b s">Fits</span>` : html`<span class="warn b s">Doesn’t fit</span>` }))}</div>`)}${(d.up.submodules || []).length ? "" : html`<div class="m" style="margin-top:14px">No source code is set up here.</div>`}${(d.up.meshcore_roadmap || []).length ? html`<div class="lab">Coming to MeshCore, being watched</div>${card(d.up.meshcore_roadmap.map((x) => row({ title: x.feature, sub: x.area, right: html`<span class="m s">${x.id}</span>` })))}` : ""}`, { cls: "big" }),
      checks: async () => { const l = (await tryApi("/api/fleet/snapshots?limit=20")).snapshots || []; open(html`<div class="row"><h2 class="x">Board checks</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin-top:10px">${l.length ? l.map((s) => row({ icon: "cpu", title: shortName(device(s.device_id)?.name || s.device_id || "Unknown board"), sub: [when(s.created_at || s.captured_at), s.mcu_version, s.bootloader_version && `${s.bootloader_version} memory`, s.serial_or_uid].filter(Boolean).join(", ") })) : empty("cpu", "No checks yet", "Open a board, choose Watch it run, then Check the board again.")}</div>`, { cls: "big" }); },
    } });
    await load();
    draw();
  },

  async updates(el) {
    const [u, c] = await Promise.all([tryApi("/api/updates"), tryApi("/api/ota/channels")]);
    const list = u.updates || [];
    const ok = list.filter((x) => x.tag && !x.error);
    el.innerHTML = html`<div style="max-width:860px"><h1>${ok.length ? "The newest versions" : "Couldn’t look for updates"}</h1><div class="sub">${ok.length ? "Straight from each maker’s page. To put one on a board, go to Install software." : "This needs the internet. Try again in a minute."}</div>
      <div class="card list" style="margin-top:22px">${list.map((x) => { const link = safeUrl(x.url); const body = { icon: "radio-tower", title: x.name, sub: x.error ? "Couldn’t check this one" : [x.tag, x.published && `came out ${mid(day(x.published))}`].filter(Boolean).join(", ") }; return row(link && !x.error ? { ...body, href: link, blank: true } : body); })}</div>
      <div class="lab">Ready to send to boards over the air</div><div class="card list">${[["stable", "Stable", "For everyone"], ["beta", "Beta", "For testing first"]].map(([k, n, s]) => { const l = Object.entries(c.channels?.[k] || {}); return l.length ? l.map(([key, x]) => { const [dev, fw] = key.split("/"); return row({ icon: "send", title: `${softName(fw)} ${x.version} for the ${shortName(device(dev)?.name || dev)}`, sub: `${n}. File check ${String(x.sha256 || "").slice(0, 12)}` }); }) : row({ icon: "send", title: n, sub: s, right: html`<span class="m s">Nothing yet</span>` }); })}</div>
      <div style="margin-top:18px">${btn("Check again", { icon: "refresh-cw", act: "again" })}</div></div>`;
    if (!el._b) { el._b = true; bind(el, { click: { again: () => pages.updates(el) } }); }
  },

  async class(el) {
    const { providers = [] } = await api("/api/edu/gradebooks");
    el.innerHTML = html`<div style="max-width:760px"><h1>Your gradebook</h1><div class="sub">Cyber Lab can mark grades ready for these. It can’t post to them by itself yet.</div><div class="card list" style="margin-top:22px">${providers.map((p) => line("graduation-cap", p.name, p.token_set ? "Key saved" : "Not connected", btn(p.token_set ? "Change" : "Connect", { act: "set", arg: p.id })))}</div></div>`;
    if (el._b) return;
    el._b = true;
    bind(el, { click: { set: async (id) => {
      const p = ((await api("/api/edu/gradebooks")).providers || []).find((x) => x.id === id);
      const d = open(html`<form data-form="g"><h2>${p.name}</h2><div class="col" style="gap:16px;margin-top:18px">${field({ name: "course_id", label: "Course number", value: p.course_id })}${field({ name: "api_token", label: "Key", type: "password", place: p.token_set ? "Saved. Type a new one to change it" : "Your school gives you this" })}${field({ name: "base_url", label: "Web address", value: p.base_url })}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save</button></div></form>`, { on: { submit: { g: async (v) => { await api(`/api/edu/gradebooks/${enc(id)}/config`, { body: { base_url: v.base_url, course_id: v.course_id, ...(v.api_token && { api_token: v.api_token }) } }); d.close(); await pages.class(el); toast("Saved."); } } } });
    } } });
  },
};
