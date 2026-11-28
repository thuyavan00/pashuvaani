/* PashuVaani web app: three role views (farmer, doctor, district official), voice-controllable for staff. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const app = $("#app");
const player = $("#player");
const LANG_BCP47 = { hi: "hi-IN", bho: "hi-IN", mr: "mr-IN", kn: "kn-IN", ta: "ta-IN", te: "te-IN", bn: "bn-IN", or: "or-IN", en: "en-IN" };
const hospLabel = d => (d.name && d.name !== d.doctor_name ? d.name : "Veterinary doctor");
const LANG_NAME = { hi: "Hindi", bho: "Bhojpuri", mr: "Marathi", kn: "Kannada", ta: "Tamil", te: "Telugu", bn: "Bengali", or: "Odia", en: "English" };
const URG = { red: "Emergency", yellow: "Vet within 24 h", green: "Home care" };
const STATUS = {
  gathering: "Talking to farmer", confirming: "Confirming facts", advised: "Advised", escalated: "Needs a vet",
  followup_sent: "Check-in sent", followup_same: "No better", worse: "Got worse", resolved: "Recovered", closed: "Closed",
};
const OPEN = new Set(["gathering", "confirming", "advised", "escalated", "followup_sent", "followup_same", "worse"]);
const DISEASE = { fmd: "Foot-and-mouth", lumpy_skin: "Lumpy skin", bird_flu: "Bird flu", ppr: "PPR", anthrax: "Anthrax" };
const SPECIES = { cow: ["🐄", "Cow", "Cows"], buffalo: ["🐃", "Buffalo", "Buffaloes"], goat: ["🐐", "Goat", "Goats"], sheep: ["🐑", "Sheep", "Sheep"],
  pig: ["🐖", "Pig", "Pigs"], poultry: ["🐔", "Hen", "Poultry"], other: ["🐾", "Animal", "Animals"], unknown: ["🐾", "Animal", "Animals"] };
const KIND = { audio: ["mic", "Voice note"], text: ["message", "Text"], image: ["image", "Photo"], location: ["pin", "Location"] };

const ICONS = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
  message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  clipboard: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6M9 16h4"/>',
  phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.8 19.8 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
  alert: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>',
  map: '<path d="M1 6v16l7-4 8 4 7-4V2l-7 4-8-4-7 4z"/><path d="M8 2v16M16 6v16"/>',
  users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  back: '<path d="M19 12H5M12 19l-7-7 7-7"/>',
  swap: '<path d="M17 1l4 4-4 4"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><path d="M7 23l-4-4 4-4"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>',
  pulse: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  pin: '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
  calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  hospital: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M12 8v8M8 12h8"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  right: '<path d="m9 18 6-6-6-6"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  paw: '<circle cx="6.5" cy="9.5" r="2"/><circle cx="12" cy="6" r="2"/><circle cx="17.5" cy="9.5" r="2"/><path d="M12 12c-3 0-6 3.5-6 6.5 0 1.5 1.2 2.5 2.7 2.5 1.2 0 2.1-.7 3.3-.7s2.1.7 3.3.7c1.5 0 2.7-1 2.7-2.5 0-3-3-6.5-6-6.5z"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};
const icon = (n) => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ""}</svg>`;

let screen = {};      // what is on screen, sent with voice commands ("the farmer" = this one)
let mapInstance = null;

/* ------------------------------------------------------------------ utils */

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function ago(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = Math.round(s / 86400);
  return d === 1 ? "yesterday" : `${d} days ago`;
}
const fmtDate = ts => new Date(ts * 1000).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
const fmtTime = ts => new Date(ts * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
const firstName = n => (n || "").split(" ")[0];
const initials = n => (n || "?").replace(/^Dr\.?\s*/, "").split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
const sp = s => SPECIES[s] || SPECIES.other;
const tel = p => p ? `tel:${p.replace(/\s+/g, "")}` : null;

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}
const patch = (id, body) => api(`/api/cases/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/* ------------------------------------------------------------------ shared pieces */

function shell({ who, nav, active, main, side, bare, extra, pageClass }) {
  if (bare) { app.className = "frame bare"; app.innerHTML = main; return; }
  app.className = `frame${pageClass ? ` ${pageClass}-frame` : ""}`;
  app.innerHTML = `
    <aside class="sidebar">
      <a class="brand" href="#/"><span class="logo">🐄</span> PashuVaani</a>
      ${who ? `<div class="who"><div class="initials" style="width:38px;height:38px;font-size:13px">${esc(initials(who.name))}</div>
        <div><b>${esc(who.name)}</b><span>${esc(who.role)}</span></div></div>` : ""}
      <nav class="nav" aria-label="Sections">
        ${nav.map(n => `<a href="${n.href}" class="${n.key === active ? "active" : ""}" ${n.key === active ? 'aria-current="page"' : ""}>
          ${icon(n.icon)}<span>${esc(n.label)}</span>${n.count ? `<span class="count">${n.count}</span>` : ""}</a>`).join("")}
      </nav>
      ${extra || '<div class="spacer"></div>'}
      <a class="btn switch" href="#/">${icon("swap")} Switch role</a>
    </aside>
    <main id="view" tabindex="-1">
      <div class="page ${side ? "" : "single"} ${pageClass ? `${pageClass}-page` : ""}">
        <div class="main-col">${main}</div>
        ${side ? `<aside class="side-panel">${side}</aside>` : ""}
      </div>
    </main>`;
}

function badge(u) { return u ? `<span class="badge ${esc(u)}"><span class="dot ${esc(u)}"></span>${esc(URG[u] || u)}</span>` : `<span class="badge">Not triaged yet</span>`; }

function animalLabel(c) {
  const s = sp(c.species);
  return c.animal_name ? `${c.animal_name} (${s[1].toLowerCase()})` : (c.animals_affected > 1 ? `${c.animals_affected} ${s[2].toLowerCase()}` : s[1]);
}

function caseCard(c, href, { showFarmer = true, call = true } = {}) {
  return `<article class="case ${esc(c.urgency || "")}">
    <div class="av" aria-hidden="true">${sp(c.species)[0]}</div>
    <div>
      <a class="stretch" href="${href}"><div class="t">${esc(c.condition_en || "Being assessed…")}</div></a>
      <div class="m">${showFarmer ? `${esc(c.farmer_name || "New farmer")} · ` : ""}${esc(animalLabel(c))} · ${esc(c.village || c.district || "")} · ${ago(c.created_at)}</div>
      <div class="badges">
        ${badge(c.urgency)}
        <span class="badge">${esc(STATUS[c.status] || c.status)}</span>
        ${c.reportable_disease ? `<span class="badge alert">${icon("alert")} ${esc(DISEASE[c.reportable_disease] || c.reportable_disease)}</span>` : ""}
        ${c.needs_human ? `<span class="badge red">Call the farmer</span>` : ""}
      </div>
    </div>
    <div class="actions">
      ${call && c.farmer_phone ? `<a class="btn call icon-only" href="${tel(c.farmer_phone)}" aria-label="Call ${esc(c.farmer_name)}">${icon("phone")}</a>` : ""}
      <a class="btn icon-only" href="${href}" aria-label="Open case">${icon("right")}</a>
    </div>
  </article>`;
}

function messageLog(messages, { perspective = "staff", farmerName = "Farmer", caseHref } = {}) {
  if (!messages.length) return `<div class="empty">No messages yet.</div>`;
  const sorted = messages.slice().sort((a, b) => b.created_at - a.created_at);
  let day = "";
  return sorted.map(m => {
    const d = fmtDate(m.created_at);
    const head = d !== day ? `<div class="log-day">${esc(d)}</div>` : "";
    day = d;
    const isIn = m.direction === "in";
    const [ic, kindLabel] = KIND[m.kind] || KIND.text;
    const who = isIn ? (perspective === "farmer" ? "You sent" : farmerName) : (m.sender === "doctor" ? "🩺 Doctor replied" : "PashuVaani replied");
    let body = "";
    if (m.kind === "image" && m.media_url) body += `<img class="photo" src="${esc(m.media_url)}" alt="Photo sent by farmer" loading="lazy">`;
    else if (m.kind === "audio" && m.media_url) body += `<audio controls preload="none" src="${esc(m.media_url)}"></audio>`;
    if (m.kind === "location" && m.transcript) {
      const [lat, lon] = m.transcript.split(",").map(Number);
      body += `<div class="tr">Shared location · <a href="https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=13/${lat}/${lon}" target="_blank" rel="noopener" style="text-decoration:underline">view on map</a></div>`;
    } else if (m.transcript) {
      body += `<div class="tr" lang="${esc(LANG_BCP47[m.language] || "")}">${esc(m.transcript)}</div>`;
    }
    if (m.translation_en) body += `<div class="en">English: ${esc(m.translation_en)}</div>`;
    if (!m.media_url && m.transcript && m.kind !== "location") body += `<button class="btn" style="min-height:32px;margin-top:8px;font-size:13px" data-speak="${m.id}">▶ Read aloud</button>`;
    return `${head}<div class="msg ${isIn ? "in" : "out"}" id="msg-${m.id}" data-dir="${isIn ? "in" : "out"}" data-kind="${esc(m.kind)}">
      <div class="ic">${icon(isIn ? ic : "send")}</div>
      <div class="bubble">
        <div class="head"><b>${esc(who)}</b><span>${esc(kindLabel)}</span><span>· ${fmtTime(m.created_at)}</span>
          ${m.language ? `<span>· ${esc(LANG_NAME[m.language] || m.language)}</span>` : ""}
          ${isIn && m.stt_confidence != null ? `<span>· heard ${Math.round(m.stt_confidence * 100)}%</span>` : ""}
          ${m.case_id && caseHref ? `<a class="badge accent" href="${caseHref(m.case_id)}">Case #${m.case_id}</a>` : ""}</div>
        ${body}
      </div>
    </div>`;
  }).join("");
}

function bindLog(messages) {
  const byId = Object.fromEntries(messages.map(m => [m.id, m]));
  app.querySelectorAll("[data-speak]").forEach(b => b.addEventListener("click", () => {
    const m = byId[b.dataset.speak];
    speak(m.transcript, m.language);
  }));
  app.querySelectorAll("[data-logfilter]").forEach(ch => ch.addEventListener("click", () => {
    app.querySelectorAll("[data-logfilter]").forEach(c => c.setAttribute("aria-pressed", String(c === ch)));
    const f = ch.dataset.logfilter;
    app.querySelectorAll(".msg").forEach(el => {
      el.hidden = !(f === "all" || el.dataset.dir === f || el.dataset.kind === f);
    });
    app.querySelectorAll(".log-day").forEach(d => {
      let n = d.nextElementSibling, any = false;
      while (n && !n.classList.contains("log-day")) { if (!n.hidden) any = true; n = n.nextElementSibling; }
      d.hidden = !any;
    });
  }));
}

const logFilters = (perspective) => `<div class="chips">
  <button class="chip" data-logfilter="all" aria-pressed="true">All</button>
  <button class="chip" data-logfilter="in" aria-pressed="false">${perspective === "farmer" ? "Sent by me" : "Sent by farmer"}</button>
  <button class="chip" data-logfilter="out" aria-pressed="false">Replies</button>
  <button class="chip" data-logfilter="audio" aria-pressed="false">Voice notes</button>
  <button class="chip" data-logfilter="image" aria-pressed="false">Photos</button>
  <button class="chip" data-logfilter="location" aria-pressed="false">Locations</button>
</div>`;

function herdTiles(animals, hrefFor) {
  if (!animals.length) return `<div class="empty">No animals recorded yet. They are added when the farmer names an animal or says how many they have.</div>`;
  return `<div class="tiles">${animals.map(a => {
    const s = sp(a.species);
    const health = a.last_urgency && a.last_status && OPEN.has(a.last_status) ? `<span class="dot ${esc(a.last_urgency)}"></span> under care` : "healthy";
    const inner = `<span class="em">${s[0]}</span><b>${esc(a.name || `${a.count} ${a.count === 1 ? s[1] : s[2]}`)}</b><span>${a.name ? esc(s[1]) : "unnamed"} · ${health}</span>`;
    return a.last_case_id && hrefFor ? `<a class="tile" href="${hrefFor(a.last_case_id)}">${inner}</a>` : `<div class="tile">${inner}</div>`;
  }).join("")}</div>`;
}

const herdTotal = animals => animals.reduce((n, a) => n + (a.count || 1), 0);

function commandBox(hint) {
  return `<div>
    <h2 style="margin-bottom:12px">Ask PashuVaani</h2>
    <form class="cmd" id="cmd-form" autocomplete="off">
      <input name="q" placeholder="Type or tap the mic…" aria-label="Type a command">
      <button type="button" class="mic" id="mic" aria-label="Tap and speak a command" aria-pressed="false">${icon("mic")}</button>
    </form>
    <div class="hint" id="mic-hint">${esc(hint)}</div>
  </div>`;
}

/* ---------- farmer: chat with PashuVaani. Conversations (sessions) in the sidebar like ChatGPT,
   the chat fills the screen, and the mic + text box sit at the bottom so the farmer just keeps talking. */

const STAGE_HINT = {
  gathering: "PashuVaani asked you a question. Tap the mic and answer.",
  confirming: "Is that right? Tap the mic and say yes, or tell what is wrong.",
  followup: "How is your animal now? Tap the mic and tell PashuVaani.",
};
let talkState = { farmerId: null, note: "" };
let status = null;

async function getStatus() {
  if (!status) { try { status = await api("/api/status"); } catch { status = { ai: true, server_stt: true, server_tts: true }; } }
  return status;
}
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
// The browser's live captions need a language up front; use the one PashuVaani last detected for this
// farmer, else the device language. The server (Sarvam/Gemini) detects the language itself from the recording.
function srLang(f) {
  if (LANG_BCP47[f.language]) return LANG_BCP47[f.language];
  const nav = (navigator.language || "").toLowerCase();
  const hit = Object.values(LANG_BCP47).find(t => t.toLowerCase() === nav || t.slice(0, 2) === nav.slice(0, 2));
  return hit || "en-IN";
}

function playReply(m) {
  if (!m) return;
  if (m.media_url) { playAudio(m.media_url).then(ok => { if (!ok) speak(m.transcript, m.language); }); }
  else speak(m.transcript, m.language);
}

function myVet(f) {
  const c = f.cases.find(c => c.doctor_name) || {};
  return c.doctor_name ? { name: c.doctor_name, phone: (c.nearest_vet || {}).phone || "" } : { name: "Dr. Sanjeevi", phone: "" };
}

const caseMessages = (f, id) => f.messages.filter(m => m.case_id === id).sort((a, b) => a.created_at - b.created_at);
const lastActivity = (f, c) => Math.max(c.updated_at || c.created_at, ...caseMessages(f, c.id).map(m => m.created_at));

function sessionTitle(f, c) {
  if (c.condition_local) return c.condition_local;
  const first = caseMessages(f, c.id).find(m => m.direction === "in" && m.transcript && m.kind !== "location");
  const t = first ? first.transcript : (c.condition_en || "New conversation");
  return t.length > 60 ? `${t.slice(0, 58)}…` : t;
}

function sessionsList(f, currentId) {
  const base = `#/farmer/${f.id}`;
  const cases = f.cases.slice().sort((a, b) => lastActivity(f, b) - lastActivity(f, a));
  return `<div class="sessions">
    <a class="btn new-chat" href="${base}/new">${icon("plus")} New conversation</a>
    <div class="sessions-label">Conversations</div>
    ${cases.map(c => `<a class="session ${c.id === currentId ? "active" : ""}" href="${base}/c/${c.id}" ${c.id === currentId ? 'aria-current="page"' : ""}>
      <span class="dot ${esc(c.urgency || "")}"></span>
      <span class="s-body"><b lang="${esc(LANG_BCP47[c.language] || "")}">${esc(sessionTitle(f, c))}</b>
        <span>${c.id === f.active_case_id ? "Ongoing · " : ""}${ago(lastActivity(f, c))}</span></span></a>`).join("")
      || `<div class="tiny" style="padding:6px 12px">No conversations yet.</div>`}
  </div>`;
}

// perspective "farmer": the farmer's own chat (farmer on the right). "doctor": the doctor's case view
// (the doctor's replies on the right, the farmer and PashuVaani on the left, with English under each).
function bubbles(msgs, { perspective = "farmer", farmerName = "Farmer", doctorName = "Doctor", english = false } = {}) {
  return msgs.map(m => {
    const who = m.direction === "in" ? "farmer" : (m.sender === "doctor" ? "doctor" : "pv");
    const right = perspective === "farmer" ? who === "farmer" : who === "doctor";
    const cls = right ? "me" : who === "doctor" ? "dr" : who === "farmer" ? "pv farmer" : "pv";
    const lang = esc(LANG_BCP47[m.language] || "");
    let body = "";
    if (m.kind === "image" && m.media_url) body += `<img class="photo" src="${esc(m.media_url)}" alt="Photo from the farmer" loading="lazy">`;
    if (m.kind === "location") body += `<div>📍 Location shared</div>`;
    else if (perspective === "doctor") {
      const en = (m.translation_en || "").trim(), orig = (m.transcript || "").trim();
      if (english || who === "doctor") {          // the doctor reads English (his own replies: what he said)
        const t = en || orig;
        body += t ? `<div ${en ? "" : `lang="${lang}"`}>${esc(t)}</div>` : `<div class="muted">🎙️ Voice note</div>`;
        if (!english && who === "doctor" && orig && orig !== en) body += `<div class="en" lang="${lang}">Sent as: ${esc(orig)}</div>`;
      } else {
        body += orig ? `<div lang="${lang}">${esc(orig)}</div>` : (m.kind === "audio" ? `<div class="muted">🎙️ Voice note</div>` : "");
        if (en && en !== orig) body += `<div class="en">English: ${esc(en)}</div>`;
      }
    } else if (m.transcript) {
      body += `<div lang="${lang}">${esc(m.transcript)}</div>`;
      if (perspective === "doctor" && m.translation_en && m.translation_en !== m.transcript) body += `<div class="en">English: ${esc(m.translation_en)}</div>`;
    } else if (m.kind === "audio") body += `<div class="muted">🎙️ Voice note${who === "farmer" ? " (not understood)" : ""}</div>`;
    const label = who === "farmer" ? (perspective === "farmer" ? (m.kind === "audio" ? "🎙️ You said" : "You") : (m.kind === "audio" ? `🎙️ ${farmerName}` : farmerName))
      : who === "doctor" ? (perspective === "doctor" ? "You, to the farmer" : `🩺 ${doctorName}`) : "PashuVaani";
    const buttons = [];
    if (m.media_url && m.kind === "audio") buttons.push(`<button class="play" data-play="${m.id}" aria-label="Play the voice note">${icon("pulse")} ${who === "doctor" ? "Doctor's voice" : "Play"}</button>`);
    else if (who === "pv" && m.transcript) buttons.push(`<button class="play" data-play="${m.id}" aria-label="Play">${icon("pulse")} Play</button>`);
    if (who === "doctor" && m.transcript) buttons.push(`<button class="play" data-tts="${m.id}" aria-label="Listen in the farmer's language">🔊 ${esc(LANG_NAME[m.language] || "Listen")}</button>`);
    if (perspective === "doctor" && english && m.translation_en && who !== "doctor") buttons.push(`<button class="play" data-say-en="${m.id}" aria-label="Listen in English">🔊 English</button>`);
    const receipt = perspective === "doctor" && who === "doctor"
      ? `<div class="receipt ${m.read_at ? "seen" : ""}">${m.read_at ? `✓✓ Seen by ${esc(farmerName)} · ${fmtTime(m.read_at)}` : `✓ Sent to ${esc(farmerName)}`}</div>` : "";
    return `<div class="bub ${cls}" id="msg-${m.id}">
      ${body}
      <div class="meta">${esc(label)} · ${fmtTime(m.created_at)} ${buttons.join("")}</div>
      ${receipt}
    </div>`;
  }).join("");
}

function playTts(m) {
  if (!m) return;
  if (m.tts_url) { playAudio(m.tts_url).then(ok => { if (!ok) speak(m.transcript, m.language); }); }
  else speak(m.transcript, m.language);
}

function bindPlays(messages) {
  const byId = Object.fromEntries(messages.map(m => [m.id, m]));
  app.querySelectorAll("[data-play]").forEach(b => b.addEventListener("click", () => playReply(byId[b.dataset.play])));
  app.querySelectorAll("[data-tts]").forEach(b => b.addEventListener("click", () => playTts(byId[b.dataset.tts])));
  app.querySelectorAll("[data-say-en]").forEach(b => b.addEventListener("click", () => speak(byId[b.dataset.sayEn].translation_en, "en")));
}

function scrollChat(smooth = false) {
  const sc = $("#chat-scroll");
  if (!sc) return;
  sc.scrollTo({ top: sc.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  // photos load after the first scroll and push the newest message down; follow them
  sc.querySelectorAll("img").forEach(img => {
    if (!img.complete) img.addEventListener("load", () => sc.scrollTo({ top: sc.scrollHeight }), { once: true });
  });
}

function bindThread(f) {
  bindPlays(f.messages);
  scrollChat();
}

// "You have a new reply from the doctor": a simple banner, and the line spoken once in the farmer's language.
const noticesSpoken = new Set();
async function showReplyNotice(f, current) {
  let n;
  try { n = await api(`/api/farmers/${f.id}/notifications`); } catch { return; }
  if (!n.unread.length || !location.hash.startsWith(`#/farmer/${f.id}`)) return;
  const latest = n.unread[n.unread.length - 1];
  const base = `#/farmer/${f.id}`;
  if (current && n.unread.some(m => m.case_id === current)) {   // the reply is on screen: the farmer has it
    api(`/api/farmers/${f.id}/notifications/seen?case_id=${current}`, { method: "POST" }).catch(() => {});
  }
  const seen = () => api(`/api/farmers/${f.id}/notifications/seen`, { method: "POST" });
  const el = document.createElement("div");
  el.className = "notice";
  el.setAttribute("role", "status");
  el.innerHTML = `<div class="notice-ic">🩺</div>
    <div class="grow"><b>New reply from ${esc(myVet(f).name)}</b>
      <div lang="${esc(LANG_BCP47[n.language] || "")}">${esc(n.phrase)}</div></div>
    <button class="btn dark" data-listen>${icon("pulse")} Listen</button>
    ${latest.case_id && latest.case_id !== current ? `<a class="btn" data-open href="${base}/c/${latest.case_id}">Open</a>` : ""}`;
  app.querySelector(".main-col")?.prepend(el);
  el.querySelector("[data-listen]").addEventListener("click", async () => {
    await seen();
    el.remove();
    if (latest.case_id && latest.case_id !== current) await navigateTo(`${base}/c/${latest.case_id}`);
    playTts(latest);
  });
  el.querySelector("[data-open]")?.addEventListener("click", () => { seen(); });
  const key = n.unread.map(m => m.id).join(",");
  if (!noticesSpoken.has(key)) {   // say it once, not on every refresh of the screen
    noticesSpoken.add(key);
    if (n.phrase_audio_url) playAudio(n.phrase_audio_url).then(ok => { if (!ok) speak(n.phrase, n.language); });
    else speak(n.phrase, n.language);
  }
}

// While a farmer has their chat open, pick up the doctor's replies (and check-ins) without a refresh.
let chatPoll = null;
function watchForReplies(f) {
  const seen = f.messages.length;
  chatPoll = setInterval(async () => {
    if ((recorder && recorder.state === "recording") || $("#talk-mic")?.classList.contains("busy") || document.hidden) return;
    try {
      const now = await api(`/api/farmers/${f.id}`);
      if (now.messages.length !== seen) route();
    } catch { /* offline for a moment */ }
  }, 8000);
}

async function renderFarmerChat(fid, caseId) {
  const [f, st] = await Promise.all([api(`/api/farmers/${fid}`), getStatus()]);
  screen = {};
  const base = `#/farmer/${f.id}`;
  const current = caseId ? Number(caseId) : f.active_case_id;   // null = a new, empty conversation
  const c = current ? f.cases.find(x => x.id === current) : null;
  if (caseId && !c) { location.replace(base); return; }
  const live = !current || current === f.active_case_id;
  const msgs = current ? caseMessages(f, current) : [];
  const note = talkState.farmerId === f.id ? talkState.note : "";
  const hint = (live && f.stage && STAGE_HINT[f.stage]) || "Tap the mic and speak in any language";
  const warn = !st.ai ? "PashuVaani's AI is not connected yet (add GEMINI_API_KEY to .env), so it cannot understand messages." : "";

  const head = c
    ? `<div class="chat-head"><div><div class="tiny">${live ? "Ongoing conversation" : "Conversation"} · ${fmtDate(c.created_at)}</div>
        <h2 lang="${esc(LANG_BCP47[c.language] || "")}">${esc(sessionTitle(f, c))}</h2></div>
        <div class="chips">${c.urgency ? badge(c.urgency) : ""}<a class="badge" href="${base}/case/${c.id}">Case details</a></div></div>`
    : `<div class="chat-head"><div><div class="tiny">New conversation</div><h2>Hello, ${esc(f.name)}</h2></div></div>`;
  const empty = `<div class="chat-empty"><div class="art">🐄</div><h2>Is an animal sick?</h2>
    <p>Tap the mic below and tell PashuVaani in any language. It asks a few questions, then tells you what to do. ${esc(myVet(f).name)} sees every case.</p></div>`;
  const composer = live
    ? `<div class="composer-wrap">
        ${warn ? `<div class="warn">${icon("alert")} ${esc(warn)}</div>` : ""}
        <div class="live" id="talk-live" hidden></div>
        <div class="composer-status" id="talk-hint" aria-live="polite">${esc(hint)}</div>
        <form class="composer" id="talk-form" autocomplete="off">
          <label class="c-btn" title="Send a photo" aria-label="Send a photo">${icon("image")}<input type="file" accept="image/*" capture="environment" name="photo" hidden></label>
          ${f.lat == null ? `<button type="button" class="c-btn" id="share-loc" title="${esc((f.labels && f.labels.location || "Share my location").replace(/^📍\s*/, ""))}" aria-label="Share my location">${icon("pin")}</button>` : ""}
          <input name="q" placeholder="Type a message, or tap the mic…" aria-label="Type a message">
          <button type="submit" class="c-btn send" aria-label="Send">${icon("send")}</button>
          <button type="button" class="mic-btn" id="talk-mic" aria-label="Tap and speak" aria-pressed="false">${icon("mic")}</button>
        </form></div>`
    : `<div class="composer-wrap"><div class="ended"><span>${esc(note || "This conversation has ended.")}</span>
        <a class="btn dark" href="${base}/new">${icon("plus")} New conversation</a>
        ${f.active_case_id ? `<a class="btn" href="${base}/c/${f.active_case_id}">Go to the ongoing one</a>` : ""}</div></div>`;

  shell({ ...farmerNav(f, "chat"), extra: sessionsList(f, current), pageClass: "chat",
    main: `${head}<div class="chat-scroll" id="chat-scroll">${msgs.length ? `<div class="chat">${bubbles(msgs, { doctorName: myVet(f).name })}</div>` : empty}</div>${composer}` });
  bindThread(f);
  if (live) bindTalk(f);
  watchForReplies(f);
  showReplyNotice(f, current);
}

function addPending(text) {
  const sc = $("#chat-scroll");
  if (!sc) return;
  let chat = sc.querySelector(".chat");
  if (!chat) { sc.innerHTML = `<div class="chat"></div>`; chat = sc.querySelector(".chat"); }
  chat.insertAdjacentHTML("beforeend", `<div class="bub me pending"><div>${esc(text)}</div><div class="meta">Sending…</div></div>
    <div class="bub pv typing" aria-label="PashuVaani is typing"><span></span><span></span><span></span></div>`);
  scrollChat(true);
}

function bindTalk(f) {
  const mic = $("#talk-mic");
  if (!mic) return;
  const hint = $("#talk-hint");
  const live = $("#talk-live");
  const form = $("#talk-form");
  const base = `#/farmer/${f.id}`;
  form.q.addEventListener("input", () => form.classList.toggle("has-text", !!form.q.value.trim()));

  const send = async (fd, shown, note) => {
    mic.classList.add("busy");
    hint.textContent = note || "PashuVaani is listening…";
    live.hidden = true;
    addPending(shown);
    try {
      const r = await api(`/api/farmers/${f.id}/talk`, { method: "POST", body: fd });
      const outs = r.new_messages.filter(m => m.direction === "out");
      const caseId = (r.new_messages.find(m => m.case_id) || {}).case_id;
      talkState = { farmerId: f.id, note: r.conversation ? "" : (caseId ? `Done. ${myVet(f).name} can see this case now.` : "") };
      await navigateTo(caseId ? `${base}/c/${caseId}` : base);
      playReply(outs[outs.length - 1]);
    } catch (e) {
      console.error(e);
      app.querySelectorAll(".pending, .typing").forEach(el => el.remove());
      hint.textContent = "Could not send. Please try again.";
      mic.classList.remove("busy");
    }
  };

  // Voice: record the audio (the server hears it), and let the browser show the words live while speaking.
  let rec = null, heard = "", recDone = null;
  mic.addEventListener("click", () => {
    const starting = !(recorder && recorder.state === "recording");
    if (starting && SR) {
      heard = "";
      rec = new SR();
      rec.lang = srLang(f);
      rec.interimResults = true;
      rec.continuous = true;
      let finals = "";
      rec.onresult = e => {
        let interim = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          if (e.results[i].isFinal) finals += e.results[i][0].transcript + " ";
          else interim += e.results[i][0].transcript;
        }
        heard = (finals + interim).trim();
        live.hidden = !heard; live.textContent = heard;
      };
      recDone = new Promise(res => { rec.onend = res; rec.onerror = res; });
      try { rec.start(); } catch { rec = null; }
    } else if (!starting && rec) {
      try { rec.stop(); } catch { /* already stopped */ }
    }
    toggleRecording(mic, hint, async blob => {
      if (rec) await Promise.race([recDone, new Promise(r => setTimeout(r, 1500))]);
      const fd = new FormData();
      fd.append("audio", blob, blob.type.includes("ogg") ? "note.ogg" : blob.type.includes("mp4") ? "note.m4a" : "note.webm");
      if (heard) fd.append("transcript", heard);
      send(fd, heard ? `🎙️ ${heard}` : "🎙️ Voice note");
    }, "Listening… tap the mic again when you finish", 90);
  });

  form.addEventListener("submit", e => {
    e.preventDefault();
    const q = form.q.value.trim();
    if (!q) return;
    const fd = new FormData(); fd.append("text", q); form.q.value = ""; form.classList.remove("has-text");
    send(fd, q);
  });
  form.photo.addEventListener("change", () => {
    const file = form.photo.files[0];
    if (!file) return;
    const fd = new FormData(); fd.append("photo", file);
    const cap = form.q.value.trim();
    if (cap) fd.append("text", cap);
    form.q.value = "";
    send(fd, `📷 Photo${cap ? `: ${cap}` : ""}`, "Sending your photo…");
  });
  $("#share-loc")?.addEventListener("click", () => {
    if (!navigator.geolocation) { hint.textContent = "This phone cannot share its location."; return; }
    hint.textContent = "Finding your location…";
    navigator.geolocation.getCurrentPosition(pos => {
      const fd = new FormData(); fd.append("lat", pos.coords.latitude); fd.append("lon", pos.coords.longitude);
      send(fd, "📍 Location", "Sending your location…");
    }, () => { hint.textContent = "Location permission was not given."; }, { enableHighAccuracy: true, timeout: 15000 });
  });
}

function busiestAreas(cases) {
  const areas = {};
  cases.forEach(c => {
    const k = `${c.village || "Unknown"}|${c.district || ""}`;
    const a = (areas[k] ||= { village: c.village || "Unknown", district: c.district || "", n: 0, red: 0, rep: 0 });
    a.n++; if (c.urgency === "red") a.red++; if (c.reportable_disease) a.rep++;
  });
  const rows = Object.values(areas).sort((a, b) => b.n - a.n || b.red - a.red).slice(0, 8);
  const max = rows[0]?.n || 1;
  return `<div><h2 style="margin-bottom:12px">Busiest areas</h2><div class="list-card">${rows.map((a, i) => `
    <div class="li"><span class="rank">${i + 1}</span><div class="grow"><div class="v">${esc(a.village)}</div>
      <div class="k">${esc(a.district)}${a.red ? ` · ${a.red} red` : ""}${a.rep ? ` · ${a.rep} reportable` : ""}</div>
      <div class="bar-track"><span style="width:${Math.round(a.n / max * 100)}%" class="${a.red ? "hot" : ""}"></span></div></div>
      <b>${a.n}</b></div>`).join("") || `<div class="empty" style="margin:10px 0">No cases.</div>`}</div></div>`;
}

async function alertCards(alerts, href) {
  return alerts.map(a => `<a class="alert-card" href="${href}">${icon("alert")}
    <div><b>Outbreak alert: ${esc(a.disease_name)}</b><div class="small">${a.case_ids.length} suspected cases within 10 km in 7 days${a.district ? ` · ${esc(a.district)}` : ""}</div></div></a>`).join("");
}

/* ------------------------------------------------------------------ chooser + pickers */

async function renderChooser() {
  screen = {};
  const [farmers, doctors, map] = await Promise.all([api("/api/farmers"), api("/api/doctors"), api("/api/map?days=30")]);
  const districts = new Set(doctors.map(d => d.district)).size;
  shell({ bare: true, main: `<div class="chooser">
    <a class="brand" href="#/"><span class="logo">🐄</span> PashuVaani</a>
    <h1>Welcome</h1>
    <p class="lead">A voice helpline for livestock farmers: speak about a sick animal, get advice, and the doctor sees the case. Choose who you are.</p>
    <div class="roles">
      <a class="role-card" href="#/farmers">
        <div class="art">🧑‍🌾</div>
        <h2>Farmer</h2>
        <p>Tap the mic and tell PashuVaani about your animal. Every message is kept.</p>
        <ul><li>Speak in your own language; PashuVaani speaks back</li><li>Your message log: everything you said and every reply</li><li>Your animals, by name or by count</li><li>Advice for each case, and Dr. Sanjeevi sees it</li></ul>
        <div class="go"><span>${farmers.length} farmers</span><span class="arrow">${icon("right")}</span></div>
      </a>
      <a class="role-card" href="#/doctors">
        <div class="art">🩺</div>
        <h2>Doctor</h2>
        <p>Every case the farmers report, most urgent first.</p>
        <ul><li>Red cases and farmers waiting for a call</li><li>Conversation and the farmer's voice notes</li><li>Voice commands: "show red cases this week"</li></ul>
        <div class="go"><span>${doctors.length === 1 ? esc(doctors[0].doctor_name) : `${doctors.length} doctors`}</span><span class="arrow">${icon("right")}</span></div>
      </a>
      <a class="role-card" href="#/district">
        <div class="art">🗺️</div>
        <h2>District official</h2>
        <p>All cases on the map, with outbreak alerts for reportable diseases.</p>
        <ul><li>Every case in the last 30 days on one map</li><li>Busiest areas, ranked by number of cases</li><li>Outbreak zones (3+ cases, 10 km, 7 days)</li></ul>
        <div class="go"><span>${map.alerts.length} active alert${map.alerts.length === 1 ? "" : "s"} · ${districts} districts</span><span class="arrow">${icon("right")}</span></div>
      </a>
    </div>
    <p class="note">There is no login yet, so anyone can open any view.</p>
  </div>` });
}

async function renderFarmerPicker() {
  screen = {};
  const farmers = await api("/api/farmers");
  shell({ bare: true, main: `<div class="chooser">
    <a class="back" href="#/">${icon("back")} All roles</a>
    <h1 style="margin-top:18px">Which farmer are you?</h1>
    <p class="lead">Pick your name to see your messages and animals.</p>
    <div class="people">${farmers.map(f => `<a class="person" href="#/farmer/${f.id}">
      <div class="initials">${esc(initials(f.name))}</div>
      <div><b>${esc(f.name || "New farmer")}</b><div class="m">${esc([f.village, f.district].filter(Boolean).join(", ") || "Location not shared")}</div>
      <div class="badges"><span class="badge">${f.animal_count} animals</span><span class="badge">${f.sent_count} sent</span></div></div>
    </a>`).join("")}</div>
  </div>` });
}

async function renderDoctorPicker() {
  screen = {};
  const doctors = await api("/api/doctors");
  if (doctors.length === 1) { location.replace(`#/doctor/${doctors[0].id}`); return; }
  const byDistrict = {};
  doctors.forEach(d => (byDistrict[d.district] ||= []).push(d));
  shell({ bare: true, main: `<div class="chooser">
    <a class="back" href="#/">${icon("back")} All roles</a>
    <h1 style="margin-top:18px">Which doctor are you?</h1>
    <p class="lead">Each doctor sees only the cases sent to their vet hospital.</p>
    ${Object.entries(byDistrict).map(([dist, ds]) => `<h2 style="margin:24px 0 12px">${esc(dist)}</h2>
      <div class="people">${ds.map(d => `<a class="person" href="#/doctor/${d.id}">
        <div class="initials">${esc(initials(d.doctor_name))}</div>
        <div><b>${esc(d.doctor_name || "Doctor")}</b><div class="m">${esc(hospLabel(d))}</div>
        <div class="badges">${d.red_count ? `<span class="badge red">${d.red_count} red</span>` : ""}<span class="badge">${d.open_count || 0} open</span></div></div>
      </a>`).join("")}</div>`).join("")}
  </div>` });
}

/* ------------------------------------------------------------------ farmer views */

function farmerNav(f, active) {
  const base = `#/farmer/${f.id}`;
  return {
    who: { name: f.name || "Farmer", role: [f.village, f.district].filter(Boolean).join(", ") || "Farmer" },
    active,
    nav: [
      { key: "chat", href: base, icon: "message", label: "Conversations" },
      { key: "log", href: `${base}/log`, icon: "clock", label: "Message log" },
      { key: "animals", href: `${base}/animals`, icon: "paw", label: "My animals" },
      { key: "cases", href: `${base}/cases`, icon: "clipboard", label: "My cases" },
    ],
  };
}

async function renderFarmerLog(fid) {
  const [f, st] = await Promise.all([api(`/api/farmers/${fid}`), getStatus()]);
  screen = {};
  const base = `#/farmer/${f.id}`;
  const sent = f.messages.filter(m => m.direction === "in");
  const count = k => sent.filter(m => m.kind === k).length;
  shell({ ...farmerNav(f, "log"),
    main: `
      <div class="page-title"><div><h1>Message log</h1>
        <div class="sub">Everything you said to PashuVaani, and every reply, newest first.</div></div></div>
      ${logFilters("farmer")}
      <div class="list">${messageLog(f.messages, { perspective: "farmer", caseHref: id => `${base}/case/${id}` })}</div>`,
    side: `
      <div><h2 style="margin-bottom:12px">What you sent</h2>
        <div class="tiles">
          <div class="tile"><span class="em">🎙️</span><b>${count("audio")}</b><span>voice notes</span></div>
          <div class="tile"><span class="em">💬</span><b>${count("text")}</b><span>texts</span></div>
          <div class="tile"><span class="em">📷</span><b>${count("image")}</b><span>photos</span></div>
          <div class="tile"><span class="em">📍</span><b>${count("location")}</b><span>locations</span></div>
          <div class="tile"><span class="em">↩️</span><b>${f.messages.length - sent.length}</b><span>replies</span></div>
          <div class="tile"><span class="em">📋</span><b>${f.cases.length}</b><span>cases</span></div>
        </div></div>
      <div class="card flat small muted">Every message is saved as it arrives, with what PashuVaani heard and its English translation, so the vet sees exactly what you said.</div>` });
  bindLog(f.messages);
}

async function renderFarmerAnimals(fid, staffBase) {
  const f = await api(`/api/farmers/${fid}`);
  const base = staffBase || `#/farmer/${f.id}`;
  screen = staffBase ? { view: "farmer", farmer_id: f.id, farmer_name: f.name } : {};
  const named = f.animals.filter(a => a.name);
  const groups = f.animals.filter(a => !a.name);
  const bySpecies = {};
  f.animals.forEach(a => { bySpecies[a.species] = (bySpecies[a.species] || 0) + (a.count || 1); });
  const animalRow = a => {
    const s = sp(a.species);
    const caring = a.last_status && OPEN.has(a.last_status);
    return `<div class="li"><span style="font-size:28px">${s[0]}</span>
      <div class="grow"><div class="v">${esc(a.name || `${a.count} ${a.count === 1 ? s[1].toLowerCase() : s[2].toLowerCase()}`)}</div>
      <div class="k">${a.name ? esc(s[1]) : "Herd count, unnamed"}${a.last_condition ? ` · last: ${esc(a.last_condition)}` : ""}</div></div>
      ${caring ? badge(a.last_urgency) : `<span class="badge green">${icon("check")} Healthy</span>`}
      ${a.last_case_id ? `<a class="btn icon-only" href="${base}/case/${a.last_case_id}" aria-label="Open last case">${icon("right")}</a>` : ""}</div>`;
  };
  const main = `
    <div class="page-title"><div><h1>${staffBase ? esc(firstName(f.name)) + "'s animals" : "My animals"}</h1>
      <div class="sub">${herdTotal(f.animals)} animals. PashuVaani's agent adds them from voice notes: a named animal ("my cow Gauri") or a count ("I have 6 goats").</div></div></div>
    <section><h2 style="margin-bottom:12px">Named animals</h2>
      <div class="list-card">${named.map(animalRow).join("") || `<div class="empty">No named animals yet.</div>`}</div></section>
    <section><h2 style="margin-bottom:12px">Herd counts</h2>
      <div class="list-card">${groups.map(animalRow).join("") || `<div class="empty">No herd counts yet.</div>`}</div></section>`;
  const side = `<div><h2 style="margin-bottom:12px">By species</h2><div class="tiles">
      ${Object.entries(bySpecies).map(([k, n]) => `<div class="tile"><span class="em">${sp(k)[0]}</span><b>${n}</b><span>${esc(n === 1 ? sp(k)[1] : sp(k)[2])}</span></div>`).join("")}
    </div></div>`;
  if (staffBase) return { f, main, side };
  shell({ ...farmerNav(f, "animals"), main, side });
}

async function renderFarmerCases(fid) {
  const f = await api(`/api/farmers/${fid}`);
  screen = {};
  const base = `#/farmer/${f.id}`;
  shell({ ...farmerNav(f, "cases"),
    main: `<div class="page-title"><div><h1>My cases</h1><div class="sub">Each time you asked about a sick animal.</div></div></div>
      <div class="list">${f.cases.filter(c => c.status !== "info").map(c => caseCard(c, `${base}/case/${c.id}`, { showFarmer: false, call: false })).join("") || `<div class="empty">No cases yet.</div>`}</div>`,
    side: myVet(f) ? `<div><h2 style="margin-bottom:12px">Need help now?</h2>
      <div class="list"><a class="btn call" href="${tel(myVet(f).phone)}">${icon("phone")} Call ${esc(myVet(f).name || "your vet")}</a>
      <a class="btn" href="tel:1962">${icon("phone")} Animal ambulance 1962</a></div></div>` : "" });
}

/* ------------------------------------------------------------------ case detail (all roles) */

async function renderCase(cid, ctx) {
  const c = await api(`/api/cases/${cid}`);
  if (ctx.role !== "farmer") screen = { view: "case", case_id: c.id, farmer_id: c.farmer_id, farmer_name: c.farmer_name, vet_id: ctx.vetId };
  else screen = {};
  const fa = Array.isArray(c.first_aid) ? c.first_aid : [];
  const vet = c.nearest_vet;
  const farmerHref = ctx.role === "farmer" ? `#/farmer/${c.farmer_id}` : `${ctx.base}/farmer/${c.farmer_id}`;
  const main = `
    <a class="back" href="${ctx.backHref}">${icon("back")} ${esc(ctx.backLabel)}</a>
    <div class="hero ${esc(c.urgency || "")}">
      <div><div class="label">Case #${c.id} · ${esc(animalLabel(c))}${ctx.role !== "farmer" ? ` · <a href="${farmerHref}" style="text-decoration:underline">${esc(c.farmer_name)}</a>` : ""}</div>
        <div class="title">${esc(c.condition_en || "Being assessed…")}</div>
        ${c.condition_local ? `<div class="local muted" style="margin-top:6px">${esc(c.condition_local)}</div>` : ""}</div>
      <div class="art" aria-hidden="true">${sp(c.species)[0]}</div>
      <div class="bar"><span>${icon("pulse")} ${esc(URG[c.urgency] || "Not triaged yet")}</span>
        <span>${icon("clipboard")} ${esc(STATUS[c.status] || c.status)}</span>
        <span>${icon("pin")} ${esc([c.village, c.district].filter(Boolean).join(", ") || "No location")}</span>
        <span>${icon("calendar")} ${fmtDate(c.created_at)}</span></div>
    </div>
    <div class="card facts">
      ${c.facts_en ? `<div class="row"><span>Facts confirmed</span><span>${esc(c.facts_en)}</span></div>` : ""}
      ${Array.isArray(c.symptoms_en) && c.symptoms_en.length ? `<div class="row"><span>Symptoms</span><span>${esc(c.symptoms_en.join(", "))}</span></div>` : ""}
      ${c.animals_affected > 1 ? `<div class="row"><span>Animals sick</span><span>${c.animals_affected}</span></div>` : ""}
      ${c.reportable_disease ? `<div class="row"><span>Reportable</span><span><span class="badge alert">${icon("alert")} Suspected ${esc(DISEASE[c.reportable_disease])}</span></span></div>` : ""}
      ${fa.length ? `<div class="row"><span>First aid given</span><ol class="steps">${fa.map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>` : ""}
      ${c.outcome ? `<div class="row"><span>2-day check-in</span><span>${esc(c.outcome)}</span></div>` : ""}
    </div>
    ${ctx.role === "farmer"
      ? `<section><div class="section-head"><h2>Conversation</h2><a class="small muted" href="#/farmer/${c.farmer_id}/c/${c.id}">Open in chat</a></div>
          <div class="chat-box"><div class="chat">${bubbles(c.messages.slice().sort((a, b) => a.created_at - b.created_at), { doctorName: c.doctor_name || "Doctor" })}</div></div></section>`
      : `<section><div class="section-head"><h2>Conversation</h2>
            <div class="chips" role="tablist" aria-label="Conversation language">
              <button class="chip" role="tab" data-chatlang="en">English</button>
              <button class="chip" role="tab" data-chatlang="orig">${esc(LANG_NAME[c.language] || "Original")} (original)</button></div></div>
          <div class="chat-box" id="case-chat"><div class="chat"></div></div>
          ${(c.notes || []).length ? `<div class="notes-inline">${c.notes.map(n => noteItem(n, false)).join("")}</div>` : ""}
          ${ctx.role === "doctor" ? replyComposer(c) : ""}</section>`}`;
  const side = `
    ${ctx.role === "doctor" ? commandBox('Try "play the last voice note" or "call the farmer"') : ""}
    ${vet ? `<div><h2 style="margin-bottom:12px">Sent to</h2><div class="card">
      <div class="tiny">Doctor</div><b>${esc(c.doctor_name || vet.doctor_name || "Vet doctor")}</b>
      ${vet.phone ? `<div class="small muted">${esc(vet.phone)}${vet.distance_km != null ? ` · ${esc(vet.distance_km)} km from farmer` : ""}</div>` : ""}</div></div>` : ""}
    ${ctx.role !== "farmer" ? `<div><h2 style="margin-bottom:12px">Farmer</h2><div class="card" style="display:flex;gap:12px;align-items:center">
        <div class="initials">${esc(initials(c.farmer_name))}</div><div><b>${esc(c.farmer_name || "Farmer")}</b><div class="small muted">${esc(c.farmer_phone || "No phone shared")}</div></div></div></div>
      <div class="list">
        ${c.farmer_phone ? `<a class="btn call" href="${tel(c.farmer_phone)}">${icon("phone")} Call farmer</a>` : ""}
        <a class="btn" href="${farmerHref}">${icon("user")} Farmer profile & log</a>
        ${c.needs_human ? `<button class="btn" data-clear-human>${icon("check")} I contacted the farmer</button>` : ""}
        ${c.status !== "closed" ? `<button class="btn dark" data-close>Mark case closed</button>` : ""}
      </div>` : `<div class="list"><a class="btn" href="tel:1962">${icon("phone")} Animal ambulance 1962</a></div>`}`;
  shell({ ...ctx.navData, main, side });
  bindNotes();
  const cc = $("#case-chat");
  let chatMode = "en";
  const drawChat = (mode) => {   // English by default; the doctor's choice is remembered
    chatMode = mode;
    try { localStorage.setItem("pv-chat-lang", mode); } catch { /* private mode */ }
    app.querySelectorAll("[data-chatlang]").forEach(b => b.setAttribute("aria-selected", b.dataset.chatlang === mode));
    app.querySelectorAll("[data-chatlang]").forEach(b => b.setAttribute("aria-pressed", b.dataset.chatlang === mode));
    cc.querySelector(".chat").innerHTML = bubbles(c.messages.slice().sort((a, b) => a.created_at - b.created_at),
      { perspective: "doctor", farmerName: c.farmer_name || "Farmer", doctorName: c.doctor_name || "Doctor", english: mode === "en" })
      || `<div class="empty">No messages yet.</div>`;
    bindPlays(c.messages);
    cc.scrollTop = cc.scrollHeight;
    cc.querySelectorAll("img").forEach(img => img.complete || img.addEventListener("load", () => { cc.scrollTop = cc.scrollHeight; }, { once: true }));
  };
  if (cc) {
    let mode = "en";
    try { mode = localStorage.getItem("pv-chat-lang") === "orig" ? "orig" : "en"; } catch { /* default English */ }
    app.querySelectorAll("[data-chatlang]").forEach(b => b.addEventListener("click", () => drawChat(b.dataset.chatlang)));
    drawChat(mode);
  } else bindPlays(c.messages);
  const refreshChat = async () => {
    const fresh = await api(`/api/cases/${c.id}`);
    c.messages = fresh.messages;
    if (cc) drawChat(chatMode);
  };
  if (ctx.role === "doctor") {
    bindReply(c, refreshChat);
    // new farmer messages and "seen" receipts appear without a refresh (cheap check, full load only on change)
    let sig = JSON.stringify(c.messages.map(m => [m.id, m.read_at || null]));
    chatPoll = setInterval(async () => {
      if (document.hidden || $("#reply-mic")?.classList.contains("busy")) return;
      try {
        const st = await api(`/api/cases/${c.id}/state`);
        const now = JSON.stringify(st.messages.map(([id, r]) => [id, r || null]));
        if (now !== sig) { sig = now; await refreshChat(); }
      } catch { /* offline for a moment */ }
    }, 6000);
  }
  bindCommands();
  app.querySelector("[data-close]")?.addEventListener("click", async () => { await patch(c.id, { status: "closed", needs_human: false }); route(); });
  app.querySelector("[data-clear-human]")?.addEventListener("click", async () => { await patch(c.id, { needs_human: false }); route(); });
}

function replyComposer(c) {
  const lang = LANG_NAME[c.language] || "their language";
  return `<div class="composer-wrap reply-wrap">
    <div class="composer-status" id="reply-hint">Reply to ${esc(c.farmer_name || "the farmer")}: tap the mic and speak, or type. Check the words, then Send. PashuVaani puts it into ${esc(lang)} for them.</div>
    <form class="composer" id="reply-form" autocomplete="off">
      <input name="q" placeholder="Write to ${esc(c.farmer_name || "the farmer")}, or tap the mic…" aria-label="Reply to the farmer">
      <button type="submit" class="c-btn send" aria-label="Send reply">${icon("send")}</button>
      <button type="button" class="mic-btn" id="reply-mic" aria-label="Record a voice reply" aria-pressed="false">${icon("mic")}</button>
    </form></div>`;
}

// The doctor speaks; the words appear in the box as he talks. He checks or edits them, then taps Send.
// The voice note goes too, so the farmer hears the doctor's own voice as well as the words in their language.
function bindReply(c, refreshChat) {
  const form = $("#reply-form"), mic = $("#reply-mic"), hint = $("#reply-hint");
  if (!form) return;
  const input = form.q;
  const who = c.farmer_name || "the farmer";
  let voice = null;   // the recorded voice note, waiting for Send
  const update = () => form.classList.toggle("has-text", !!input.value.trim() || !!voice);
  input.addEventListener("input", update);

  let rec = null, recDone = null;
  mic.addEventListener("click", () => {
    const starting = !(recorder && recorder.state === "recording");
    if (starting) {
      voice = null;
      const before = input.value.trim() ? `${input.value.trim()} ` : "";
      if (SR) {
        rec = new SR();
        rec.lang = (navigator.language || "").toLowerCase().startsWith("hi") ? "hi-IN" : "en-IN";
        rec.interimResults = true;
        rec.continuous = true;
        let finals = "";
        rec.onresult = e => {
          let interim = "";
          for (let i = e.resultIndex; i < e.results.length; i++) {
            if (e.results[i].isFinal) finals += e.results[i][0].transcript + " ";
            else interim += e.results[i][0].transcript;
          }
          input.value = (before + finals + interim).replace(/\s+/g, " ").trimStart();
          update();
        };
        recDone = new Promise(res => { rec.onend = res; rec.onerror = res; });
        try { rec.start(); } catch { rec = null; }
      }
    } else if (rec) {
      try { rec.stop(); } catch { /* already stopped */ }
    }
    toggleRecording(mic, hint, async blob => {
      if (rec) await Promise.race([recDone, new Promise(r => setTimeout(r, 1500))]);
      rec = null;
      voice = blob;
      update();
      hint.textContent = input.value.trim()
        ? `Check the words, change anything if needed, then tap Send to ${who}.`
        : "Voice note recorded. Tap Send; PashuVaani will write it down and translate it.";
      input.focus();
    }, "Listening… speak, then tap the mic again to stop", 120);
  });

  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (recorder && recorder.state === "recording") return;   // stop the recording first
    const text = input.value.trim();
    if (!text && !voice) return;
    const fd = new FormData();
    if (text) fd.append("text", text);
    if (voice) fd.append("audio", voice, voice.type.includes("ogg") ? "reply.ogg" : voice.type.includes("mp4") ? "reply.m4a" : "reply.webm");
    // show it in the chat straight away
    const chat = $("#case-chat .chat");
    if (chat) {
      chat.querySelector(".empty")?.remove();
      chat.insertAdjacentHTML("beforeend", `<div class="bub me pending"><div>${esc(text || "🎙️ Voice note")}</div>
        <div class="meta">You, to the farmer · now</div><div class="receipt">Sending to ${esc(who)}…</div></div>`);
      const cc = $("#case-chat"); cc.scrollTop = cc.scrollHeight;
    }
    input.value = ""; voice = null; update();
    mic.classList.add("busy");
    hint.textContent = `Sending… PashuVaani is putting it into ${LANG_NAME[c.language] || "the farmer's language"}`;
    try {
      await api(`/api/cases/${c.id}/reply`, { method: "POST", body: fd });
      await refreshChat();
      hint.textContent = `✓ Sent to ${who}. They are told about it when they open PashuVaani; you will see ✓✓ Seen here.`;
    } catch (err) {
      console.error(err);
      app.querySelectorAll("#case-chat .pending").forEach(el => el.remove());
      input.value = text; update();
      hint.textContent = "Could not send. Your text is back in the box; please try again.";
    } finally { mic.classList.remove("busy"); }
  });
}

function noteItem(n, withFarmer = true) {
  return `<div class="note ${n.read_at ? "read" : ""}">
    <div class="note-head">📝 <b>${withFarmer ? `Note from ${esc(n.farmer_name || "a farmer")}` : "Note for you"}</b> · ${ago(n.created_at)}
      ${n.case_id && withFarmer ? `<a class="badge" href="${location.hash.split("/").slice(0, 3).join("/")}/case/${n.case_id}">Case #${n.case_id}</a>` : ""}
      ${n.read_at ? "" : `<button class="play" data-read-note="${n.id}">${icon("check")} Mark read</button>`}</div>
    <div>${esc(n.text_en || n.text)}</div>
    ${n.text_en && n.text !== n.text_en ? `<div class="en">${esc(n.text)}</div>` : ""}
  </div>`;
}

function bindNotes() {
  app.querySelectorAll("[data-read-note]").forEach(b => b.addEventListener("click", async () => {
    await api(`/api/notes/${b.dataset.readNote}/read`, { method: "POST" });
    b.closest(".note").classList.add("read");
    b.remove();
  }));
}

/* ------------------------------------------------------------------ doctor views */

function doctorNav(d, active) {
  const base = `#/doctor/${d.id}`;
  return {
    who: { name: d.doctor_name || "Doctor", role: hospLabel(d) },
    active,
    nav: [
      { key: "home", href: base, icon: "home", label: "Dashboard" },
      { key: "cases", href: `${base}/cases`, icon: "clipboard", label: "My cases" },
      { key: "attention", href: `${base}/cases?needs_human=1`, icon: "phone", label: "Call back", count: d.stats.needs_human },
      { key: "map", href: `${base}/map`, icon: "map", label: "My area map" },
    ],
  };
}

async function renderDoctorHome(vid) {
  const [d, cases, alerts, notes] = await Promise.all([api(`/api/doctors/${vid}`), api(`/api/cases?vet_id=${vid}&open_only=true`),
    api("/api/alerts"), api(`/api/notes?vet_id=${vid}`)]);
  screen = { view: "cases", vet_id: d.id };
  const base = `#/doctor/${d.id}`;
  const top = cases[0];
  const callBack = cases.filter(c => c.needs_human);
  const myAlerts = d.district ? alerts.filter(a => a.district === d.district) : alerts;
  const hero = top ? `<a class="hero ${esc(top.urgency || "")}" href="${base}/case/${top.id}">
      <div><div class="label">Most urgent case · ${esc(top.farmer_name)}</div>
        <div class="title">${esc(top.condition_en || "Being assessed…")}</div>
        <div class="small muted" style="margin-top:6px">${esc(animalLabel(top))} · ${esc(top.village || "")}</div></div>
      <div class="art" aria-hidden="true">${sp(top.species)[0]}</div>
      <div class="bar"><span>${icon("clock")} ${ago(top.created_at)}</span><span>${icon("pulse")} ${esc(URG[top.urgency] || "Not triaged")}</span>
        <span>${icon("phone")} ${esc(top.farmer_phone || "no phone")}</span></div></a>`
    : `<div class="hero green"><div><div class="label">All clear</div><div class="title">No open cases sent to you right now.</div></div><div class="art">✅</div></div>`;
  shell({ ...doctorNav(d, "home"),
    main: `
      <div class="page-title"><div><h1>Welcome, ${esc(d.doctor_name || "Doctor")}</h1>
        <div class="sub">Every case the farmers report reaches you here, most urgent first.</div></div></div>
      ${await alertCards(myAlerts, `#/doctor/${d.id}/map`)}
      ${hero}
      <div class="quick">
        <a class="qa danger" href="${base}/cases?urgency=red"><span class="circle">${icon("alert")}</span>Red cases</a>
        <a class="qa" href="${base}/cases?needs_human=1"><span class="circle">${icon("phone")}</span>Call back</a>
        <a class="qa" href="${base}/cases?days=1&open_only=false"><span class="circle">${icon("calendar")}</span>Today</a>
        <a class="qa" href="${base}/cases"><span class="circle">${icon("clipboard")}</span>All open</a>
        <a class="qa" href="${base}/map"><span class="circle">${icon("map")}</span>Map</a>
      </div>
      <div class="stats">
        <div class="stat red"><span>Red this week</span><b>${d.stats.week.red}</b></div>
        <div class="stat yellow"><span>Yellow this week</span><b>${d.stats.week.yellow}</b></div>
        <div class="stat green"><span>Green this week</span><b>${d.stats.week.green}</b></div>
        <div class="stat"><span>Open cases</span><b>${d.stats.open}</b></div>
      </div>
      <section><div class="section-head"><h2>Open cases sent to you</h2><a class="small muted" href="${base}/cases?open_only=false">All cases</a></div>
        <div class="list">${cases.map(c => caseCard(c, `${base}/case/${c.id}`)).join("") || `<div class="empty">No open cases.</div>`}</div></section>`,
    side: `
      ${commandBox('Try "show red cases this week" or "play the farmer\'s last voice note"')}
      <div><div class="section-head"><h2>Notes from farmers</h2>${notes.filter(n => !n.read_at).length ? `<span class="badge red">${notes.filter(n => !n.read_at).length} new</span>` : ""}</div>
        <div class="list">${notes.slice(0, 6).map(n => noteItem(n)).join("") || `<div class="empty" style="padding:14px">No notes yet. Farmers can say "tell the doctor…".</div>`}</div></div>
      <div><h2 style="margin-bottom:12px">Call back queue</h2>
        <div class="list-card">${callBack.map(c => `<a class="li" href="${base}/case/${c.id}"><span class="dotcol"><span class="dot ${esc(c.urgency)}"></span></span>
          <div class="grow"><div class="k">${esc(c.village || "")} · ${ago(c.created_at)}</div><div class="v">${esc(c.farmer_name)}</div></div>
          ${icon("right")}</a>`).join("") || `<div class="empty" style="margin:10px 0">Nobody waiting.</div>`}</div></div>
      <div class="mini-stats">
        <div class="stat"><span>Waiting</span><b>${d.stats.needs_human}</b></div>
        <div class="stat"><span>Open</span><b>${d.stats.open}</b></div>
        <div class="stat"><span>Cases</span><b>${cases.length}</b></div>
      </div>` });
  bindNotes();
  bindCommands();
}

function filterChips(baseHref, q) {
  const chip = (label, key, val) => {
    const on = q.get(key) === String(val);
    const nq = new URLSearchParams(q); on ? nq.delete(key) : nq.set(key, val);
    return `<a class="chip" aria-pressed="${on}" href="${baseHref}?${nq}">${label}</a>`;
  };
  return `<div class="chips">${chip("Open only", "open_only", "true")} ${chip("Red", "urgency", "red")} ${chip("Yellow", "urgency", "yellow")}
    ${chip("Green", "urgency", "green")} ${chip("Today", "days", 1)} ${chip("This week", "days", 7)} ${chip("Call back", "needs_human", 1)}</div>`;
}

async function casesFor(params, extra = {}) {
  const q = new URLSearchParams(params);
  if (!q.has("open_only")) q.set("open_only", "true");
  const apiQ = new URLSearchParams(q);
  apiQ.delete("needs_human");
  Object.entries(extra).forEach(([k, v]) => apiQ.set(k, v));
  let cases = await api(`/api/cases?${apiQ}`);
  if (q.get("needs_human") === "1") cases = cases.filter(c => c.needs_human);
  return { q, cases };
}

async function renderDoctorCases(vid, params) {
  const d = await api(`/api/doctors/${vid}`);
  const base = `#/doctor/${d.id}`;
  const { q, cases } = await casesFor(params, { vet_id: d.id });
  screen = { view: "cases", vet_id: d.id };
  shell({ ...doctorNav(d, q.get("needs_human") === "1" ? "attention" : "cases"),
    main: `<div class="page-title"><div><h1>${q.get("needs_human") === "1" ? "Call back" : "My cases"}</h1>
        <div class="sub">${cases.length} case${cases.length === 1 ? "" : "s"} sent to you, most urgent first.</div></div></div>
      ${filterChips(`${base}/cases`, q)}
      <div class="list">${cases.map(c => caseCard(c, `${base}/case/${c.id}`)).join("") || `<div class="empty">No cases match.</div>`}</div>`,
    side: commandBox('Try "show yellow cases today"') });
  bindCommands();
}

async function renderStaffFarmer(fid, base, navData, vetId) {
  const [{ f, main: herdMain, side: herdSide }] = await Promise.all([renderFarmerAnimals(fid, base)]);
  screen = { view: "farmer", farmer_id: f.id, farmer_name: f.name, vet_id: vetId };
  shell({ ...navData,
    main: `<a class="back" href="javascript:history.back()">${icon("back")} Back</a>
      <div class="page-title"><div><h1>${esc(f.name || "Farmer")}</h1>
        <div class="sub">${esc([f.village, f.district, f.state].filter(Boolean).join(", ") || "Location not shared")} · speaks ${esc(f.language_name || "—")}</div></div>
        ${f.phone ? `<a class="btn call" href="${tel(f.phone)}">${icon("phone")} Call ${esc(firstName(f.name))}</a>` : ""}</div>
      <section><div class="section-head"><h2>Cases</h2></div>
        <div class="list">${f.cases.filter(c => c.status !== "info" && (!vetId || c.vet_hospital_id === vetId)).map(c => caseCard(c, `${base}/case/${c.id}`, { showFarmer: false })).join("") || `<div class="empty">No cases${vetId ? " sent to you" : ""}.</div>`}</div></section>
      <section><div class="section-head"><h2>Message log</h2></div>${logFilters("staff")}
        <div class="list" style="margin-top:12px">${messageLog(f.messages, { farmerName: firstName(f.name), caseHref: id => `${base}/case/${id}` })}</div></section>`,
    side: `${vetId ? commandBox('Try "play the farmer\'s last voice note"') : ""}
      <div><h2 style="margin-bottom:12px">Herd · ${herdTotal(f.animals)} animals</h2>${herdTiles(f.animals, id => `${base}/case/${id}`)}</div>${herdSide}` });
  bindLog(f.messages);
  bindCommands();
}

/* ------------------------------------------------------------------ map (district + doctor) */

async function renderMapPage({ navData, base, vetId, params, title, sub }) {
  const data = await api("/api/map?days=30");
  let cases = data.cases;
  if (vetId) cases = cases.filter(c => c.vet_hospital_id === vetId);
  const district = params.get("district");
  if (district) cases = cases.filter(c => (c.district || "").toLowerCase() === district.toLowerCase());
  screen = { view: "map", vet_id: vetId };
  const districts = {};
  data.cases.forEach(c => {
    const d = (districts[c.district || "Unknown"] ||= { red: 0, yellow: 0, green: 0, total: 0, reportable: 0 });
    d.total++; if (c.urgency) d[c.urgency]++; if (c.reportable_disease) d.reportable++;
  });
  const chips = `<div class="chips"><a class="chip" aria-pressed="${!district}" href="${base}${vetId ? "/map" : ""}">All districts</a>
    ${Object.keys(districts).sort().map(n => `<a class="chip" aria-pressed="${district === n}" href="${base}${vetId ? "/map" : ""}?district=${encodeURIComponent(n)}">${esc(n)}</a>`).join("")}</div>`;
  const reportable = cases.filter(c => c.reportable_disease);
  shell({ ...navData,
    main: `
      <div class="page-title"><div><h1>${esc(title)}</h1><div class="sub">${esc(sub)}</div></div></div>
      ${await alertCards(data.alerts, `${base}${vetId ? "/map" : ""}?focus=alerts`)}
      ${vetId ? "" : chips}
      <div class="map-card"><div id="map" role="application" aria-label="Map of cases"></div>
        <div class="legend"><span><span class="dot red"></span>Red</span><span><span class="dot yellow"></span>Yellow</span><span><span class="dot green"></span>Green</span>
          <span>▢ vet hospital</span><span>◯ outbreak zone (10 km)</span><span>Bigger dot = reportable disease</span></div></div>
      ${vetId ? "" : `<div class="stats">${Object.entries(districts).sort().map(([n, d]) => `<a class="stat" href="${base}?district=${encodeURIComponent(n)}">
        <span>${esc(n)}</span><b>${d.total}</b><span><span class="dot red"></span> ${d.red} · <span class="dot yellow"></span> ${d.yellow} · <span class="dot green"></span> ${d.green}</span></a>`).join("")}
        <div class="stat"><span>Reportable cases</span><b>${data.cases.filter(c => c.reportable_disease).length}</b><span>last 30 days</span></div></div>`}`,
    side: `
      ${vetId ? commandBox('Try "show red cases"') : busiestAreas(cases)}
      <div><h2 style="margin-bottom:12px">Reportable diseases</h2>
        <div class="list-card">${reportable.map(c => `<a class="li" href="${base}/case/${c.id}"><span class="dotcol"><span class="dot ${esc(c.urgency)}"></span></span>
          <div class="grow"><div class="k">${esc(c.village || "")}, ${esc(c.district || "")} · ${ago(c.created_at)}</div><div class="v">${esc(DISEASE[c.reportable_disease])}</div>
          <div class="k">${esc(c.farmer_name)} · ${esc(animalLabel(c))}</div></div></a>`).join("") || `<div class="empty" style="margin:10px 0">None in this area.</div>`}</div></div>` });
  bindCommands();

  if (mapInstance) { mapInstance.remove(); mapInstance = null; }
  mapInstance = L.map("map", { zoomControl: true, scrollWheelZoom: false });
  // the mouse wheel scrolls the page until the map is clicked
  mapInstance.on("click focus", () => mapInstance.scrollWheelZoom.enable());
  mapInstance.on("mouseout", () => mapInstance.scrollWheelZoom.disable());
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 18, attribution: "© OpenStreetMap" }).addTo(mapInstance);
  const color = u => ({ red: "#d24848", yellow: "#e0a820", green: "#24895b" }[u] || "#888");
  const pts = [];
  cases.forEach(c => {
    pts.push([c.lat, c.lon]);
    L.circleMarker([c.lat, c.lon], { radius: c.reportable_disease ? 11 : 7, color: "#fff", weight: 2, fillColor: color(c.urgency), fillOpacity: .95 })
      .addTo(mapInstance)
      .bindPopup(`<b>${esc(c.condition_en || "")}</b><br>${esc(c.farmer_name)} · ${esc(animalLabel(c))}<br>${esc(c.doctor_name || "")}<br><a href="${base}/case/${c.id}">Open case</a>`);
  });
  data.hospitals.filter(h => h.lat != null && h.lon != null && (!vetId || h.id === vetId)).forEach(h => L.marker([h.lat, h.lon], {
    title: h.name,
    icon: L.divIcon({ className: "", html: '<div style="width:16px;height:16px;background:#fff;border:2px solid #5a5f94;border-radius:4px;font:bold 11px/12px Inter,sans-serif;color:#5a5f94;text-align:center">+</div>', iconSize: [16, 16] }),
  }).addTo(mapInstance).bindPopup(`<b>${esc(h.doctor_name || "")}</b><br>${esc(h.name)}<br>${esc(h.phone)}`));
  data.alerts.forEach(a => L.circle([a.center_lat, a.center_lon], { radius: 10000, color: "#d24848", weight: 2, fillOpacity: .07 })
    .addTo(mapInstance).bindPopup(`Outbreak alert: ${esc(a.disease_name)} (${a.case_ids.length} cases)`));
  if (params.get("focus") === "alerts" && data.alerts.length) mapInstance.setView([data.alerts[0].center_lat, data.alerts[0].center_lon], 11);
  else if (pts.length) mapInstance.fitBounds(pts, { padding: [30, 30], maxZoom: 12 });
  else mapInstance.setView([21, 79], 5);
}

function districtNav(active, alertCount) {
  return {
    who: { name: "District official", role: "Animal husbandry dept." },
    active,
    nav: [
      { key: "map", href: "#/district", icon: "map", label: "District map" },
      { key: "cases", href: "#/district/cases", icon: "clipboard", label: "All cases" },
      { key: "outbreaks", href: "#/district?focus=alerts", icon: "alert", label: "Outbreaks", count: alertCount },
    ],
  };
}

async function renderDistrictCases(params) {
  const [{ q, cases }, alerts] = await Promise.all([casesFor(params), api("/api/alerts")]);
  screen = { view: "cases" };
  shell({ ...districtNav("cases", alerts.length),
    main: `<div class="page-title"><div><h1>All cases</h1><div class="sub">${cases.length} cases across every district, most urgent first.</div></div></div>
      ${filterChips("#/district/cases", q)}
      <div class="list">${cases.map(c => caseCard(c, `#/district/case/${c.id}`)).join("") || `<div class="empty">No cases match.</div>`}</div>`,
    side: busiestAreas(cases) });
}

/* ------------------------------------------------------------------ router */

async function route() {
  const [path, qs] = location.hash.replace(/^#/, "").split("?");
  const params = new URLSearchParams(qs || "");
  const p = (path || "/").split("/").filter(Boolean);
  if (mapInstance) { mapInstance.remove(); mapInstance = null; }
  if (chatPoll) { clearInterval(chatPoll); chatPoll = null; }
  try {
    if (!p.length) await renderChooser();
    else if (p[0] === "farmers") await renderFarmerPicker();
    else if (p[0] === "doctors") await renderDoctorPicker();
    else if (p[0] === "farmer") {
      const fid = p[1];
      if (p[2] === "log") await renderFarmerLog(fid);
      else if (p[2] === "animals") await renderFarmerAnimals(fid);
      else if (p[2] === "cases") await renderFarmerCases(fid);
      else if (p[2] === "case") {
        const f = await api(`/api/farmers/${fid}`);
        await renderCase(p[3], { role: "farmer", navData: farmerNav(f, "cases"), backHref: `#/farmer/${fid}/cases`, backLabel: "My cases" });
      } else if (p[2] === "c") await renderFarmerChat(fid, p[3]);
      else if (p[2] === "new") {
        await api(`/api/farmers/${fid}/new-conversation`, { method: "POST" });
        talkState = { farmerId: null, note: "" };
        location.replace(`#/farmer/${fid}`);
        return;
      } else await renderFarmerChat(fid, null);
    } else if (p[0] === "doctor") {
      const vid = Number(p[1]);
      const base = `#/doctor/${vid}`;
      if (p[2] === "cases") await renderDoctorCases(vid, params);
      else if (p[2] === "case" || p[2] === "farmer" || p[2] === "map") {
        const d = await api(`/api/doctors/${vid}`);
        if (p[2] === "case") await renderCase(p[3], { role: "doctor", vetId: vid, base, navData: doctorNav(d, "cases"), backHref: `${base}/cases`, backLabel: "My cases" });
        else if (p[2] === "farmer") await renderStaffFarmer(p[3], base, doctorNav(d, "cases"), vid);
        else await renderMapPage({ navData: doctorNav(d, "map"), base, vetId: vid, params, title: "My area", sub: "Your cases from the last 30 days where the farmer shared a location." });
      } else await renderDoctorHome(vid);
    } else if (p[0] === "district") {
      const alerts = p[1] ? await api("/api/alerts") : null;
      if (p[1] === "cases") await renderDistrictCases(params);
      else if (p[1] === "case") await renderCase(p[2], { role: "district", base: "#/district", navData: districtNav("cases", alerts.length), backHref: "javascript:history.back()", backLabel: "Back" });
      else if (p[1] === "farmer") await renderStaffFarmer(p[2], "#/district", districtNav("cases", alerts.length), null);
      else {
        const a = await api("/api/alerts");
        await renderMapPage({ navData: districtNav(params.get("focus") === "alerts" ? "outbreaks" : "map", a.length), base: "#/district", vetId: null, params,
          title: "District dashboard", sub: "Every case in the last 30 days. Reportable diseases are tracked for outbreaks." });
      }
    } else await renderChooser();
  } catch (e) {
    app.className = "frame bare";
    app.innerHTML = `<div class="chooser"><a class="back" href="#/">${icon("back")} Start again</a><div class="empty" style="margin-top:20px">Could not load: ${esc(e.message)}</div></div>`;
    console.error(e);
  }
  window.scrollTo(0, 0);
  $("#view")?.focus({ preventScroll: true });
}
window.addEventListener("hashchange", route);

/* ------------------------------------------------------------------ voice commands (doctor + district) */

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

function staffBase() {
  const p = location.hash.replace(/^#\/?/, "").split("?")[0].split("/");
  return p[0] === "doctor" ? `#/doctor/${p[1]}` : "#/district";
}

async function applyResult(r) {
  feedback(r.transcript, r.speech);
  const v = r.view;
  const base = staffBase();
  const isDoctor = base.startsWith("#/doctor");
  if (v) {
    if (v.name === "farmer") await navigateTo(`${base}/farmer/${v.farmer_id}`);
    else if (v.name === "cases") {
      const q = new URLSearchParams();
      const f = v.filters || {};
      if (f.urgency && f.urgency !== "any") q.set("urgency", f.urgency);
      if (f.days) q.set("days", f.days);
      q.set("open_only", f.open_only ? "true" : "false");
      if (f.district && !isDoctor) q.set("district", f.district);
      await navigateTo(`${base}/cases?${q}`);
    } else if (v.name === "case") await navigateTo(`${base}/case/${v.case_id}`);
    else if (v.name === "map") await navigateTo(isDoctor ? `${base}/map${v.focus ? "?focus=alerts" : ""}` : `#/district${v.focus ? "?focus=alerts" : ""}`);
    else if (v.name === "call") { window.location.href = tel(v.phone); }
  }
  const spoken = r.speech_audio_url ? await playAudio(r.speech_audio_url) : false;
  if (!spoken) speak(r.speech, r.speech_language);
  if (v && v.name === "play") {
    await navigateTo(v.case_id ? `${base}/case/${v.case_id}` : `${base}/farmer/${v.farmer_id}`);
    const el = document.getElementById(`msg-${v.message_id}`);
    if (el) { el.classList.add("playing"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    await new Promise(res => {
      if (spoken) player.addEventListener("ended", res, { once: true });
      else if ("speechSynthesis" in window) { const t = setInterval(() => { if (!speechSynthesis.speaking) { clearInterval(t); res(); } }, 200); }
      else res();
    });
    if (v.media_url) await playAudio(v.media_url);
    else speak(v.transcript, v.language);
  }
}

async function sendCommand({ blob, text }) {
  const fd = new FormData();
  if (blob) fd.append("audio", blob, blob.type.includes("ogg") ? "cmd.ogg" : blob.type.includes("mp4") ? "cmd.m4a" : "cmd.webm");
  if (text) fd.append("text", text);
  fd.append("screen", JSON.stringify(screen));
  $("#mic")?.classList.add("busy");
  try {
    await applyResult(await api("/api/voice/command", { method: "POST", body: fd }));
  } catch (e) {
    feedback("", "Sorry, something went wrong. Please try again.");
    speak("Sorry, something went wrong. Please try again.", "en");
    console.error(e);
  } finally {
    $("#mic")?.classList.remove("busy");
  }
}

let recorder = null, chunks = [], stopTimer = null;
async function toggleRecording(mic, hint, onBlob, listeningText, maxSeconds = 60) {
  if (recorder && recorder.state === "recording") { clearTimeout(stopTimer); recorder.stop(); return; }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { feedback("", "This browser cannot record. Please type instead."); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { noiseSuppression: true, echoCancellation: true } });
    const before = hint ? hint.textContent : "";
    recorder = new MediaRecorder(stream);
    chunks = [];
    recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
    recorder.onstop = () => {
      stream.getTracks().forEach(t => t.stop());
      mic.classList.remove("recording"); mic.setAttribute("aria-pressed", "false");
      if (hint) hint.textContent = before;
      const blob = new Blob(chunks, { type: recorder.mimeType });
      if (blob.size > 2000) onBlob(blob);
    };
    recorder.start();
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    player.pause();
    mic.classList.add("recording"); mic.setAttribute("aria-pressed", "true");
    if (hint) hint.textContent = listeningText;
    stopTimer = setTimeout(() => recorder.state === "recording" && recorder.stop(), maxSeconds * 1000);
  } catch {
    feedback("", "Please allow the microphone to speak.");
  }
}
function bindCommands() {
  const mic = $("#mic");
  mic?.addEventListener("click", () => toggleRecording(mic, $("#mic-hint"), blob => sendCommand({ blob }), "Listening… tap again to stop", 8));
  $("#cmd-form")?.addEventListener("submit", e => {
    e.preventDefault();
    const q = e.target.q.value.trim();
    if (q) { sendCommand({ text: q }); e.target.q.value = ""; }
  });
}

/* ------------------------------------------------------------------ boot: always start at the role chooser */

if (location.hash && location.hash !== "#/") history.replaceState(null, "", "#/");
route();
