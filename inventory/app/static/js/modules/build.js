/** Build a new copy from source. The server does the work, so leaving the page is fine. */
import { html, api, tryApi, stream, mid, when, toDate } from "./utils.js";
import { ic, btn, row, toggle, choose, back, bind, sure, values, empty } from "./ui.js";
import { lab, bus, device, plugged, stillThere } from "./state.js";
import { softName, job, shortName, plainError } from "./words.js";

const ago = (v) => { const m = Math.floor((Date.now() - toDate(v)) / 6e4); return m < 1 ? "just now" : m === 1 ? "1 minute ago" : m < 60 ? `${m} minutes ago` : mid(when(v)); };

export async function view(el, [fw, env]) {
  const [cfg, jobs] = await Promise.all([tryApi("/api/flash/build-config"), tryApi("/api/flash/build/jobs")]);
  const builds = cfg.builds || [];
  const here = plugged()?.id;
  const s = { id: builds.some((b) => b.device_id === here) ? here : builds[0]?.device_id, fw, env, minutes: 5, clean: false, verbose: false, after: false, patches: [], picked: new Set() };
  let current = (jobs.jobs || []).find((j) => j.status === "running" || j.status === "queued") || null;
  let lines = [];
  let ctl = null;

  const of = () => builds.filter((b) => b.device_id === s.id);
  const settle = async () => {
    if (!of().some((b) => b.firmware_id === s.fw)) s.fw = of()[0]?.firmware_id;
    const envs = of().find((b) => b.firmware_id === s.fw)?.envs || [];
    if (!envs.includes(s.env)) s.env = envs[0] || "";
    s.patches = s.id && s.fw ? (await tryApi(`/api/flash/patches?device_id=${encodeURIComponent(s.id)}&firmware_id=${encodeURIComponent(s.fw)}`)).patches || [] : [];
    s.picked = new Set([...s.picked].filter((p) => s.patches.some((x) => x.path === p)));
  };
  const canInstall = () => plugged() && plugged().id === s.id && !plugged().copy;

  const draw = () => {
    if (!builds.length) { el.innerHTML = html`${back("Boards", "#/boards")}${empty("hammer", "Nothing can be built here yet", "No board on this server has source code set up.")}`; return; }
    const j = current;
    const on = j && (j.status === "running" || j.status === "queued");
    const id = on ? j.device_id : s.id;
    const f = on ? j.firmware_id : s.fw;
    const envs = of().find((b) => b.firmware_id === s.fw)?.envs || [];
    const ids = [...new Set(builds.map((b) => b.device_id))];
    const title = on ? `Building ${softName(f)} for the ${device(id).name}` : j ? (j.status === "succeeded" ? (j.flashed ? `${softName(j.firmware_id)} is built and on the ${device(j.device_id).name}` : `${softName(j.firmware_id)} is built`) : "The build didn’t finish") : `Build ${softName(f)} for the ${device(id).name}`;
    const sub = on ? "You can leave this page. It keeps going on the server." : j ? (j.status === "succeeded" ? (j.flash_error ? `It’s ready, but installing it didn’t work. ${plainError(j.flash_error)}` : j.flashed ? "You can unplug the board whenever you like." : "It’s on the server, ready to install.") : lastWords(j)) : "It’s made from the source code on this server. Nothing is installed unless you say so.";
    el.innerHTML = html`${back("Install software", "#/boards/install")}<h1>${title}</h1><div class="sub">${sub}</div>
      <div class="split flip" style="--side:400px"><form class="card" data-form="none"><h2>What’s being built</h2><div style="margin-top:8px">
        ${on ? html`${row({ title: "Board", right: device(id).name })}${row({ title: "Software", right: softName(f) })}${row({ title: "Job", right: job(j.env_name)[0] })}` : html`
          <div class="li"><div class="x b">Board</div><div style="width:200px">${choose({ name: "id", label: "Board", bare: true, value: s.id, options: ids.map((d) => [d, device(d).name]) })}</div></div>
          <div class="li"><div class="x b">Software</div><div style="width:200px">${choose({ name: "fw", label: "Software", bare: true, value: s.fw, options: of().map((b) => [b.firmware_id, softName(b.firmware_id)]) })}</div></div>
          <div class="li"><div class="x b">Job</div><div style="width:200px">${choose({ name: "env", label: "Job", bare: true, value: s.env, options: envs.map((e) => [e, job(e)[0]]) })}</div></div>
          ${s.patches.length ? s.patches.map((p) => toggle({ name: "patch:" + p.path, on: s.picked.has(p.path), title: p.name.replace(/^\d+[-_]/, "").replace(/\.patch$/, "").replace(/[-_]/g, " "), sub: "One of Andrew’s changes for this board" })) : row({ title: "Extra changes", sub: "Andrew’s patches for this board", right: "None" })}
          ${toggle({ name: "clean", on: s.clean, title: "Start from scratch", sub: "Slower, fixes odd errors" })}
          ${canInstall() ? toggle({ name: "after", on: s.after, title: "Install when it’s done", sub: `The ${plugged().name} is plugged in` }) : ""}
          <div class="li"><div class="x b">Give up after</div><div style="width:200px">${choose({ name: "minutes", label: "Give up after", bare: true, value: s.minutes, options: [[5, "5 minutes"], [10, "10 minutes"], [20, "20 minutes"], [30, "30 minutes"], [60, "1 hour"]] })}</div></div>`}
      </div>${on ? "" : html`<div class="gap">${btn(j ? "Build it again" : "Start building", { kind: j?.status === "succeeded" ? "wide" : "p wide", icon: "hammer", act: "go" })}</div>`}</form>
      <div class="card"><div class="row"><span class="tile act">${ic(j && !on ? (j.status === "succeeded" ? "check" : "triangle-alert") : "hammer")}</span><div class="x"><h3>${on ? "Building now" : j ? (j.status === "succeeded" ? "Finished" : "Stopped") : "Ready to start"}</h3><div class="m s">${on ? `Started ${ago(j.created_at)}` : j ? cap1(ago(j.finished_at)) : "The first build takes the longest"}</div></div>${j?.status === "succeeded" && !j.flashed ? btn("Install it", { kind: "p", icon: "download", href: "#/boards/install/" + encodeURIComponent(j.artifact_path || "") }) : ""}</div>
        ${on ? html`<div class="bar unknown" style="margin-top:16px"><i></i></div>` : ""}
        <div class="log buildlog" tabindex="0" aria-label="Build messages">${lines.length ? lines.join("\n") : "The builder’s messages show here."}</div>
        ${!on ? html`<label class="row s m" style="min-height:44px;margin-top:8px"><input type="checkbox" role="switch" class="sw" name="verbose"${s.verbose ? html` checked` : ""}>Show every detail next time</label>` : ""}</div></div>`;
    const log = el.querySelector(".buildlog");
    log.scrollTop = log.scrollHeight;
  };
  const cap1 = (t) => t[0].toUpperCase() + t.slice(1);
  const lastWords = (j) => { const e = String(j.error || ""); return /timed out/i.test(e) ? "It ran out of time. Give it longer, then build it again." : /not found|no such file/i.test(e) ? `Something it needs isn’t on this server. ${e.slice(0, 180)}` : e ? `The builder said: ${e.slice(0, 220)}` : "Read the last few messages to see why."; };

  const follow = async () => {
    ctl = new AbortController();
    lines = [];
    draw();
    try {
      await stream(`/api/flash/build/jobs/${encodeURIComponent(current.job_id)}/stream`, { signal: ctl.signal }, (d) => {
        if (d.log != null) {
          lines.push(d.log);
          const log = el.querySelector(".buildlog");
          if (log) { const low = log.scrollHeight - log.scrollTop - log.clientHeight < 40; log.textContent = lines.join("\n"); if (low) log.scrollTop = log.scrollHeight; }
        }
        if (d.done) { current = d.job; draw(); }
      });
    } catch (e) { if (e.name !== "AbortError") throw e; }
  };

  bind(el, {
    click: { go: async () => {
      if (s.after && canInstall()) {
        const b = plugged();
        if (!(await sure({ title: `Build it, then replace what’s on the ${b.name}?`, yes: "Build and install", bad: true, body: html`When the build finishes, ${softName(s.fw)} takes the place of the software on the board, even if you’ve left this page. ${b.mac ? "Cyber Lab checks this board’s hardware ID before writing, and cancels if it was swapped." : "Don’t swap boards until it’s done."} <b class="warn">No backup is made this way.</b> To back up first, turn off “Install when it’s done” and install it yourself after.` }))) return;
      }
      const after = s.after && canInstall();
      if (after) await stillThere(plugged().port);
      const r = await api("/api/flash/build/start", { body: { device_id: s.id, firmware_id: s.fw, env_name: s.env, patch_paths: [...s.picked], clean: s.clean, verbose: s.verbose, timeout: s.minutes * 60, flash_after: !!after, port: after ? plugged().port : "", flash_device_id: s.id, expected_mac: after ? (plugged().mac || "") : "" } });
      current = r.job;
      follow().catch((e) => { current = null; draw(); console.warn(e); });
    } },
    change: {
      id: async (v) => { s.id = v; await settle(); draw(); }, fw: async (v) => { s.fw = v; await settle(); draw(); }, env: (v) => { s.env = v; },
      clean: (v) => { s.clean = v; }, after: (v) => { s.after = v; }, verbose: (v) => { s.verbose = v; }, minutes: (v) => { s.minutes = Number(v); },
    },
  });
  el.addEventListener("change", (e) => { if (e.target.name?.startsWith("patch:")) { const p = e.target.name.slice(6); if (e.target.checked) s.picked.add(p); else s.picked.delete(p); } });
  await settle();
  draw();
  if (current) follow().catch(console.warn);
  return () => ctl?.abort();
}
