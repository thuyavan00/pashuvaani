/* PashuVaani web app: cases, farmer profiles and district dashboard, fully voice-controllable. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const view = $("#view");
const player = $("#player");
const LANG_BCP47 = { hi: "hi-IN", bho: "hi-IN", mr: "mr-IN", kn: "kn-IN", ta: "ta-IN", te: "te-IN", bn: "bn-IN", or: "or-IN", en: "en-IN" };
const LANG_NAME = { hi: "Hindi", bho: "Bhojpuri", mr: "Marathi", kn: "Kannada", ta: "Tamil", te: "Telugu", bn: "Bengali", or: "Odia", en: "English" };
const URG = { red: "Red · emergency", yellow: "Yellow · vet in 24h", green: "Green · home care" };
const STATUS = {
  gathering: "Talking to farmer", confirming: "Confirming facts", advised: "Advised", escalated: "Needs vet / Sakhi",
  followup_sent: "Check-in sent", followup_same: "No better", worse: "Got worse", resolved: "Recovered", closed: "Closed",
};
const DISEASE = { fmd: "Foot-and-mouth", lumpy_skin: "Lumpy skin", bird_flu: "Bird flu", ppr: "PPR", anthrax: "Anthrax" };

let screen = {};          // what is on screen, sent with voice commands ("the farmer" = this one)
let mapInstance = null;

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function ago(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}
function store(k, v) { try { v === undefined ? null : localStorage.setItem(k, v); return localStorage.getItem(k); } catch { return null; } }

/* ------------------------------------------------------------------ rendering helpers */

function badge(u) { return u ? `<span class="badge ${esc(u)}">${esc(URG[u] || u)}</span>` : `<span class="badge muted">No triage yet</span>`; }
function callBtn(phone) {
  return phone ? `<a class="btn call" href="tel:${esc(phone.replace(/\s+/g, ""))}">📞 Call</a>` : `<span class="meta">No phone shared</span>`;
}
function caseCard(c) {
  const symptoms = Array.isArray(c.symptoms_en) ? c.symptoms_en.join(", ") : "";
  return `<article class="card ${esc(c.urgency || "")}">
    <div class="card-head">
      <a class="stretch" href="#/case/${c.id}"><div class="card-title">${esc(c.condition_en || "Assessing…")}</div>
      <div class="meta">${esc(c.farmer_name || "New farmer")} · ${esc(c.species || "animal")} · ${esc(c.village || c.district || "")}</div></a>
      ${badge(c.urgency)}
    </div>
    ${symptoms ? `<div>${esc(symptoms)}</div>` : ""}
    <div class="row">
      ${c.reportable_disease ? `<span class="badge alert">Reportable: ${esc(DISEASE[c.reportable_disease] || c.reportable_disease)}</span>` : ""}
      ${c.needs_human ? `<span class="badge red">Human follow-up needed</span>` : ""}
      <span class="badge muted">${esc(STATUS[c.status] || c.status)}</span>
      <span class="meta">${ago(c.created_at)}</span>
    </div>
    <div class="row">${callBtn(c.farmer_phone)} <a class="btn" href="#/farmer/${c.farmer_id}">Farmer profile</a></div>
  </article>`;
}
function voiceNote(m) {
  const isIn = m.direction === "in";
  let media = "";
  if (m.kind === "image" && m.media_url) media = `<img class="photo" src="${esc(m.media_url)}" alt="Photo sent by farmer" loading="lazy">`;
  else if (m.media_url) media = `<audio controls preload="none" src="${esc(m.media_url)}"></audio>`;
  else if (m.transcript && m.kind !== "location") media = `<button class="btn" data-speak="${m.id}">▶ Read aloud</button>`;
  return `<div class="voice-note ${isIn ? "in" : "out"}" id="msg-${m.id}" data-lang="${esc(m.language || "")}">
    <div class="meta">${isIn ? "Farmer" : "PashuVaani"} · ${esc(LANG_NAME[m.language] || "")} · ${ago(m.created_at)}
      ${m.stt_confidence != null && isIn ? ` · heard ${Math.round(m.stt_confidence * 100)}%` : ""}</div>
    ${media}
    ${m.transcript ? `<div class="t">${esc(m.transcript)}</div>` : ""}
    ${m.translation_en ? `<div class="en">EN: ${esc(m.translation_en)}</div>` : ""}
  </div>`;
}

/* ------------------------------------------------------------------ views */

async function renderCases(params) {
  const q = new URLSearchParams(params);
  if (!q.has("open_only") && !q.has("urgency") && !q.has("days")) q.set("open_only", "true");
  const [cases, stats] = await Promise.all([api(`/api/cases?${q}`), api("/api/stats")]);
  screen = { view: "cases" };
  const chip = (label, key, val) => {
    const on = q.get(key) === String(val);
    const nq = new URLSearchParams(q); on ? nq.delete(key) : nq.set(key, val);
    return `<a class="chip" aria-pressed="${on}" href="#/?${nq}">${label}</a>`;
  };
  view.innerHTML = `
    <div class="stats">
      <div class="stat red"><b>${stats.week.red}</b><span>Red this week</span></div>
      <div class="stat yellow"><b>${stats.week.yellow}</b><span>Yellow this week</span></div>
      <div class="stat green"><b>${stats.week.green}</b><span>Green this week</span></div>
      <div class="stat"><b>${stats.needs_human}</b><span>Need a human</span></div>
    </div>
    <h1>${q.get("open_only") === "true" ? "Open cases" : "Cases"} <span class="meta">· most urgent first</span></h1>
    <div class="filters">
      ${chip("Open only", "open_only", "true")} ${chip("🔴 Red", "urgency", "red")} ${chip("🟡 Yellow", "urgency", "yellow")}
      ${chip("🟢 Green", "urgency", "green")} ${chip("Today", "days", 1)} ${chip("This week", "days", 7)}
      ${chip("Belagavi", "district", "Belagavi")} ${chip("Nashik", "district", "Nashik")} ${chip("Gaya", "district", "Gaya")}
    </div>
    <div class="list">${cases.map(caseCard).join("") || `<div class="empty">No cases match.</div>`}</div>`;
}

async function renderFarmers() {
  const farmers = await api("/api/farmers");
  screen = { view: "farmers" };
  view.innerHTML = `<h1>Farmers</h1><div class="list">${farmers.map(f => `
    <article class="card"><a class="stretch" href="#/farmer/${f.id}">
      <div class="card-title">${esc(f.name || "Unnamed farmer")}</div>
      <div class="meta">${esc([f.village, f.district].filter(Boolean).join(", ") || "Location not shared")} ·
        ${esc(LANG_NAME[f.language] || "language unknown")} · ${f.case_count} cases</div></a>
      <div class="row">${callBtn(f.phone)}</div>
    </article>`).join("") || `<div class="empty">No farmers yet.</div>`}</div>`;
}

async function renderFarmer(id) {
  const f = await api(`/api/farmers/${id}`);
  screen = { view: "farmer", farmer_id: f.id, farmer_name: f.name };
  const photos = f.messages.filter(m => m.kind === "image" && m.media_url);
  const notes = f.messages.filter(m => m.kind !== "image").slice().reverse();
  view.innerHTML = `
    <section class="profile-head">
      <h1 style="margin:0">${esc(f.name || "Unnamed farmer")}</h1>
      <div class="meta">${esc([f.village, f.district, f.state].filter(Boolean).join(", ") || "Location not shared")}
        · speaks ${esc(f.language_name || "—")}</div>
      <div class="animals">${f.animals.map(a => `<span class="badge muted">${esc(a.species)}</span>`).join("") || ""}</div>
      <div class="row">${callBtn(f.phone)}</div>
    </section>
    <h2>Case history</h2>
    <div class="list">${f.cases.map(caseCard).join("") || `<div class="empty">No cases.</div>`}</div>
    ${photos.length ? `<h2>Photos</h2><div class="row">${photos.map(m => `<img class="photo" style="width:160px" src="${esc(m.media_url)}" alt="Photo" loading="lazy">`).join("")}</div>` : ""}
    <h2>Voice notes</h2>
    <div class="list">${notes.map(voiceNote).join("") || `<div class="empty">No messages.</div>`}</div>`;
  bindSpeakButtons(f.messages);
}

async function renderCase(id) {
  const c = await api(`/api/cases/${id}`);
  screen = { view: "case", case_id: c.id, farmer_id: c.farmer_id, farmer_name: c.farmer_name };
  const fa = Array.isArray(c.first_aid) ? c.first_aid : [];
  const vet = c.nearest_vet;
  view.innerHTML = `
    <article class="card ${esc(c.urgency || "")}">
      <div class="card-head"><h1 style="margin:0">${esc(c.condition_en || "Assessing…")}</h1>${badge(c.urgency)}</div>
      <div class="meta">Case #${c.id} · <a href="#/farmer/${c.farmer_id}">${esc(c.farmer_name || "farmer")}</a> ·
        ${esc(c.species || "")} ${c.animals_affected > 1 ? `· ${c.animals_affected} animals` : ""} · ${esc(c.village || "")} ${esc(c.district || "")} · ${ago(c.created_at)}</div>
      ${c.condition_local ? `<div class="t">${esc(c.condition_local)}</div>` : ""}
      ${c.facts_en ? `<div><b>Facts confirmed:</b> ${esc(c.facts_en)}</div>` : ""}
      ${Array.isArray(c.symptoms_en) && c.symptoms_en.length ? `<div><b>Symptoms:</b> ${esc(c.symptoms_en.join(", "))}</div>` : ""}
      ${c.reportable_disease ? `<div><span class="badge alert">Suspected reportable disease: ${esc(DISEASE[c.reportable_disease])}</span></div>` : ""}
      ${fa.length ? `<div><b>First aid told to farmer:</b><ol>${fa.map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>` : ""}
      ${vet ? `<div class="meta">Referred to ${esc(vet.name)} (${esc(vet.phone)}, ${esc(vet.distance_km)} km)</div>` : ""}
      <div class="row">
        ${callBtn(c.farmer_phone)}
        <span class="badge muted">${esc(STATUS[c.status] || c.status)}</span>
        ${c.outcome ? `<span class="badge muted">Outcome: ${esc(c.outcome)}</span>` : ""}
      </div>
      <div class="row">
        <button class="btn" data-set-status="closed">Mark closed</button>
        ${c.needs_human ? `<button class="btn" data-clear-human>Farmer contacted</button>` : ""}
      </div>
    </article>
    <h2>Conversation</h2>
    <div class="list">${c.messages.map(voiceNote).join("") || `<div class="empty">No messages.</div>`}</div>`;
  bindSpeakButtons(c.messages);
  view.querySelector("[data-set-status]")?.addEventListener("click", async () => {
    await api(`/api/cases/${c.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: "closed", needs_human: false }) });
    route();
  });
  view.querySelector("[data-clear-human]")?.addEventListener("click", async () => {
    await api(`/api/cases/${c.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ needs_human: false }) });
    route();
  });
}

async function renderMap(params) {
  const data = await api("/api/map?days=30");
  screen = { view: "map" };
  const color = u => ({ red: "#c62828", yellow: "#e0a100", green: "#2e7d32" }[u] || "#888");
  view.innerHTML = `
    <h1>District dashboard <span class="meta">· last 30 days</span></h1>
    ${data.alerts.map(a => `<div class="alert-banner" style="margin:0 0 8px">⚠️ Outbreak alert: ${esc(a.disease_name)} —
      ${a.case_ids.length} suspected cases within 10 km in 7 days${a.district ? `, ${esc(a.district)}` : ""}</div>`).join("")}
    <div class="legend">
      <span><span class="dot" style="background:#c62828"></span>Red</span>
      <span><span class="dot" style="background:#e0a100"></span>Yellow</span>
      <span><span class="dot" style="background:#2e7d32"></span>Green</span>
      <span>▢ vet hospital</span><span>◯ outbreak zone (10 km)</span>
    </div>
    <div id="map" role="application" aria-label="Map of cases"></div>
    <h2>Reportable-disease cases</h2>
    <div class="list">${data.cases.filter(c => c.reportable_disease).map(caseCard).join("") || `<div class="empty">None.</div>`}</div>`;
  if (mapInstance) { mapInstance.remove(); mapInstance = null; }
  mapInstance = L.map("map");
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© OpenStreetMap" }).addTo(mapInstance);
  const pts = [];
  data.cases.forEach(c => {
    pts.push([c.lat, c.lon]);
    L.circleMarker([c.lat, c.lon], { radius: c.reportable_disease ? 10 : 7, color: "#fff", weight: 2, fillColor: color(c.urgency), fillOpacity: .95 })
      .addTo(mapInstance)
      .bindPopup(`<b>${esc(c.condition_en || "")}</b><br>${esc(c.farmer_name)} · ${esc(c.species)}<br><a href="#/case/${c.id}">Open case</a>`);
  });
  data.hospitals.forEach(h => L.marker([h.lat, h.lon], {
    title: h.name,
    icon: L.divIcon({ className: "", html: '<div style="width:14px;height:14px;background:#fff;border:2px solid #1f5f3f;border-radius:3px;font:bold 10px/10px sans-serif;color:#1f5f3f;text-align:center">+</div>', iconSize: [14, 14] }),
  }).addTo(mapInstance).bindPopup(`${esc(h.name)}<br>${esc(h.phone)}`));
  data.alerts.forEach(a => L.circle([a.center_lat, a.center_lon], { radius: 10000, color: "#c62828", weight: 2, fillOpacity: .08 })
    .addTo(mapInstance).bindPopup(`Outbreak alert: ${esc(a.disease_name)} (${a.case_ids.length} cases)`));
  if (params.get("focus") === "alerts" && data.alerts.length) mapInstance.setView([data.alerts[0].center_lat, data.alerts[0].center_lon], 11);
  else if (pts.length) mapInstance.fitBounds(pts, { padding: [30, 30] });
  else mapInstance.setView([21, 79], 5);
}

function bindSpeakButtons(messages) {
  const byId = Object.fromEntries(messages.map(m => [m.id, m]));
  view.querySelectorAll("[data-speak]").forEach(b => b.addEventListener("click", () => {
    const m = byId[b.dataset.speak];
    speak(m.transcript, m.language);
  }));
}

async function refreshBanner() {
  try {
    const alerts = await api("/api/alerts");
    const el = $("#alert-banner");
    if (!alerts.length) { el.hidden = true; return; }
    el.hidden = false;
    el.textContent = `⚠️ Outbreak alert: ${alerts.map(a => `${a.disease_name} (${a.case_ids.length} cases${a.district ? ", " + a.district : ""})`).join("; ")} — tap to view map`;
    el.onclick = () => { location.hash = "#/map?focus=alerts"; };
  } catch { /* non-critical */ }
}

/* ------------------------------------------------------------------ router */

async function route() {
  const [path, qs] = location.hash.replace(/^#/, "").split("?");
  const params = new URLSearchParams(qs || "");
  const parts = (path || "/").split("/").filter(Boolean);
  document.querySelectorAll(".tabs a").forEach(a => a.classList.toggle("active",
    a.dataset.tab === (parts[0] === "farmers" || parts[0] === "farmer" ? "farmers" : parts[0] === "map" ? "map" : "cases")));
  if (mapInstance && parts[0] !== "map") { mapInstance.remove(); mapInstance = null; }
  document.body.classList.toggle("on-map", parts[0] === "map");
  try {
    if (parts[0] === "farmers") await renderFarmers();
    else if (parts[0] === "farmer") await renderFarmer(parts[1]);
    else if (parts[0] === "case") await renderCase(parts[1]);
    else if (parts[0] === "map") await renderMap(params);
    else await renderCases(params);
  } catch (e) {
    view.innerHTML = `<div class="empty">Could not load: ${esc(e.message)}</div>`;
  }
  view.focus({ preventScroll: true });
}
window.addEventListener("hashchange", route);

/* ------------------------------------------------------------------ voice */

function speak(text, lang) {
  if (!("speechSynthesis" in window) || !text) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANG_BCP47[lang] || "en-IN";
  const v = speechSynthesis.getVoices().find(v => v.lang === u.lang);
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}

async function playAudio(url) {
  player.src = url;
  try { await player.play(); return true; } catch { return false; }
}

function feedback(heard, said) {
  const box = $("#voice-feedback");
  box.hidden = false;
  $(".heard", box).textContent = heard ? `“${heard}”` : "";
  $(".said", box).textContent = said || "";
  clearTimeout(feedback.t);
  feedback.t = setTimeout(() => { box.hidden = true; }, 7000);
}

async function navigateTo(hash) {
  if (location.hash === hash) await route();
  else await new Promise(res => { window.addEventListener("hashchange", () => setTimeout(res, 0), { once: true }); location.hash = hash; })
    .then(() => new Promise(r => setTimeout(r, 300)));
}

async function applyResult(r) {
  feedback(r.transcript, r.speech);
  const v = r.view;
  if (v) {
    if (v.name === "farmer") await navigateTo(`#/farmer/${v.farmer_id}`);
    else if (v.name === "cases") {
      const q = new URLSearchParams();
      const f = v.filters || {};
      if (f.urgency && f.urgency !== "any") q.set("urgency", f.urgency);
      if (f.days) q.set("days", f.days);
      if (f.district) q.set("district", f.district);
      q.set("open_only", f.open_only ? "true" : "false");
      await navigateTo(`#/?${q}`);
    } else if (v.name === "case") await navigateTo(`#/case/${v.case_id}`);
    else if (v.name === "map") await navigateTo(v.focus ? "#/map?focus=alerts" : "#/map");
    else if (v.name === "call") { window.location.href = `tel:${v.phone.replace(/\s+/g, "")}`; }
  }
  // Spoken answer first, then (for "play") the farmer's voice note itself
  const spoken = r.speech_audio_url ? await playAudio(r.speech_audio_url) : false;
  if (!spoken) speak(r.speech, r.speech_language);
  if (v && v.name === "play") {
    await navigateTo(v.case_id ? `#/case/${v.case_id}` : `#/farmer/${v.farmer_id}`);
    const el = document.getElementById(`msg-${v.message_id}`);
    if (el) { el.classList.add("playing"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    const wait = () => new Promise(res => {
      if (spoken) player.addEventListener("ended", res, { once: true });
      else if ("speechSynthesis" in window) { const t = setInterval(() => { if (!speechSynthesis.speaking) { clearInterval(t); res(); } }, 200); }
      else res();
    });
    await wait();
    if (v.media_url) await playAudio(v.media_url);
    else speak(v.transcript, v.language);
  }
}

async function sendCommand({ blob, text }) {
  const fd = new FormData();
  if (blob) fd.append("audio", blob, blob.type.includes("ogg") ? "cmd.ogg" : blob.type.includes("mp4") ? "cmd.m4a" : "cmd.webm");
  if (text) fd.append("text", text);
  fd.append("screen", JSON.stringify(screen));
  mic.classList.add("busy");
  try {
    const r = await api("/api/voice/command", { method: "POST", body: fd });
    await applyResult(r);
  } catch (e) {
    feedback("", "Sorry, something went wrong. Please try again.");
    speak("Sorry, something went wrong. Please try again.", "en");
    console.error(e);
  } finally {
    mic.classList.remove("busy");
  }
}

const mic = $("#mic");
let recorder = null, chunks = [], stopTimer = null;

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia) { feedback("", "This browser cannot record. Type your command below."); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { noiseSuppression: true, echoCancellation: true } });
    recorder = new MediaRecorder(stream);
    chunks = [];
    recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
    recorder.onstop = () => {
      stream.getTracks().forEach(t => t.stop());
      mic.classList.remove("recording"); mic.setAttribute("aria-pressed", "false");
      $("#mic-hint").textContent = "Tap and speak a command";
      const blob = new Blob(chunks, { type: recorder.mimeType });
      if (blob.size > 2000) sendCommand({ blob });
    };
    recorder.start();
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    player.pause();
    mic.classList.add("recording"); mic.setAttribute("aria-pressed", "true");
    $("#mic-hint").textContent = "Listening… tap again to stop";
    stopTimer = setTimeout(stopRecording, 8000);
  } catch (e) {
    feedback("", "Microphone permission is needed for voice commands.");
  }
}
function stopRecording() {
  clearTimeout(stopTimer);
  if (recorder && recorder.state === "recording") recorder.stop();
}
mic.addEventListener("click", () => (recorder && recorder.state === "recording" ? stopRecording() : startRecording()));
// Space bar toggles the mic when not typing
document.addEventListener("keydown", e => {
  if (e.code === "Space" && !["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(document.activeElement.tagName)) {
    e.preventDefault(); mic.click();
  }
});
$("#typed").addEventListener("submit", e => {
  e.preventDefault();
  const q = e.target.q.value.trim();
  if (q) { sendCommand({ text: q }); e.target.q.value = ""; }
});

/* ------------------------------------------------------------------ boot */

const roleSel = $("#role");
roleSel.value = store("pv-role") || "vet";
roleSel.addEventListener("change", () => {
  store("pv-role", roleSel.value);
  location.hash = roleSel.value === "district" ? "#/map" : roleSel.value === "sakhi" ? "#/farmers" : "#/";
});
if (!location.hash) location.hash = roleSel.value === "district" ? "#/map" : roleSel.value === "sakhi" ? "#/farmers" : "#/";
route();
refreshBanner();
setInterval(refreshBanner, 60000);
