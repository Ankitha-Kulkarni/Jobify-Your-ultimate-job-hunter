"use strict";

/* ---------- tiny helpers ---------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

// DOM builder. Uses textContent only, so untrusted job text can never inject HTML.
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) {
    if (k == null || k === false) continue;
    e.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
  return e;
}

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3500);
}

/* ---------- state (lives in this browser only) ---------- */
const KEY = "jobhunter.v1";
const STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected"];
const DEFAULTS = {
  cv: "", roles: "", skills: "", interests: "", locations: "", workMode: "any", minSalary: "",
  dealBreakers: "", model: "mock", threshold: 4, access: "", skipPrefilter: false,
  jobs: [], results: {}, status: {}, materials: {},
};
let S = { ...DEFAULTS };
try { S = { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch (e) { /* ignore */ }
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* storage full/blocked */ } }

const listOf = (s) => String(s || "").split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
const getKey = () => sessionStorage.getItem("jobhunter.key") || "";
const uid = () => (crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10));

function profileObj() {
  return {
    name: "", target_roles: listOf(S.roles), skills: listOf(S.skills),
    preferences: { locations: listOf(S.locations), min_salary: S.minSalary || null, work_mode: S.workMode || "any", interests: listOf(S.interests) },
    deal_breakers: listOf(S.dealBreakers),
  };
}
const llmObj = () => ({ model: (S.model || "mock").trim(), api_key: getKey() || null, temperature: 0.2 });
const pickJob = (j) => ({ id: j.id, title: j.title, company: j.company || "Unknown", location: j.location || "", url: j.url || "", description: j.description || "" });

async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (S.access) headers["X-Access-Token"] = S.access;
  const r = await fetch(path, { method: "POST", headers, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : "Invalid input (check your fields and try again).");
  }
  return data;
}

/* ---------- tabs ---------- */
function showTab(name) {
  $$(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".panel").forEach((p) => (p.hidden = p.id !== "tab-" + name));
  if (name === "ranked") renderRanked();
  if (name === "jobs") renderJobs();
}
$$(".tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
$$("[data-go]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.go)));

/* ---------- setup form binding ---------- */
$$("[data-k]").forEach((el) => {
  const k = el.dataset.k;
  if (el.type === "checkbox") el.checked = !!S[k]; else el.value = S[k] ?? "";
  el.addEventListener("input", () => {
    S[k] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value) : el.value;
    save();
  });
});
$("#apikey").value = getKey();
$("#apikey").addEventListener("input", (e) => sessionStorage.setItem("jobhunter.key", e.target.value.trim()));
$("#cvfile").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  if (f.size > 200_000) return toast("That file is too large for a CV (200 KB max).");
  S.cv = await f.text();
  $('[data-k="cv"]').value = S.cv;
  save();
  toast("CV loaded.");
});

/* ---------- jobs ---------- */
function renderJobs() {
  const box = $("#joblist");
  box.replaceChildren();
  if (!S.jobs.length) box.append(h("p", { class: "hint" }, "No jobs yet."));
  for (const j of S.jobs) {
    box.append(h("div", { class: "job-item" },
      h("div", {}, h("b", {}, j.title), h("br"), h("small", {}, [j.company, j.location].filter(Boolean).join(", "))),
      h("button", { class: "ghost", onclick: () => removeJob(j.id) }, "Remove")));
  }
  $("#jobcount").textContent = S.jobs.length;
}
function removeJob(id) {
  S.jobs = S.jobs.filter((j) => j.id !== id);
  delete S.results[id]; delete S.status[id]; delete S.materials[id];
  save(); renderJobs(); renderFunnel();
}
$("#add-job").addEventListener("click", () => {
  const title = $("#j-title").value.trim();
  const description = $("#j-desc").value.trim();
  if (!title) return toast("Add a job title.");
  if (description.length < 30) return toast("Paste the job description (at least a few lines).");
  S.jobs.push({ id: uid(), title, company: $("#j-company").value.trim() || "Unknown", location: $("#j-location").value.trim(), url: $("#j-url").value.trim(), description });
  ["#j-title", "#j-company", "#j-location", "#j-url", "#j-desc"].forEach((s) => ($(s).value = ""));
  save(); renderJobs(); renderFunnel(); toast("Job added.");
});
$("#fetch-board").addEventListener("click", async () => {
  const board = $("#board").value.trim();
  if (!board) return toast("Enter a board token.");
  const btn = $("#fetch-board");
  btn.disabled = true;
  try {
    const { jobs, total } = await api("/api/fetch-board", { board });
    S.jobs.push(...jobs.map((j) => ({ ...j, id: j.id || uid() })));
    save(); renderJobs(); renderFunnel();
    toast(`Added ${jobs.length} of ${total} jobs.`);
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
});
$("#clear-jobs").addEventListener("click", () => {
  if (!S.jobs.length || !confirm("Remove all jobs, scores and generated materials?")) return;
  S.jobs = []; S.results = {}; S.status = {}; S.materials = {};
  save(); renderJobs(); renderFunnel();
});

/* ---------- scoring ---------- */
let running = false;
function setProgress(done, total) {
  $("#progress").hidden = done >= total;
  $("#progress-fill").style.width = total ? `${Math.round((done / total) * 100)}%` : "0%";
  $("#progress-text").textContent = done >= total ? "" : `Scoring ${done}/${total}…`;
}
async function scoreJobs(force) {
  if (running) return;
  if (!S.cv.trim()) return toast("Add your CV in Setup first.");
  if (!S.jobs.length) return toast("Add some jobs first.");
  const queue = S.jobs.filter((j) => force || !S.results[j.id] || S.results[j.id].error);
  if (!queue.length) return toast("Everything is already scored.");
  const total = queue.length;
  let done = 0;
  running = true;
  $$("#score-new,#score-all").forEach((b) => (b.disabled = true));
  setProgress(0, total);
  const worker = async () => {
    while (queue.length) {
      const j = queue.shift();
      try {
        S.results[j.id] = await api("/api/score-job", {
          profile: profileObj(), cv_text: S.cv, job: pickJob(j), llm: llmObj(),
          apply_threshold: Number(S.threshold) || 4, use_prefilter: !S.skipPrefilter,
        });
      } catch (e) {
        S.results[j.id] = { error: e.message };
        if (/Access code|not allowed/i.test(e.message)) { queue.length = 0; toast(e.message); }
      }
      done++; setProgress(done, total); save(); renderRanked(); renderFunnel();
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  running = false;
  $$("#score-new,#score-all").forEach((b) => (b.disabled = false));
  setProgress(total, total);
}
$("#score-new").addEventListener("click", () => scoreJobs(false));
$("#score-all").addEventListener("click", () => scoreJobs(true));

/* ---------- prep ---------- */
async function prep(j, btn) {
  btn.disabled = true; btn.textContent = "Writing…";
  try {
    S.materials[j.id] = await api("/api/prep-job", { profile: profileObj(), cv_text: S.cv, job: pickJob(j), llm: llmObj() });
    save(); renderRanked();
  } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Prepare application"; }
}
function download(name, text) {
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/plain" })), download: name });
  document.body.append(a); a.click(); a.remove();
}
function materialBlock(label, text, filename) {
  return h("details", {},
    h("summary", {}, label),
    h("pre", {}, text || "(empty)"),
    h("div", { class: "actions" },
      h("button", { onclick: async () => { try { await navigator.clipboard.writeText(text); toast("Copied."); } catch (e) { toast("Copy failed."); } } }, "Copy"),
      h("button", { onclick: () => download(filename, text) }, "Download")));
}

/* ---------- ranked list ---------- */
const SUB_LABELS = { skills_match: "Skills match", role_fit: "Role fit", logistics_fit: "Logistics", growth_interest: "Growth & interest" };

function resultCard(j) {
  const r = S.results[j.id];
  const m = S.materials[j.id];
  const link = j.url && /^https?:\/\//i.test(j.url) ? h("a", { href: j.url, target: "_blank", rel: "noopener noreferrer" }, "Open posting") : null;
  const status = h("select", { "aria-label": "Status", onchange: (e) => { S.status[j.id] = e.target.value; save(); renderFunnel(); } },
    STATUSES.map((s) => h("option", { value: s, selected: (S.status[j.id] || "new") === s }, s)));
  const head = h("div", { class: "rhead" },
    h("div", { class: "score" }, r.overall.toFixed(1), h("small", {}, "of 5")),
    h("div", { class: "rtitle" }, h("b", {}, j.title), h("span", {}, [j.company, j.location].filter(Boolean).join(", ")), " ", link),
    h("span", { class: "badge " + r.decision }, r.decision === "apply" ? "Worth applying" : "Skip"),
    status);
  const meter = h("div", { class: "meter" }, h("span", {}));
  meter.firstChild.style.width = `${(r.overall / 5) * 100}%`;

  const detail = h("details", {}, h("summary", {}, "Why this score"), h("p", {}, r.reason || ""));
  if (r.result) {
    detail.append(...[
      h("div", { class: "subs" }, Object.entries(r.result.sub_scores).map(([k, v]) => h("div", {}, `${SUB_LABELS[k] || k}: `, h("b", {}, Number(v).toFixed(1))))),
      r.result.matched_skills.length ? h("div", { class: "chips" }, h("span", {}, "Matched:"), r.result.matched_skills.map((s) => h("span", { class: "chip m" }, s))) : null,
      r.result.missing_skills.length ? h("div", { class: "chips" }, h("span", {}, "Missing:"), r.result.missing_skills.map((s) => h("span", { class: "chip x" }, s))) : null,
      r.result.deal_breakers_hit.length ? h("div", { class: "err" }, "Deal-breakers hit: " + r.result.deal_breakers_hit.join(", ")) : null,
    ].filter(Boolean));
  }
  const card = h("div", { class: "result " + r.decision }, head, meter, detail);

  if (m) {
    card.append(
      h("div", { class: "notice" }, "Check the CV diff for anything that isn't true about you before using the tailored CV. Submit the application yourself."),
      materialBlock("Tailored CV", m.tailored_cv, `cv-${j.id}.md`),
      materialBlock("What changed vs your original CV (diff)", m.diff, `cv-diff-${j.id}.diff`),
      materialBlock("Draft answers to common questions", m.answers, `answers-${j.id}.md`),
      materialBlock("Message to a recruiter", m.recruiter_message, `message-${j.id}.txt`));
  } else {
    card.append(h("div", { class: "actions" }, h("button", { onclick: (e) => prep(j, e.target) }, "Prepare application")));
  }
  return card;
}

function renderRanked() {
  const box = $("#ranked-list");
  box.replaceChildren();
  const ok = (j) => S.results[j.id] && !S.results[j.id].error;
  const scored = S.jobs.filter(ok).sort((a, b) => S.results[b.id].overall - S.results[a.id].overall);
  if (!S.jobs.length) box.append(h("div", { class: "card" }, "Add jobs first, then score them here."));
  scored.forEach((j) => box.append(resultCard(j)));
  S.jobs.filter((j) => S.results[j.id]?.error).forEach((j) =>
    box.append(h("div", { class: "result" }, h("b", {}, j.title), h("div", { class: "err" }, "Scoring failed: " + S.results[j.id].error))));
  const pending = S.jobs.filter((j) => !S.results[j.id]);
  if (pending.length) box.append(h("div", { class: "card hint" }, `${pending.length} job(s) not scored yet.`));
}

function renderFunnel() {
  const c = Object.fromEntries(STATUSES.map((s) => [s, 0]));
  S.jobs.forEach((j) => { c[S.status[j.id] || "new"]++; });
  const box = $("#funnel");
  box.replaceChildren(h("span", {}, `${S.jobs.length} jobs`), ...STATUSES.filter((s) => c[s] && s !== "new").map((s) => h("span", {}, `${c[s]} ${s}`)));
  $("#jobcount").textContent = S.jobs.length;
}

/* ---------- CSV export ---------- */
function csvCell(v) {
  let s = String(v ?? "");
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // neutralise spreadsheet formulas
  return `"${s.replace(/"/g, '""')}"`;
}
$("#export").addEventListener("click", () => {
  const rows = [["rank", "score", "decision", "status", "title", "company", "location", "url", "matched", "missing", "reason"]];
  S.jobs.filter((j) => S.results[j.id] && !S.results[j.id].error)
    .sort((a, b) => S.results[b.id].overall - S.results[a.id].overall)
    .forEach((j, i) => {
      const r = S.results[j.id];
      rows.push([i + 1, r.overall, r.decision, S.status[j.id] || "new", j.title, j.company, j.location, j.url,
        (r.result?.matched_skills || []).join("; "), (r.result?.missing_skills || []).join("; "), r.reason]);
    });
  if (rows.length === 1) return toast("Nothing to export yet.");
  download("jobhunter-ranked.csv", rows.map((r) => r.map(csvCell).join(",")).join("\n"));
});

/* ---------- init ---------- */
renderJobs();
renderFunnel();
