/** Region and name: saved choices for a board. The server only keeps them; it can't send them to a board yet. */
import { html, api, tryApi, cap } from "./utils.js";
import { ic, btn, row, pick, choose, back, bind, toast } from "./ui.js";
import { lab, device, plugged } from "./state.js";
import { softName } from "./words.js";
import { openAsk, setContext } from "./ask.js";

const PLACES = { usa: "United States", eu: "Europe", custom: "Somewhere else" };
const rule = (r) => (r.allowed_bands?.length ? `${r.allowed_bands.join(", ").replace(/-/g, " to ")} MHz${r.tx_power_limits_mw ? `, up to ${r.tx_power_limits_mw / 1000} watt` : ""}` : "You look up the limits");
const nice = (n) => cap(n.replace(/[_-]+/g, " ").trim());

export async function view(el) {
  const ctx = await api("/api/config-wizard/context");
  const boards = (ctx.devices || []).filter((d) => d.compatible_firmware?.some((f) => (ctx.firmware_targets || []).some((t) => t.id === f)));
  const last = (await tryApi("/api/fleet/flash-history?limit=30")).history || [];
  const s = { id: plugged()?.id || boards[0]?.id, fw: "", region: "", name: "", as: "", saved: [], loaded: "" };
  const softs = () => (boards.find((d) => d.id === s.id)?.compatible_firmware || ["meshcore", "meshtastic"]).filter((f) => ctx.firmware_targets.some((t) => t.id === f));
  const load = async () => {
    if (!softs().includes(s.fw)) s.fw = last.find((h) => h.success && h.device_id === s.id && softs().includes(h.firmware_id))?.firmware_id || softs()[0] || "";
    s.saved = s.id && s.fw ? (await tryApi(`/api/config-wizard/presets?device_id=${encodeURIComponent(s.id)}&firmware=${encodeURIComponent(s.fw)}`)).presets || [] : [];
  };
  const share = () => setContext({ step: "region and name", device_id: s.id, firmware: s.fw, options: { when: last.some((h) => h.success && h.device_id === s.id && h.firmware_id === s.fw) ? "post" : "pre", region: s.region, device_name: s.name } });

  const draw = () => {
    const r = ctx.rf_presets.find((x) => x.id === s.region);
    const b = device(s.id);
    share();
    el.innerHTML = html`${back(plugged()?.name || "Boards", "#/boards")}<h1>Region and name</h1><div class="sub">Radio rules differ by country, so set the region before the board goes on the air.</div>
      <div class="split"><div class="card" style="padding:24px">
        <div class="three">${choose({ name: "id", label: "Board", value: s.id, options: boards.map((d) => [d.id, device(d.id).name === d.id ? d.name : device(d.id).name]) })}${choose({ name: "fw", label: "Software", value: s.fw, options: softs().map((f) => [f, softName(f)]) })}</div>
        <div class="lab">Where will it be used?</div><div class="three">${ctx.rf_presets.map((x) => pick({ on: s.region === x.id, title: PLACES[x.id] || x.name, sub: rule(x), act: "region", arg: x.id }))}</div>
        ${r && html`<div class="m s" style="margin-top:9px">${{ usa: "FCC Part 15 rules: stay in this band and under this power.", eu: "ETSI rules: check your own country’s limits for 868 MHz too.", custom: "It’s up to you to follow the rules where you are." }[r.id] || r.legal_warning}</div>`}
        <label class="field" style="margin-top:24px"><span class="lab" style="display:block;margin-top:0">What should it be called?</span><input class="in" name="name" maxlength="40" value="${s.name}" placeholder="Such as “Roof repeater”" autocomplete="off"><span class="h">Other people on the network see this name.</span></label>
        <label class="field" style="margin-top:24px"><span class="lab" style="display:block;margin-top:0">Save these choices as</span><input class="in" name="as" maxlength="60" value="${s.as}" placeholder="Such as “Home, USA”" autocomplete="off"></label>
        <div class="row wrap" style="margin-top:26px">${btn("Save", { kind: "p", act: "save" })}${btn("Save and install software", { act: "both" })}${btn("Ask which to pick", { icon: "message-circle", act: "ask" })}</div></div>
      <div><div class="card note" style="margin-bottom:22px">${ic("triangle-alert")}<div><div class="b">Saved here, not on the board yet</div><div class="m s" style="margin-top:4px">For now, type them into ${softName(s.fw) || "the software"} after you install it.</div></div></div>
        <div class="lab">Saved for this board</div><div class="card list">${s.saved.length ? s.saved.map((p) => row({ icon: "bookmark", title: nice(p.name), sub: s.loaded === p.name ? "Open now" : "", act: "load", arg: p.name })) : html`<div class="li m">Nothing saved yet.</div>`}</div></div></div>`;
  };
  const save = async () => {
    if (!s.region) throw new Error("Pick where it will be used first.");
    const as = s.as || [PLACES[s.region], s.name].filter(Boolean).join(" ");
    await api("/api/config-wizard/presets", { body: { device_id: s.id, firmware: s.fw, preset_name: as, options: { region: s.region, device_name: s.name } } });
    s.as = as;
    await load();
    draw();
    toast(`Saved as ${as}.`);
  };
  bind(el, {
    click: {
      region: (v) => { s.region = v; draw(); }, save,
      both: async () => { await save(); location.hash = "#/boards/install"; },
      ask: () => { share(); openAsk({ hint: "Such as “Which region for Canada?”" }); },
      load: async (n) => {
        const p = await api(`/api/config-wizard/presets/${encodeURIComponent(n)}?device_id=${encodeURIComponent(s.id)}&firmware=${encodeURIComponent(s.fw)}`);
        const o = p.options || p;
        Object.assign(s, { region: o.region || "", name: o.device_name || "", as: nice(n), loaded: n });
        draw();
      },
    },
    input: { name: (v) => { s.name = v; share(); }, as: (v) => { s.as = v; } },
    change: { id: async (v) => { s.id = v; s.fw = ""; s.loaded = ""; await load(); draw(); }, fw: async (v) => { s.fw = v; s.loaded = ""; await load(); draw(); } },
  });
  await load();
  draw();
  return () => setContext(null);
}
