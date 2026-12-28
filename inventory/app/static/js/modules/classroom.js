/** Class: check papers and approve the grades. The server records grades for a gradebook but can't post them there yet. */
import { html, api, tryApi, enc, count, listen } from "./utils.js";
import { ic, btn, row, bind, open, sure, field, choose, toggle, toast, empty, wait } from "./ui.js";

const SAID = { pending: ["To check", "warn"], approved: ["Approved", "ok"], modified: ["Approved, with changes", "ok"], rejected: ["Not accepted", "badc"] };
const good = (s) => s.status === "approved" || s.status === "modified";
const n1 = (n) => +Number(n || 0).toFixed(1);

export async function view(el, [wanted]) {
  let all = (await api("/api/edu/assignments")).assignments || [];
  let a = all.find((x) => x.id === wanted) || all.find((x) => x.pending_review_count > 0) || all[0];
  let subs = [];
  let stats = null;
  let open_ = null;
  let edits = {};
  let note = "";
  const load = async () => {
    all = (await api("/api/edu/assignments")).assignments || [];
    if (!a) return;
    a = all.find((x) => x.id === a.id) || all[0];
    const [s, r] = await Promise.all([api(`/api/edu/assignments/${enc(a.id)}/submissions`), tryApi(`/api/edu/assignments/${enc(a.id)}/analytics`)]);
    subs = s.submissions || [];
    subs.sort((x, y) => (y.status === "pending") - (x.status === "pending") || String(x.student_name).localeCompare(y.student_name));
    stats = r.analytics || null;
    open_ = subs.find((x) => x.id === open_?.id) || subs[0] || null;
  };
  const total = () => (open_.questions || []).reduce((n, q) => n + (edits[q.question_id] ?? q.points_awarded ?? 0), 0);

  // The marks can miss a wrong number ("12 watts" for "36 watts"), so show the answer unless it matches exactly.
  const same = (x, y) => [x, y].map((t) => String(t || "").toLowerCase().replace(/\s+/g, "")).reduce((p, q) => p === q);
  const draw = () => {
    if (!a) {
      el.innerHTML = html`<h1>Class</h1><div class="sub">Scan papers, then check the grades it suggests.</div><div class="card" style="margin-top:22px">${empty("graduation-cap", "No assignments yet", "Start with the questions and what each one is worth.", btn("New assignment", { kind: "p", icon: "plus", act: "new" }))}</div>`;
      return;
    }
    const todo = subs.filter((s) => s.status === "pending").length;
    const missed = (stats?.most_missed_questions || []).filter((m) => m.miss_rate_pct !== 0).slice(0, 5);
    const s = open_;
    const changed = Object.keys(edits).length > 0;
    el.innerHTML = html`<div class="head"><div class="x"><h1>${!subs.length ? "No papers yet" : todo ? `${count(todo, "paper")} to check` : "Every paper is checked"}</h1><div class="sub">${a.title}. Nothing counts until you approve it.</div></div><div style="width:330px;max-width:100%">${choose({ name: "assignment", label: "Assignment", bare: true, value: a.id, options: [...all.map((x) => [x.id, x.pending_review_count ? `${x.title}, ${x.pending_review_count} to check` : x.title]), ["+", "New assignment…"]] })}</div>${btn("Add a paper", { kind: "p", icon: "scan-line", act: "paper" })}</div>
      <div class="class"><div class="card list" style="padding:6px 16px">${subs.length ? subs.map((x) => html`<button type="button" class="li ${x.id === s?.id ? "on" : ""}" ${x.id === s?.id ? html`style="margin:0 -16px;padding:9px 16px;width:calc(100% + 32px)" aria-current="true"` : ""} data-do="see" data-arg="${x.id}"><span class="x"><span class="b" style="display:block">${x.student_name || x.student_id}</span><span class="s b ${SAID[x.status]?.[1] || "m"}">${SAID[x.status]?.[0] || x.status}${x.max_score ? `, ${Math.round((x.total_score / x.max_score) * 100)}%` : ""}</span></span><span class="b num">${n1(x.total_score)} of ${n1(x.max_score)}</span></button>`) : html`<div class="li m">Papers you add show here.</div>`}</div>
      <div class="card paper">${s ? html`<div class="sheet">${s.capture?.method && s.capture.method !== "text_only" ? html`<a href="/api/edu/assignments/${enc(a.id)}/submissions/${enc(s.id)}/files/graded_overlay.png" target="_blank" rel="noopener" title="Open it full size"><img src="/api/edu/assignments/${enc(a.id)}/submissions/${enc(s.id)}/files/graded_overlay.png" alt="The scanned paper, marked" onerror="this.parentNode.remove()"></a>` : ""}<div style="font-size:21px;font-weight:700">${a.title}</div><div class="m" style="margin:2px 0 22px">${s.student_name || s.student_id}</div>
          ${(s.questions || []).map((q, i) => { const p = edits[q.question_id] ?? q.points_awarded ?? 0; const cls = p >= q.max_points ? "good" : p < q.max_points / 2 ? "poor" : "part-ok"; const ask = (a.rubric || []).find((r) => r.question_id === q.question_id)?.prompt || q.topic; return html`<div class="q">${i + 1}. ${ask}</div><div class="row wrap" style="margin:7px 0 6px"><span class="ans">${q.student_answer || "No answer found"}</span><label class="mark ${cls}"><input type="number" min="0" max="${q.max_points}" step="0.5" name="q:${q.question_id}" value="${n1(p)}" aria-label="Points for question ${i + 1}"> of ${n1(q.max_points)}</label></div><div class="m s" style="margin-bottom:24px">${q.expected_answer && !same(q.student_answer, q.expected_answer) ? `The answer: ${q.expected_answer}. ` : ""}${q.needs_review ? "It wasn’t sure about this one, so look closely." : ""}</div>`; })}</div>
        <div style="padding:16px 18px"><input class="in" name="note" placeholder="A note about this paper" aria-label="Note" value="${note || s.teacher_notes || ""}"><div class="row wrap" style="margin-top:14px">${btn("Don’t accept", { kind: "bad", act: "review", arg: "rejected" })}<div class="sp"></div>${btn(html`${good(s) && !changed ? "Approve again" : "Approve"} <span class="num tot">${n1(total())}</span> of ${n1(s.max_score)}`, { kind: "p", icon: "check", act: "review", arg: "approved" })}</div></div>` : empty("file-text", "Add the first paper", "Take a picture of it, or type in the answers.")}</div>
      <div class="col" style="gap:16px">${stats && subs.length ? html`<div class="card"><div class="m s">Class average</div><div class="num" style="font-size:34px;font-weight:700">${Math.round(stats.class_average_pct || 0)}%</div><div class="m s">${stats.class_median_pct != null ? `Half got ${Math.round(stats.class_median_pct)}% or more. ` : ""}${stats.avg_legibility ? `It could read ${Math.round(stats.avg_legibility * 100)}% of the writing.` : ""}</div></div>` : ""}${missed.length ? html`<div class="card"><div class="b">Most missed</div>${missed.map((m) => html`<div class="m s" style="margin-top:6px">${missedWords(m)}</div>`)}</div>` : ""}
        <div class="card list">${row({ icon: "send", title: "Approved grades", sub: "Mark them ready for your gradebook", act: "send" })}${row({ icon: "download", title: "Save the results", sub: "Spreadsheet, PDF or JSON", act: "save" })}${row({ icon: "list-checks", title: "Questions and answers", sub: "What each one is worth", act: "rubric" })}</div></div></div>`;
  };
  const missedWords = (m) => { const i = (a.rubric || []).findIndex((r) => r.question_id === m.question_id); const r = a.rubric?.[i]; const pct = m.miss_rate_pct ?? (m.miss_rate != null ? m.miss_rate * 100 : null); return `${i >= 0 ? `Question ${i + 1}. ` : ""}${r?.prompt || m.topic || m.question_id}${pct != null ? ` ${Math.round(pct)}% missed it.` : m.average_pct != null ? ` The average was ${Math.round(m.average_pct)}%.` : ""}`; };

  bind(el, {
    click: {
      see: (id) => { open_ = subs.find((x) => x.id === id); edits = {}; note = ""; draw(); },
      review: async (status) => {
        const changes = Object.entries(edits).map(([question_id, points_awarded]) => ({ question_id, points_awarded }));
        if (status === "rejected" && !(await sure({ title: "Don’t accept this paper?", body: "It stays on the list, marked as not accepted, and no grade is sent.", yes: "Don’t accept it", bad: true }))) return;
        const who = open_.student_name || open_.student_id;
        await api(`/api/edu/assignments/${enc(a.id)}/submissions/${enc(open_.id)}/review`, { body: { status: status === "approved" && changes.length ? "modified" : status, teacher_notes: note || open_.teacher_notes || "", question_overrides: changes } });
        const was = open_.id;
        edits = {};
        note = "";
        await load();
        open_ = subs.find((x) => x.status === "pending") || subs.find((x) => x.id === was);
        draw();
        toast(status === "rejected" ? `${who}’s paper isn’t accepted.` : `${who}’s paper is approved.`);
      },
      paper: () => addPaper(), new: () => newOne(), send: () => sendGrades(),
      save: () => { const u = `/api/edu/assignments/${enc(a.id)}/export?format=`; open(html`<div class="row"><h2 class="x">Save the results</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin-top:10px">${row({ title: "Spreadsheet", sub: "Opens in Excel", href: u + "csv", download: true })}${row({ title: "PDF", sub: "To print or send", href: u + "pdf", download: true })}${row({ title: "JSON", sub: "For another program", href: u + "json", download: true })}</div>`); },
      rubric: () => open(html`<div class="row"><h2 class="x">${a.title}</h2>${btn(ic("x"), { kind: "sq", act: "close", title: "Close" })}</div><div style="margin-top:10px">${(a.rubric || []).map((r, i) => row({ title: `${i + 1}. ${r.prompt || r.topic || r.question_id}`, sub: r.expected_answer ? `Answer: ${r.expected_answer}` : "", right: html`<span class="b num">${count(n1(r.max_points), "point")}</span>` }))}</div>`),
    },
    change: { assignment: async (v, f) => { if (v === "+") { f.value = a.id; newOne(); return; } a = all.find((x) => x.id === v); open_ = null; edits = {}; note = ""; await load(); draw(); } },
    input: { note: (v) => { note = v; } },
  });
  el.addEventListener("input", (e) => {
    if (!e.target.name?.startsWith("q:")) return;
    const id = e.target.name.slice(2);
    const q = open_.questions.find((x) => x.question_id === id);
    edits[id] = Math.min(q.max_points, Math.max(0, Number(e.target.value) || 0));
    if (edits[id] === q.points_awarded) delete edits[id];
    el.querySelector(".tot").textContent = n1(total());
  });

  function addPaper() {
    const d = open(html`<form data-form="p"><h2>Add a paper</h2><div class="m" style="margin:6px 0 18px">For ${a.title}.</div><div class="col" style="gap:16px"><div class="grid" style="grid-template-columns:1fr 1fr">${field({ name: "who", label: "Student’s name", attrs: "required" })}${field({ name: "sid", label: "Student ID", hint: "Made from the name if empty." })}</div><label class="field"><span class="t">Picture of the paper</span><input class="in" type="file" name="file" accept="image/*" capture="environment" style="padding:10px 14px"></label>${field({ name: "text", label: "Or type the answers", area: 4, place: "1. V = I × R\n2. 3 amps" })}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Add and grade it</button></div></form>`, { label: "Add a paper", on: { submit: { p: async (v) => {
      if (!v.file && !v.text) throw new Error("Add a picture, or type the answers.");
      const f = new FormData();
      f.append("student_id", v.sid || v.who.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "student");
      f.append("student_name", v.who);
      if (v.text) f.append("manual_text", v.text);
      if (v.file) f.append("file", v.file);
      const r = await api(`/api/edu/assignments/${enc(a.id)}/submissions`, { form: f });
      await load();
      open_ = subs.find((x) => x.id === r.submission?.id) || open_;
      edits = {};
      d.close();
      draw();
      toast("Added. Check the grade it suggests.");
    } } } });
  }
  function newOne() {
    let rows = [{}, {}, {}];
    const d = open(html`<form data-form="n"><h2>New assignment</h2><div class="grid" style="grid-template-columns:2fr 1fr 1fr;margin:18px 0 20px">${field({ name: "title", label: "Name", attrs: "required" })}${field({ name: "subject", label: "Subject" })}${field({ name: "cls", label: "Class" })}</div><div class="qs"></div>${btn("Another question", { icon: "plus", act: "more" })}<details style="margin-top:10px"><summary style="min-height:44px;display:flex;align-items:center;cursor:pointer" class="act b">Paste a whole list</summary><label class="field"><span class="t">One question on each line, then = and its answer</span><textarea class="in" name="paste" rows="4" placeholder="12 volts, 4 ohms. What is the current? = 3 amps"></textarea><span class="h">A JSON list from another program works too.</span></label><div style="margin-top:10px">${btn("Fill in the questions", { act: "fill" })}</div></details><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">Save</button></div></form>`, { cls: "big", label: "New assignment", on: {
      click: { more: () => { keep(); rows.push({}); list(); d.querySelector(`[name="p:${rows.length - 1}"]`).focus(); }, fill: () => fill() },
      submit: { n: async (v) => {
        if (v.paste) fill(); else keep();
        const rubric = rows.filter((r) => r.p).map((r, i) => ({ ...r.more, question_id: r.more?.question_id || `q${i + 1}`, prompt: r.p, expected_answer: r.a, max_points: Number(r.m) || 10 }));
        if (!rubric.length) throw new Error("Write at least one question.");
        const r = await api("/api/edu/assignments", { body: { title: v.title, subject: v.subject, class_name: v.cls, rubric } });
        a = r.assignment;
        open_ = null;
        await load();
        d.close();
        draw();
      } },
    } });
    const fill = () => {
      const box = d.querySelector("[name=paste]");
      const t = box.value.trim();
      if (!t) throw new Error("Paste your questions first.");
      let more;
      if (/^\[/.test(t)) {
        try { more = JSON.parse(t).map((q) => ({ p: String(q.prompt || q.question || q.question_id || ""), a: String(q.expected_answer ?? q.answer ?? ""), m: q.max_points ?? 10, more: q })); } catch { throw new Error("That list isn’t complete JSON. Copy all of it and try again."); }
      } else more = t.split("\n").filter((l) => l.trim()).map((l) => { const [p, ...a] = l.split("="); return { p: p.trim(), a: a.join("=").trim() }; });
      keep();
      rows = [...rows.filter((r) => r.p), ...more];
      box.value = "";
      list();
    };
    const keep = () => { rows = rows.map((r, i) => ({ more: r.more, p: d.querySelector(`[name="p:${i}"]`).value.trim(), a: d.querySelector(`[name="a:${i}"]`).value.trim(), m: d.querySelector(`[name="m:${i}"]`).value })); };
    const list = () => { d.querySelector(".qs").innerHTML = html`${rows.map((r, i) => html`<div class="row wrap" style="margin-bottom:12px"><b class="num" style="width:18px">${i + 1}</b><input class="in" name="p:${i}" value="${r.p}" placeholder="Question" aria-label="Question ${i + 1}" style="flex:2;min-width:160px"><input class="in" name="a:${i}" value="${r.a}" placeholder="Answer" aria-label="Answer ${i + 1}" style="flex:1;min-width:110px"><input class="in num" type="number" min="0" step="0.5" name="m:${i}" value="${r.m || 10}" aria-label="Points for question ${i + 1}" style="width:78px"></div>`)}`; };
    list();
  }
  async function sendGrades() {
    const ready = subs.filter(good);
    const { providers = [] } = await tryApi("/api/edu/gradebooks");
    if (!ready.length) throw new Error("Approve a paper first.");
    const d = open(html`<form data-form="s"><h2>Which grades are ready?</h2><div class="m" style="margin:8px 0 16px">Cyber Lab keeps a record for each approved paper. It can’t post to the gradebook by itself yet, so you still enter them there.</div>${choose({ name: "to", label: "Gradebook", options: [...providers].sort((x, y) => y.token_set - x.token_set).map((p) => [p.id, p.name]) })}<div class="card raise list gap">${ready.map((s) => toggle({ name: `on:${s.id}`, on: true, title: s.student_name || s.student_id, sub: `${n1(s.total_score)} of ${n1(s.max_score)}` }))}</div><div class="foot">${btn("Cancel", { act: "close" })}<button type="submit" class="btn p">${ic("check", 18)}Mark ready</button></div></form>`, { on: { submit: { s: async (v) => {
      const bad = [];
      const go = ready.filter((s) => v[`on:${s.id}`]);
      if (!go.length) throw new Error("Leave at least one on.");
      for (const s of go) { try { await api(`/api/edu/gradebooks/${enc(v.to)}/push`, { body: { assignment_id: a.id, submission_id: s.id, confirmed: true } }); } catch (e) { bad.push(`${s.student_name}: ${e.message}`); } }
      if (bad.length) throw new Error(`${count(bad.length, "grade")} couldn’t be marked. ${bad[0]}`);
      d.close();
      toast(`${count(go.length, "grade")} marked ready. Enter ${go.length === 1 ? "it" : "them"} in ${providers.find((p) => p.id === v.to).name} next.`);
    } } } });
  }

  await load();
  draw();
}
