/** Bench: the camera over the desk, one step at a time, and what it can see. */
import { html, api, tryApi, listen, canListen, enc } from "./utils.js";
import { ic, btn, row, bind, open, choose, toggle, toast, sure, empty } from "./ui.js";
import { noKey } from "./words.js";
import { openPart } from "./parts.js";

const see = (c) => String(c || "Something").replace(/^./, (x) => x.toUpperCase()).replace(/_/g, " ");

export async function view(el) {
  let [set, procs, mods, volume] = await Promise.all([tryApi("/api/workspace/settings"), tryApi("/api/workspace/procedures"), tryApi("/api/workspace/models"), tryApi("/api/voice/config")]);
  let s = set.settings || {};
  let seen = [];
  let talk = [];
  let overlay = false;
  let gone = false;
  let tries = 0;
  const now = () => (procs.procedures || []).find((p) => p.id === procs.active_id && p.steps?.length) || null;
  const at = (p) => Math.min(p.current_index || 0, p.steps.length - 1);
  const over = (p) => p.steps.every((_, i) => (p.completed_steps || []).includes(i));

  const draw = () => {
    el.innerHTML = html`<div class="head"><div class="x"><h1></h1><div class="sub"></div></div>${btn("Show on the desk", { icon: "projector", act: "desk" })}${btn(ic("settings-2"), { kind: "sq", act: "set", title: "Camera settings" })}</div>
      <div class="split onbench" style="--side:390px;gap:24px"><div><div class="cam"><img alt="The bench, live"><div class="spots"></div><div class="live" hidden><i class="dot"></i>Live</div><div class="msg"></div></div>
        <form class="say" data-form="say" style="margin-top:14px;background:var(--panel)"><input name="q" placeholder="“Computer, what’s on the bench?”" autocomplete="off" aria-label="Ask or tell the bench">${canListen ? btn(ic("mic", 22), { act: "mic", title: "Talk" }) : ""}<button type="submit" class="btn p" title="Send" aria-label="Send">${ic("arrow-up", 19)}</button></form><div class="col talk" style="margin-top:14px" aria-live="polite"></div></div>
      <div class="col" style="gap:16px"><div class="card steps"></div><div class="card seen" style="padding:16px 20px"></div></div></div>`;
    title();
    steps();
    things();
    chat();
    play();
  };
  const title = () => {
    const p = now();
    el.querySelector("h1").textContent = p ? (over(p) ? "All done" : p.steps[at(p)].text) : "What’s on the bench";
    el.querySelector(".sub").textContent = p ? (over(p) ? p.title : `Step ${at(p) + 1} of ${p.steps.length}. ${p.title}.`) : "Point the camera at your desk. Click a part to see what it is.";
  };
  const steps = () => {
    const p = now();
    el.querySelector(".steps").innerHTML = p ? html`<div class="row" style="margin-bottom:6px"><h3 class="x">${p.title}</h3><button type="button" class="link" data-do="change">Change</button></div>
      ${p.steps.map((x, i) => { const done = (p.completed_steps || []).includes(i) && (i !== at(p) || over(p)); return html`<div class="li step ${done ? "done" : i === at(p) ? "now" : ""}"${i === at(p) ? html` aria-current="step"` : ""}><span class="stepn">${done ? ic("check", 17) : i + 1}</span><span class="x">${x.text}</span></div>`; })}
      <div class="row go" style="margin-top:14px">${btn("Back", { act: "step", arg: -1, off: at(p) === 0 })}${over(p) ? btn("Start it over", { kind: "p x", act: "finish" }) : btn(at(p) === p.steps.length - 1 ? "Done, that’s the last one" : "Done, next step", { kind: "p x", act: "step", arg: 1 })}</div>`
      : html`<h3>Do something step by step</h3><div class="m s" style="margin:5px 0 14px">Ask below for help with a job, such as “Help me flash the T-Beam.” The steps show here.</div>${(procs.procedures || []).length ? btn("Pick a saved job", { kind: "wide", icon: "list-checks", act: "change" }) : btn("Write the steps myself", { kind: "wide", icon: "pencil", act: "write" })}`;
  };
  const things = () => {
    el.querySelector(".seen").innerHTML = html`<div class="lab" style="margin:0">On the bench</div>${seen.length ? seen.map((d, i) => { const m = d.inventory_matches?.[0]; return row({ icon: m ? "cpu" : "scan", title: m?.name || see(d.class), sub: m ? [m.quantity != null && `${m.quantity} in the lab`, m.location].filter(Boolean).join(", ") : "Not in your parts", act: "spot", arg: i }); }) : html`<div class="li m s">Nothing picked out yet.</div>`}`;
  };
  const chat = () => { el.querySelector(".talk").innerHTML = html`${talk.map((t) => html`<div class="bub ${t.me ? "me" : ""} ${t.err ? "err" : ""}">${t.text}</div>`)}`; const t = el.querySelector(".talk"); t.scrollTop = t.scrollHeight; };
  /** Boxes sit on the picture itself, which may be narrower than its frame. */
  const spots = () => {
    const img = el.querySelector(".cam img");
    const box = el.querySelector(".spots");
    if (!img?.naturalWidth) { box.innerHTML = ""; return; }
    const W = img.clientWidth, H = img.clientHeight, k = Math.min(W / img.naturalWidth, H / img.naturalHeight);
    const w = img.naturalWidth * k, h = img.naturalHeight * k, x0 = (W - w) / 2, y0 = (H - h) / 2;
    box.innerHTML = html`${seen.map((d, i) => { if (d.bbox_norm?.length !== 4) return ""; const [a, b, c, e] = d.bbox_norm; const top = y0 + b * h; return html`<button type="button" class="spot ${top < 46 ? "low" : ""}" data-do="spot" data-arg="${i}" style="left:${x0 + a * w}px;top:${top}px;width:${(c - a) * w}px;height:${(e - b) * h}px"><span>${d.inventory_matches?.[0]?.name || see(d.class)}</span></button>`; })}`;
  };
  const play = () => {
    const img = el.querySelector(".cam img");
    const msg = el.querySelector(".cam .msg");
    const live = el.querySelector(".live");
    const src = `/api/workspace/stream?device=${enc(s.device ?? 0)}${overlay ? "&overlay=1" : ""}&rotation=${enc(s.rotation_deg ?? 180)}&t=${Date.now()}`;
    live.hidden = true;
    img.style.visibility = "hidden";
    msg.innerHTML = "Starting the camera";
    msg.hidden = false;
    img.onload = () => { msg.hidden = true; live.hidden = false; img.style.visibility = ""; tries = 0; spots(); };
    img.onerror = async () => {
      if (gone || !img.getAttribute("src")) return;
      live.hidden = true;
      img.style.visibility = "hidden";
      msg.hidden = false;
      let why = "";
      try { const r = await fetch(src); if (!r.ok) why = (await r.json()).error || ""; else r.body?.cancel(); } catch { why = ""; }
      if (gone) return;
      msg.innerHTML = html`${ic("camera", 34)}<div class="b" style="color:var(--text)">No picture from the camera</div><div>${/opencv|cv2/i.test(why) ? "The camera software isn’t installed on this server." : "Check that it’s plugged in, or pick another one."}</div><div class="row wrap" style="justify-content:center">${btn("Try again", { act: "again", icon: "refresh-cw" })}${btn("Camera settings", { act: "set" })}</div>`;
    };
    img.src = src;
  };
  const poll = async () => {
    if (document.hidden) return;
    const d = await tryApi("/api/workspace/detections", null);
    if (gone || !d) return;
    const next = d.detections || [];
    const key = (l) => l.map((x) => [x.class, x.inventory_matches?.[0]?.id]).join();
    const same = key(next) === key(seen);
    seen = next;
    if (!el.querySelector(".spots")?.contains(document.activeElement) || !same) spots();
    if (!same) things();
  };
  const reload = async () => { procs = await tryApi("/api/workspace/procedures", procs); title(); steps(); };

  async function say(q) {
    talk.push({ me: true, text: q }, { text: "…" });
    const a = talk.at(-1);
    chat();
    try {
      // "Computer, ..." goes to the voice commands. Everything else goes to the bench assistant.
      const wake = (volume.config?.wake_word || "computer").toLowerCase();
      if (q.toLowerCase().startsWith(wake)) {
        const r = await api("/api/voice/command", { body: { transcript: q, source: "web-voice" } });
        a.text = r.spoken_reply || r.error || "Done.";
        if (r.tts_enabled && window.speechSynthesis) { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(a.text)); }
        if (/^procedure_/.test(r.intent || "")) await reload();
      } else {
        const r = await api("/api/workspace/chat", { body: { message: q } });
        a.text = r.steps?.length ? "The steps are ready. Start with the first one." : r.reply;
        if (r.steps?.length) await reload();
      }
    } catch (e) { a.err = true; a.text = noKey(e.message) ? "I can’t answer that until the assistant has a key. Add one in Settings, The assistant." : e.message; }
    if (!gone) chat();
  }

  bind(el, {
    click: {
      again: play, set: () => cameraSettings(() => { play(); }),
      desk: () => window.open("/projection", "_blank", "noopener"),
      mic: (_, b) => listen(b, (t) => say(t), { once: true }),
      step: async (d) => {
        const p = now();
        const i = at(p);
        const go = Math.max(0, Math.min(p.steps.length - 1, i + Number(d)));
        const r = await api("/api/workspace/procedure/step", { body: { index: go, mark_completed: Number(d) > 0 } });
        p.current_index = r.current_index;
        p.completed_steps = r.completed_steps || [];
        await reload();
      },
      finish: async () => { const p = now(); /* Saving it again under its own id puts it back to step 1. */ await api("/api/workspace/procedures", { body: { id: p.id, title: p.title, steps: p.steps } }); await reload(); toast("Nice work. It’s saved and back at step 1."); },
      change: () => jobs(), write: () => writeJob(),
      spot: (i) => {
        const d = seen[i];
        const m = d.inventory_matches || [];
        const dl = open(html`<h2>${m[0]?.name || see(d.class)}</h2><div class="m" style="margin-top:6px">The camera sees ${/^[aeiou]/i.test(d.class) ? "an" : "a"} ${String(d.class || "part").replace(/_/g, " ")} and is ${Math.round((d.confidence || 0) * 100)}% sure.</div>${m.length ? html`<div class="lab">In your parts</div><div class="card raise list">${m.map((x) => row({ icon: "package", title: x.name, sub: [x.quantity != null && `${x.quantity} in the lab`, x.location].filter(Boolean).join(", "), act: "part", arg: x.id }))}</div>` : ""}<div class="foot">${btn("Point it out on the desk", { icon: "projector", act: "light" })}${btn("Ask about it", { kind: "p", icon: "message-circle", act: "ask" })}</div>`, { on: { click: {
          part: (id) => { dl.close(); return openPart(id); },
          light: async () => { await api("/api/projection/highlight", { body: { enabled: true, highlight_keyword: d.class || "" } }); dl.close(); toast("It’s marked on the desk view."); },
          ask: () => { dl.close(); return say(`Tell me about this ${d.class || "object"} on the bench.`); },
        } } });
      },
    },
    submit: { say: async (v) => { if (!v.q) return; el.querySelector("[name=q]").value = ""; await say(v.q); } },
  });

  function jobs() {
    const d = open("", { label: "Saved jobs", on: { click: {
      use: async (id) => { await api(`/api/workspace/procedures/${enc(id)}/activate`, { method: "POST" }); await reload(); d.close(); },
      drop: async (id) => { if (!(await sure({ title: "Delete these steps?", body: "They’re gone for good.", yes: "Delete them", bad: true }))) return; await api("/api/workspace/procedures/" + enc(id), { method: "DELETE" }); await reload(); fill(); },
      write: () => { d.close(); writeJob(); },
    } } });
    const fill = () => { d.innerHTML = html`<div class="row"><h2 class="x">What are you doing?</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin:12px 0">${(procs.procedures || []).length ? procs.procedures.map((p) => html`<div class="li"><div class="x"><div class="b">${p.title || "Untitled"}</div><div class="m s">${p.steps?.length || 0} steps${p.id === procs.active_id ? ", open now" : ""}</div></div>${btn("Open", { act: "use", arg: p.id })}${btn(ic("trash-2", 18), { kind: "sq", act: "drop", arg: p.id, title: "Delete" })}</div>`) : html`<div class="m">Nothing saved yet.</div>`}</div>${btn("Write new steps", { icon: "plus", act: "write" })}`; };
    fill();
  }
  function writeJob() {
    const d = open(html`<form data-form="w"><h2>Write the steps</h2><label class="field" style="margin-top:18px"><span class="t">What’s the job?</span><input class="in" name="title" required placeholder="Such as “Solder the antenna”" autocomplete="off"></label><label class="field gap"><span class="t">Steps, one on each line</span><textarea class="in" name="steps" rows="6" required></textarea></label><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save and start</button></div></form>`, { label: "Write the steps", on: { submit: { w: async (v) => {
      const l = v.steps.split("\n").map((x) => x.replace(/^\s*\d+[.)]\s*/, "").trim()).filter(Boolean);
      if (!l.length) throw new Error("Write at least one step.");
      await api("/api/workspace/procedures", { body: { title: v.title, steps: l.map((text, i) => ({ step_index: i + 1, text })) } });
      await reload();
      d.close();
    } } } });
  }
  async function cameraSettings(done) {
    const d = open(html`<h2>Camera</h2><div class="cs" style="margin-top:10px"></div><div class="foot">${btn("Restart the picture", { icon: "refresh-cw", act: "restart" })}${btn("Done", { kind: "p", act: "close" })}</div>`, { label: "Camera settings", on: { click: { restart: () => { d.close(); done(); } } } });
    const stop = await cameraForm(d.querySelector(".cs"), async (patch) => { if ("overlay" in patch) overlay = patch.overlay; else s = { ...s, ...patch }; done(); }, overlay);
    d.addEventListener("close", () => stop?.());
  }

  draw();
  poll();
  const t = setInterval(poll, 2000);
  addEventListener("resize", spots);
  return () => { gone = true; clearInterval(t); removeEventListener("resize", spots); const i = el.querySelector(".cam img"); if (i) { i.onerror = null; i.removeAttribute("src"); } };
}

/** The camera's settings, used on the Bench and in Settings. */
export async function cameraForm(el, changed = () => {}, overlay = null) {
  const [c, st, m, b] = await Promise.all([tryApi("/api/workspace/cameras"), tryApi("/api/workspace/settings"), tryApi("/api/workspace/models"), tryApi("/api/workspace/baseline")]);
  const s = st.settings || {};
  const cams = c.cameras?.length ? c.cameras : [{ id: s.device ?? 0, name: "No camera found" }];
  let base = b.classes || [];
  const model = (x) => { const n = x.id.replace(/^.*\//, "").replace(/\.pt$/, ""); return x.type === "custom" ? `Yours: ${n}` : /^yolov8n/.test(n) ? "Quick" + (/-seg/.test(n) ? ", with outlines" : "") : /^yolov8s/.test(n) ? "Careful" + (/-seg/.test(n) ? ", with outlines" : "") : n; };
  const line = (title, sub, right) => html`<div class="li"><div class="x"><div class="b">${title}</div><div class="m s">${sub}</div></div><div style="width:190px">${right}</div></div>`;
  const draw = () => {
    el.innerHTML = html`${line("Which camera", "", choose({ name: "device", label: "Which camera", bare: true, value: s.device ?? 0, options: cams.map((x) => [x.id, x.name]) }))}
      ${line("Turn the picture", "If it looks upside down", choose({ name: "rotation_deg", label: "Turn the picture", bare: true, value: s.rotation_deg ?? 180, options: [[0, "As it is"], [90, "A quarter turn"], [180, "Upside down"], [270, "Three quarters"]] }))}
      ${(m.models || []).length ? line("How it looks for parts", "Careful is slower", choose({ name: "model_path", label: "How it looks for parts", bare: true, value: s.model_path, options: m.models.map((x) => [x.id, model(x)]) })) : ""}
      ${overlay != null ? toggle({ name: "overlay", on: overlay, title: "Draw outlines in the picture", sub: "Around everything it sees" }) : ""}
      <div class="li tight"><div class="x" style="min-width:200px"><div class="b">Things to ignore</div><div class="m s">${base.length ? base.map((x) => String(x).replace(/_/g, " ")).join(", ") : "Clear the desk to just what’s always there, then press this."}</div></div>${btn("Learn the empty desk", { act: "learn" })}</div>`;
  };
  if (!el._bound) {
    el._bound = true;
    const put = async (patch) => { await api("/api/workspace/settings", { body: patch }); Object.assign(s, patch); changed(patch); toast("Saved."); };
    bind(el, {
      click: { learn: async () => { const r = await api("/api/workspace/calibrate", { method: "POST" }).catch(() => { throw new Error("That needs a picture from the camera. Check that it’s plugged in."); }); base = r.baseline || []; draw(); toast("It knows your empty desk now."); } },
      change: { device: (v) => put({ device: parseInt(v, 10) || 0 }), rotation_deg: (v) => put({ rotation_deg: Number(v) }), model_path: (v) => put({ model_path: v }), overlay: (v) => changed({ overlay: v }) },
    });
  }
  draw();
}
