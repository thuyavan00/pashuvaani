/* PashuVaani web app: three role views (farmer, doctor, district official), voice-controllable for staff. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const app = $("#app");
const player = $("#player");
const LANG_BCP47 = { hi: "hi-IN", bho: "hi-IN", mr: "mr-IN", kn: "kn-IN", ta: "ta-IN", te: "te-IN", bn: "bn-IN", or: "or-IN", en: "en-IN" };

/* ---------- interface language: one per role (farmer: Tamil, doctor and district: English by default).
   Every visible string goes through t(); translations live in /static/i18n/<lang>.json. N() only marks a
   string for translation (used in lookup tables, translated where it is shown). */
const N = s => s;
let UI = "en";
const DICT = {};
const ROLE_DEFAULT_LANG = { farmer: "ta", doctor: "en", district: "en" };
const UI_LANGS = { en: "English", ta: "தமிழ்", hi: "हिन्दी", bho: "भोजपुरी", mr: "मराठी", kn: "ಕನ್ನಡ", te: "తెలుగు", bn: "বাংলা", or: "ଓଡ଼ିଆ" };
function t(str, vars) {
  let out = (UI !== "en" && DICT[UI] && DICT[UI][str]) || str;
  if (vars) out = out.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
  return out;
}
const roleLang = role => {
  let v = null;
  try { v = localStorage.getItem(`pv-ui-${role}`); } catch { /* private mode */ }
  return UI_LANGS[v] ? v : ROLE_DEFAULT_LANG[role] || "en";
};
async function useLang(lang) {
  UI = UI_LANGS[lang] ? lang : "en";
  document.documentElement.lang = UI;
  if (UI !== "en" && !DICT[UI]) {
    try { DICT[UI] = await (await fetch(`/static/i18n/${UI}.json?v=85`)).json(); } catch { DICT[UI] = {}; }
  }
}
const locale = () => LANG_BCP47[UI] || "en-IN";
const roleOf = hash => {
  const p0 = hash.replace(/^#\/?/, "").split(/[/?]/)[0];
  return p0.startsWith("farmer") ? "farmer" : p0.startsWith("doctor") ? "doctor" : p0 === "district" ? "district" : null;
};
const english = () => UI === "en";

const hospLabel = d => (d.name && d.name !== d.doctor_name ? d.name : t("Veterinary doctor"));
const LANG_NAME = { hi: N("Hindi"), bho: N("Bhojpuri"), mr: N("Marathi"), kn: N("Kannada"), ta: N("Tamil"), te: N("Telugu"), bn: N("Bengali"), or: N("Odia"), en: N("English") };
const langName = code => (LANG_NAME[code] ? t(LANG_NAME[code]) : "");
const URG = { red: N("Emergency"), yellow: N("Vet within 24 h"), green: N("Home care") };
const STATUS = {
  gathering: N("Talking to farmer"), confirming: N("Confirming facts"), advised: N("Advised"), escalated: N("Needs a vet"),
  followup_sent: N("Check-in sent"), followup_same: N("No better"), worse: N("Got worse"), resolved: N("Recovered"), closed: N("Closed"),
  info: N("Message"),
};
const OPEN = new Set(["gathering", "confirming", "advised", "escalated", "followup_sent", "followup_same", "worse"]);
const DISEASE = { fmd: N("Foot-and-mouth"), lumpy_skin: N("Lumpy skin"), bird_flu: N("Bird flu"), ppr: N("PPR"), anthrax: N("Anthrax") };
const disease = k => (DISEASE[k] ? t(DISEASE[k]) : k || "");
const SPECIES = { cow: ["🐄", N("Cow"), N("Cows")], buffalo: ["🐃", N("Buffalo"), N("Buffaloes")], goat: ["🐐", N("Goat"), N("Goats")], sheep: ["🐑", N("Sheep"), N("Sheep")],
  pig: ["🐖", N("Pig"), N("Pigs")], poultry: ["🐔", N("Hen"), N("Poultry")], other: ["🐾", N("Animal"), N("Animals")], unknown: ["🐾", N("Animal"), N("Animals")] };
const KIND = { audio: ["mic", N("Voice note")], text: ["message", N("Text")], image: ["image", N("Photo")], location: ["pin", N("Location")] };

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
  village: '<path d="M2 21h20"/><path d="M4 21v-7l5-4 5 4v7"/><path d="M8 21v-3h2v3"/><path d="M17 21v-6"/><circle cx="17" cy="11" r="3.5"/>',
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
  if (s < 3600) return t("{n} min ago", { n: Math.max(1, Math.round(s / 60)) });
  if (s < 86400) return t("{n} h ago", { n: Math.round(s / 3600) });
  const d = Math.round(s / 86400);
  return d === 1 ? t("yesterday") : t("{n} days ago", { n: d });
}
const fmtDate = ts => new Date(ts * 1000).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short" });
const fmtTime = ts => new Date(ts * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
const firstName = n => (n || "").split(" ")[0];
const initials = n => (n || "?").replace(/^Dr\.?\s*/, "").split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
const sp = s => { const x = SPECIES[s] || SPECIES.other; return [x[0], t(x[1]), t(x[2])]; };
const tel = p => p ? `tel:${p.replace(/\s+/g, "")}` : null;

/* ---------- API keys a visitor of the public demo can bring (kept in this browser only, sent with each request) */
const KEY_STORE = { gemini: "pv-key-gemini", sarvam: "pv-key-sarvam" };
const myKey = k => { try { return localStorage.getItem(KEY_STORE[k]) || ""; } catch { return ""; } };

async function api(path, opts = {}) {
  const headers = new Headers(opts.headers || {});
  if (myKey("gemini")) headers.set("X-Gemini-Key", myKey("gemini"));
  if (myKey("sarvam")) headers.set("X-Sarvam-Key", myKey("sarvam"));
  const r = await fetch(path, { ...opts, headers });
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
      <nav class="nav" aria-label="${esc(t("Sections"))}">
        ${nav.map(n => `<a href="${n.href}" class="${n.key === active ? "active" : ""}" ${n.key === active ? 'aria-current="page"' : ""}>
          ${icon(n.icon)}<span>${esc(n.label)}</span>${n.count ? `<span class="count">${n.count}</span>` : ""}</a>`).join("")}
      </nav>
      ${extra || '<div class="spacer"></div>'}
      ${role0() ? `<button class="btn keys-btn" id="keys-btn" type="button">🔑 ${esc(t("API keys"))}</button>` : ""}
      ${langPicker()}
      <a class="btn switch" href="#/">${icon("swap")} ${esc(t("Switch role"))}</a>
    </aside>
    <main id="view" tabindex="-1">
      <div class="page ${side ? "" : "single"} ${pageClass ? `${pageClass}-page` : ""}">
        <div class="main-col">${demoNotice()}${main}</div>
        ${side ? `<aside class="side-panel">${side}</aside>` : ""}
      </div>
    </main>`;
}

function langPicker() {
  const role = roleOf(location.hash);
  if (!role) return "";
  return `<label class="lang-pick">🌐 <span>${esc(t("Language"))}</span>
    <select id="ui-lang" aria-label="${esc(t("Language"))}">${Object.entries(UI_LANGS).map(([k, v]) =>
      `<option value="${k}" ${k === UI ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`;
}
const role0 = () => roleOf(location.hash);
// On a public demo with no keys on the server and none added here, say so instead of failing quietly.
function demoNotice() {
  if (!status || status.ai) return "";
  return `<div class="demo-notice">${icon("alert")}<div class="grow"><b>${esc(t("Live demo"))}</b>
    ${esc(t("The app is running. Understanding messages and the voice replies need an API key: add a free Gemini key to try it."))}</div>
    <button class="btn dark" type="button" data-open-keys>${esc(t("Add API key"))}</button></div>`;
}

function openKeys() {
  const own = (status && status.own_keys) || {};
  const field = (k, label, ph, link, linkText) => `<label class="key-field"><span>${esc(label)}${own[k] ? ` <em class="muted">· ${esc(t("already set on the server"))}</em>` : ""}</span>
      <input name="${k}" type="password" autocomplete="off" spellcheck="false" placeholder="${esc(ph)}" value="${esc(myKey(k))}">
      <a href="${link}" target="_blank" rel="noopener">${esc(linkText)}</a></label>`;
  const d = document.createElement("dialog");
  d.className = "keys-dialog";
  d.innerHTML = `<form method="dialog">
      <h2>🔑 ${esc(t("API keys"))}</h2>
      <p class="muted">${esc(t("PashuVaani uses Gemini to understand the farmer and Sarvam for the Indian-language voice. Add your own keys to try the full app."))}</p>
      ${field("gemini", t("Gemini API key (needed)"), "AIza…", "https://aistudio.google.com/apikey", t("Get a free key from Google AI Studio"))}
      ${field("sarvam", t("Sarvam API key (optional, for the voice)"), "sk_…", "https://dashboard.sarvam.ai", t("Get a key from Sarvam"))}
      <p class="muted small">${esc(t("Your keys stay in this browser and are sent only with your own requests. They are never saved on the server."))}</p>
      <div class="row"><button class="btn" value="clear">${esc(t("Remove keys"))}</button><span class="grow"></span>
        <button class="btn" value="cancel">${esc(t("Cancel"))}</button><button class="btn dark" value="save">${esc(t("Save"))}</button></div>
    </form>`;
  document.body.append(d);
  d.addEventListener("close", () => {
    const v = d.returnValue;
    try {
      for (const k of Object.keys(KEY_STORE)) {
        const val = (d.querySelector(`input[name=${k}]`).value || "").trim();
        if (v === "clear" || (v === "save" && !val)) localStorage.removeItem(KEY_STORE[k]);
        else if (v === "save") localStorage.setItem(KEY_STORE[k], val);
      }
    } catch { /* private mode */ }
    d.remove();
    if (v === "save" || v === "clear") { status = null; route(); }
  });
  d.showModal();
}

function bindLangPicker() {
  $("#keys-btn")?.addEventListener("click", openKeys);
  document.querySelectorAll("[data-open-keys]").forEach(b => b.addEventListener("click", openKeys));
  $("#ui-lang")?.addEventListener("change", e => {
    const role = roleOf(location.hash);
    try { localStorage.setItem(`pv-ui-${role}`, e.target.value); } catch { /* private mode */ }
    route();
  });
}

const urg = u => (URG[u] ? t(URG[u]) : u || "");
const statusLabel = st => (STATUS[st] ? t(STATUS[st]) : st || "");
// A case's problem in the reader's language: English for English readers, else the farmer's words when we have them.
const conditionOf = c => (english() ? c.condition_en || c.condition_local : c.condition_local || c.condition_en) || t("Being assessed…");

function badge(u) { return u ? `<span class="badge ${esc(u)}"><span class="dot ${esc(u)}"></span>${esc(urg(u))}</span>` : `<span class="badge">${esc(t("Not triaged yet"))}</span>`; }

// An animal's name for the reader: English letters for English readers ("Celestine"), else as the farmer said it.
const nameOf = (name, nameEn) => (english() ? nameEn || name : name || nameEn) || "";
const animalTitle = a => nameOf(a.name, a.name_en) || `${a.count} ${a.count === 1 ? sp(a.species)[1] : sp(a.species)[2]}`;

function animalLabel(c) {
  const s = sp(c.species);
  const name = nameOf(c.animal_name, c.animal_name_en);
  return name ? `${name} (${s[1].toLocaleLowerCase()})` : (c.animals_affected > 1 ? `${c.animals_affected} ${s[2].toLocaleLowerCase()}` : s[1]);
}

// How a case ended, in the reader's language: the same reasons the doctor taps on Telegram.
const CLOSED_WHY = {
  recovered: N("Recovered"), referred: N("Referred to a clinic"), died: N("The animal died"),
  no_reply: N("No message for 7 days"), dashboard: N("Closed in the app"), test_reset: N("Closed"),
};
// labels the server sends for the check-in times (app/doctors.py FOLLOWUP_WHEN), listed so they get translated
N("In 1 hour"); N("Tomorrow"); N("In 3 days"); N("In 1 week"); N("In 2 min (test)");
const closedWhy = c => (c.status === "closed" ? t(CLOSED_WHY[c.closed_reason] || N("Closed")) : c.status === "resolved" ? t(N("Recovered")) : "");
const clock = ts => new Date(ts * 1000).toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function caseCard(c, href, { showFarmer = true, call = true } = {}) {
  const ended = !OPEN.has(c.status);
  return `<article class="case ${esc(c.urgency || "")}${ended ? " is-closed" : ""}">
    <div class="av" aria-hidden="true">${sp(c.species)[0]}</div>
    <div>
      <a class="stretch" href="${href}"><div class="t">${esc(conditionOf(c))}</div></a>
      <div class="m">${showFarmer ? `${esc(c.farmer_name || t("New farmer"))} · ` : ""}${esc(animalLabel(c))}${c.village || c.district ? ` · ${esc(c.village || c.district)}` : ""} · ${ago(c.created_at)}</div>
      <div class="badges">
        ${badge(c.urgency)}
        <span class="badge">${esc(ended ? closedWhy(c) || statusLabel(c.status) : statusLabel(c.status))}</span>
        ${c.claimed_at && call ? `<span class="badge tg">${esc(t("Taken on Telegram"))}</span>` : ""}
        ${c.doctor_followup_at && c.doctor_followup_at > Date.now() / 1000 ? `<span class="badge">⏰ ${esc(clock(c.doctor_followup_at))}</span>` : ""}
        ${c.reportable_disease ? `<span class="badge alert">${icon("alert")} ${esc(disease(c.reportable_disease))}</span>` : ""}
        ${c.needs_human ? `<span class="badge red">${esc(t("Call the farmer"))}</span>` : ""}
      </div>
    </div>
    <div class="actions">
      ${call && c.farmer_phone ? `<a class="btn call icon-only" href="${tel(c.farmer_phone)}" aria-label="${esc(t("Call {name}", { name: c.farmer_name }))}">${icon("phone")}</a>` : ""}
      <a class="btn icon-only" href="${href}" aria-label="${esc(t("Open case"))}">${icon("right")}</a>
    </div>
  </article>`;
}

function messageLog(messages, { perspective = "staff", farmerName = "Farmer", caseHref } = {}) {
  if (!messages.length) return `<div class="empty">${esc(t("No messages yet."))}</div>`;
  const sorted = messages.slice().sort((a, b) => b.created_at - a.created_at);
  let day = "";
  return sorted.map(m => {
    const d = fmtDate(m.created_at);
    const head = d !== day ? `<div class="log-day">${esc(d)}</div>` : "";
    day = d;
    const isIn = m.direction === "in";
    const [ic, kindLabel] = KIND[m.kind] || KIND.text;
    const who = isIn ? (perspective === "farmer" ? t("You sent") : farmerName) : (m.sender === "doctor" ? `🩺 ${t("Doctor replied")}` : t("PashuVaani replied"));
    let body = "";
    if (m.kind === "image" && m.media_url) body += `<img class="photo" src="${esc(m.media_url)}" alt="${esc(t("Photo sent by farmer"))}" loading="lazy">`;
    else if (m.kind === "audio" && m.media_url) body += `<audio controls preload="none" src="${esc(m.media_url)}"></audio>`;
    if (m.kind === "location" && m.transcript) {
      const [lat, lon] = m.transcript.split(",").map(Number);
      body += `<div class="tr">${esc(t("Shared location"))} · <a href="https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=13/${lat}/${lon}" target="_blank" rel="noopener" style="text-decoration:underline">${esc(t("view on map"))}</a></div>`;
    } else if (perspective !== "farmer" && english() && (m.translation_en || m.transcript)) {   // staff reading English
      body += `<div class="tr">${esc(m.translation_en || m.transcript)}</div>`;
    } else if (m.transcript) {
      body += `<div class="tr" lang="${esc(LANG_BCP47[m.language] || "")}">${esc(m.transcript)}</div>`;
      if (perspective !== "farmer" && m.translation_en && m.translation_en !== m.transcript) body += `<div class="en">English: ${esc(m.translation_en)}</div>`;
    }
    if (!m.media_url && m.transcript && m.kind !== "location") body += `<button class="btn" style="min-height:32px;margin-top:8px;font-size:13px" data-speak="${m.id}">▶ ${esc(t("Read aloud"))}</button>`;
    return `${head}<div class="msg ${isIn ? "in" : "out"}" id="msg-${m.id}" data-dir="${isIn ? "in" : "out"}" data-kind="${esc(m.kind)}">
      <div class="ic">${icon(isIn ? ic : "send")}</div>
      <div class="bubble">
        <div class="head"><b>${esc(who)}</b><span>${esc(t(kindLabel))}</span><span>· ${fmtTime(m.created_at)}</span>
          ${m.language ? `<span>· ${esc(langName(m.language) || m.language)}</span>` : ""}
          ${isIn && m.stt_confidence != null ? `<span>· ${esc(t("heard {n}%", { n: Math.round(m.stt_confidence * 100) }))}</span>` : ""}
          ${m.case_id && caseHref ? `<a class="badge accent" href="${caseHref(m.case_id)}">${esc(t("Case #{n}", { n: m.case_id }))}</a>` : ""}</div>
        ${body}
      </div>
    </div>`;
  }).join("");
}

function bindLog(messages) {
  const byId = Object.fromEntries(messages.map(m => [m.id, m]));
  app.querySelectorAll("[data-speak]").forEach(b => b.addEventListener("click", () => {
    const m = byId[b.dataset.speak];
    if (!english() || !m.translation_en || location.hash.startsWith("#/farmer")) speak(m.transcript, m.language);
    else speak(m.translation_en, "en");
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
  <button class="chip" data-logfilter="all" aria-pressed="true">${esc(t("All"))}</button>
  <button class="chip" data-logfilter="in" aria-pressed="false">${esc(perspective === "farmer" ? t("Sent by me") : t("Sent by farmer"))}</button>
  <button class="chip" data-logfilter="out" aria-pressed="false">${esc(t("Replies"))}</button>
  <button class="chip" data-logfilter="audio" aria-pressed="false">${esc(t("Voice notes"))}</button>
  <button class="chip" data-logfilter="image" aria-pressed="false">${esc(t("Photos"))}</button>
  <button class="chip" data-logfilter="location" aria-pressed="false">${esc(t("Locations"))}</button>
</div>`;

function herdTiles(animals, hrefFor) {
  if (!animals.length) return `<div class="empty">${esc(t("No animals recorded yet. They are added when the farmer names an animal or says how many they have."))}</div>`;
  return `<div class="tiles">${animals.map(a => {
    const s = sp(a.species);
    const health = a.last_urgency && a.last_status && OPEN.has(a.last_status) ? `<span class="dot ${esc(a.last_urgency)}"></span> ${esc(t("under care"))}` : esc(t("healthy"));
    const inner = `<span class="em">${s[0]}</span><b>${esc(animalTitle(a))}</b><span>${a.name ? esc(s[1]) : esc(t("unnamed"))} · ${health}</span>`;
    return hrefFor ? `<a class="tile" href="${hrefFor(a)}">${inner}</a>` : `<div class="tile">${inner}</div>`;
  }).join("")}</div>`;
}

const herdTotal = animals => animals.reduce((n, a) => n + (a.count || 1), 0);

function commandBox(hint) {
  return `<div>
    <h2 style="margin-bottom:12px">${esc(t("Ask PashuVaani"))}</h2>
    <form class="cmd" id="cmd-form" autocomplete="off">
      <input name="q" placeholder="${esc(t("Type or tap the mic…"))}" aria-label="${esc(t("Type a command"))}">
      <button type="button" class="mic" id="mic" aria-label="${esc(t("Tap and speak a command"))}" aria-pressed="false">${icon("mic")}</button>
    </form>
    <div class="hint" id="mic-hint">${esc(t(hint))}</div>
  </div>`;
}

/* ---------- farmer: chat with PashuVaani. Conversations (sessions) in the sidebar like ChatGPT,
   the chat fills the screen, and the mic + text box sit at the bottom so the farmer just keeps talking. */

const STAGE_HINT = {
  gathering: N("PashuVaani asked you a question. Tap the mic and answer."),
  confirming: N("Is that right? Tap the mic and say yes, or tell what is wrong."),
  followup: N("How is your animal now? Tap the mic and tell PashuVaani."),
};
let talkState = { farmerId: null, note: "" };
let status = null;

async function getStatus() {
  if (!status) { try { status = await api("/api/status"); } catch { status = { ai: true, server_stt: true, server_tts: true }; } }
  return status;
}
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
// The browser's live captions need a language up front; use the one PashuVaani last detected for this
// farmer, else the interface language, else the device language. The server (Sarvam/Gemini) detects the
// language itself from the recording.
function srLang(f) {
  if (LANG_BCP47[f.language]) return LANG_BCP47[f.language];
  if (UI !== "en") return LANG_BCP47[UI];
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
  const s = first ? first.transcript : (c.condition_en || t("New conversation"));
  return s.length > 60 ? `${s.slice(0, 58)}…` : s;
}

function sessionsList(f, currentId) {
  const base = `#/farmer/${f.id}`;
  const cases = f.cases.slice().sort((a, b) => lastActivity(f, b) - lastActivity(f, a));
  return `<div class="sessions">
    <a class="btn new-chat" href="${base}/new">${icon("plus")} ${esc(t("New conversation"))}</a>
    <div class="sessions-label">${esc(t("Conversations"))}</div>
    ${cases.map(c => `<a class="session ${c.id === currentId ? "active" : ""}" href="${base}/c/${c.id}" ${c.id === currentId ? 'aria-current="page"' : ""}>
      <span class="dot ${esc(c.urgency || "")}"></span>
      <span class="s-body"><b lang="${esc(LANG_BCP47[c.language] || "")}">${esc(sessionTitle(f, c))}</b>
        <span>${c.id === f.active_case_id ? `${esc(t("Ongoing"))} · ` : ""}${ago(lastActivity(f, c))}</span></span></a>`).join("")
      || `<div class="tiny" style="padding:6px 12px">${esc(t("No conversations yet."))}</div>`}
  </div>`;
}

// perspective "farmer": the farmer's own chat (farmer on the right). "doctor": the doctor's case view
// (the doctor's replies on the right, the farmer and PashuVaani on the left, with English under each).
function bubbles(msgs, { perspective = "farmer", farmerName = "Farmer", doctorName = "Doctor", english = false } = {}) {
  farmerName = farmerName || t("Farmer");
  return msgs.map(m => {
    const who = m.direction === "in" ? "farmer" : (m.sender === "doctor" ? "doctor" : "pv");
    const right = perspective === "farmer" ? who === "farmer" : who === "doctor";
    const cls = right ? "me" : who === "doctor" ? "dr" : who === "farmer" ? "pv farmer" : "pv";
    const lang = esc(LANG_BCP47[m.language] || "");
    let body = "";
    if (m.kind === "image" && m.media_url) body += `<img class="photo" src="${esc(m.media_url)}" alt="${esc(t("Photo from the farmer"))}" loading="lazy">`;
    if (m.kind === "location") body += `<div>📍 ${esc(t("Location shared"))}</div>`;
    else if (perspective === "doctor") {
      const en = (m.translation_en || "").trim(), orig = (m.transcript || "").trim();
      if (english || who === "doctor") {          // the doctor reads English (his own replies: what he said)
        const txt = en || orig;
        body += txt ? `<div ${en ? "" : `lang="${lang}"`}>${esc(txt)}</div>` : `<div class="muted">🎙️ ${esc(t("Voice note"))}</div>`;
      } else {
        body += orig ? `<div lang="${lang}">${esc(orig)}</div>` : (m.kind === "audio" ? `<div class="muted">🎙️ ${esc(t("Voice note"))}</div>` : "");
        if (en && en !== orig) body += `<div class="en">English: ${esc(en)}</div>`;
      }
    } else if (m.transcript) {
      body += `<div lang="${lang}">${esc(m.transcript)}</div>`;
      if (perspective === "doctor" && m.translation_en && m.translation_en !== m.transcript) body += `<div class="en">English: ${esc(m.translation_en)}</div>`;
    } else if (m.kind === "audio") body += `<div class="muted">🎙️ ${esc(who === "farmer" ? t("Voice note (not understood)") : t("Voice note"))}</div>`;
    const label = who === "farmer" ? (perspective === "farmer" ? (m.kind === "audio" ? `🎙️ ${t("You said")}` : t("You")) : (m.kind === "audio" ? `🎙️ ${farmerName}` : farmerName))
      : who === "doctor" ? (perspective === "doctor" ? t("You, to the farmer") : `🩺 ${doctorName}`) : "PashuVaani";
    const buttons = [];
    if (m.media_url && m.kind === "audio") buttons.push(`<button class="play" data-play="${m.id}" aria-label="${esc(t("Play the voice note"))}">${icon("pulse")} ${esc(who === "doctor" ? t("Doctor's voice") : t("Play"))}</button>`);
    else if (who === "pv" && m.transcript) buttons.push(`<button class="play" data-play="${m.id}" aria-label="${esc(t("Play"))}">${icon("pulse")} ${esc(t("Play"))}</button>`);
    if (who === "doctor" && m.transcript) buttons.push(`<button class="play" data-tts="${m.id}" aria-label="${esc(t("Listen in the farmer's language"))}">🔊 ${esc(langName(m.language) || t("Listen"))}</button>`);
    if (perspective === "doctor" && english && m.translation_en && who !== "doctor") buttons.push(`<button class="play" data-say-en="${m.id}" aria-label="${esc(t("Listen"))}">🔊 ${esc(t("Listen"))}</button>`);
    const receipt = perspective === "doctor" && who === "doctor"
      ? `<div class="receipt ${m.read_at ? "seen" : ""}">${m.read_at ? `✓✓ ${esc(t("Seen by {name}", { name: farmerName }))} · ${fmtTime(m.read_at)}` : `✓ ${esc(t("Sent to {name}", { name: farmerName }))}`}</div>` : "";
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
    <div class="grow"><b>${esc(t("New reply from {name}", { name: myVet(f).name }))}</b>
      <div lang="${esc(LANG_BCP47[n.language] || "")}">${esc(n.phrase)}</div></div>
    <button class="btn dark" data-listen>${icon("pulse")} ${esc(t("Listen"))}</button>
    ${latest.case_id && latest.case_id !== current ? `<a class="btn" data-open href="${base}/c/${latest.case_id}">${esc(t("Open"))}</a>` : ""}`;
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
  const hint = t((live && f.stage && STAGE_HINT[f.stage]) || N("Tap the mic and speak in any language"));
  const warn = !st.ai ? t("PashuVaani's AI is not connected yet, so it cannot understand messages. Tap \"API keys\" in the menu to add a key.") : "";

  const head = c
    ? `<div class="chat-head"><div><div class="tiny">${esc(live ? t("Ongoing conversation") : t("Conversation"))} · ${fmtDate(c.created_at)}</div>
        <h2 lang="${esc(LANG_BCP47[c.language] || "")}">${esc(sessionTitle(f, c))}</h2></div>
        <div class="chips">${c.urgency ? badge(c.urgency) : ""}<a class="badge" href="${base}/case/${c.id}">${esc(t("Case details"))}</a></div></div>`
    : `<div class="chat-head"><div><div class="tiny">${esc(t("New conversation"))}</div><h2>${esc(t("Hello, {name}", { name: f.name }))}</h2></div></div>`;
  const empty = `<div class="chat-empty"><div class="art">🐄</div><h2>${esc(t("Is an animal sick?"))}</h2>
    <p>${esc(t("Tap the mic below and tell PashuVaani in any language. It asks a few questions, then tells you what to do. {name} sees every case.", { name: myVet(f).name }))}</p></div>`;
  const composer = live
    ? `<div class="composer-wrap">
        ${warn ? `<div class="warn">${icon("alert")} ${esc(warn)}</div>` : ""}
        <div class="live" id="talk-live" hidden></div>
        <div class="composer-status" id="talk-hint" aria-live="polite">${esc(hint)}</div>
        <form class="composer" id="talk-form" autocomplete="off">
          <label class="c-btn" title="${esc(t("Send a photo"))}" aria-label="${esc(t("Send a photo"))}">${icon("image")}<input type="file" accept="image/*" capture="environment" name="photo" hidden></label>
          ${f.lat == null ? `<button type="button" class="c-btn" id="share-loc" title="${esc(t("Share my location"))}" aria-label="${esc(t("Share my location"))}">${icon("pin")}</button>` : ""}
          <input name="q" placeholder="${esc(t("Type a message, or tap the mic…"))}" aria-label="${esc(t("Type a message"))}">
          <button type="submit" class="c-btn send" aria-label="${esc(t("Send"))}">${icon("send")}</button>
          <button type="button" class="mic-btn" id="talk-mic" aria-label="${esc(t("Tap and speak"))}" aria-pressed="false">${icon("mic")}</button>
        </form></div>`
    : `<div class="composer-wrap"><div class="ended"><span>${esc(note || t("This conversation has ended."))}</span>
        <a class="btn dark" href="${base}/new">${icon("plus")} ${esc(t("New conversation"))}</a>
        ${f.active_case_id ? `<a class="btn" href="${base}/c/${f.active_case_id}">${esc(t("Go to the ongoing one"))}</a>` : ""}</div></div>`;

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
  chat.insertAdjacentHTML("beforeend", `<div class="bub me pending"><div>${esc(text)}</div><div class="meta">${esc(t("Sending…"))}</div></div>
    <div class="bub pv typing" aria-label="${esc(t("PashuVaani is typing"))}"><span></span><span></span><span></span></div>`);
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
  talkSend = (fd, shown) => send(fd, shown);

  const send = async (fd, shown, note) => {
    mic.classList.add("busy");
    hint.textContent = note || t("PashuVaani is listening…");
    live.hidden = true;
    addPending(shown);
    try {
      const r = await api(`/api/farmers/${f.id}/talk`, { method: "POST", body: fd });
      const outs = r.new_messages.filter(m => m.direction === "out");
      const caseId = (r.new_messages.find(m => m.case_id) || {}).case_id;
      talkState = { farmerId: f.id, note: r.conversation ? "" : (caseId ? t("Done. {name} can see this case now.", { name: myVet(f).name }) : "") };
      await navigateTo(caseId ? `${base}/c/${caseId}` : base);
      playReply(outs[outs.length - 1]);
      await waitIdle();
    } catch (e) {
      console.error(e);
      app.querySelectorAll(".pending, .typing").forEach(el => el.remove());
      hint.textContent = t("Could not send. Please try again.");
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
      send(fd, heard ? `🎙️ ${heard}` : `🎙️ ${t("Voice note")}`);
    }, t("Listening… tap the mic again when you finish"), 90);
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
    send(fd, `📷 ${t("Photo")}${cap ? `: ${cap}` : ""}`, t("Sending your photo…"));
  });
  $("#share-loc")?.addEventListener("click", () => {
    if (!navigator.geolocation) { hint.textContent = t("This phone cannot share its location."); return; }
    hint.textContent = t("Finding your location…");
    navigator.geolocation.getCurrentPosition(pos => {
      const fd = new FormData(); fd.append("lat", pos.coords.latitude); fd.append("lon", pos.coords.longitude);
      send(fd, `📍 ${t("Location")}`, t("Sending your location…"));
    }, () => { hint.textContent = t("Location permission was not given."); }, { enableHighAccuracy: true, timeout: 15000 });
  });
}

function busiestAreas(cases) {
  const areas = {};
  cases.forEach(c => {
    const k = `${c.village || t("Unknown")}|${c.district || ""}`;
    const a = (areas[k] ||= { village: c.village || t("Unknown"), district: c.district || "", n: 0, red: 0, rep: 0 });
    a.n++; if (c.urgency === "red") a.red++; if (c.reportable_disease) a.rep++;
  });
  const rows = Object.values(areas).sort((a, b) => b.n - a.n || b.red - a.red).slice(0, 8);
  const max = rows[0]?.n || 1;
  return `<div><h2 style="margin-bottom:12px">${esc(t("Busiest areas"))}</h2><div class="list-card">${rows.map((a, i) => `
    <div class="li"><span class="rank">${i + 1}</span><div class="grow"><div class="v">${esc(a.village)}</div>
      <div class="k">${esc(a.district)}${a.red ? ` · ${esc(t("{n} red", { n: a.red }))}` : ""}${a.rep ? ` · ${esc(t("{n} reportable", { n: a.rep }))}` : ""}</div>
      <div class="bar-track"><span style="width:${Math.round(a.n / max * 100)}%" class="${a.red ? "hot" : ""}"></span></div></div>
      <b>${a.n}</b></div>`).join("") || `<div class="empty" style="margin:10px 0">${esc(t("No cases."))}</div>`}</div></div>`;
}

async function alertCards(alerts, href) {
  return alerts.map(a => `<a class="alert-card" href="${href}">${icon("alert")}
    <div><b>${esc(t("Outbreak alert: {name}", { name: a.disease_name }))}</b><div class="small">${esc(t("{n} suspected cases within 10 km in 7 days", { n: a.case_ids.length }))}${a.district ? ` · ${esc(a.district)}` : ""}</div></div></a>`).join("");
}

/* ------------------------------------------------------------------ chooser + pickers */

async function renderChooser() {
  screen = {};
  const [farmers, doctors, map] = await Promise.all([api("/api/farmers"), api("/api/doctors"), api("/api/map?days=30")]);
  const districts = new Set(map.cases.map(c => c.district).filter(Boolean)).size;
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
        <p>Kanchipuram district in 3D: every farm with its animals, open cases, the doctors driving out and the outbreak zones.</p>
        <ul><li>Fly in to a farm and see its herd</li><li>Which doctor attends which farmer, and who has none</li><li>Outbreak zones (3+ cases, 10 km, 7 days)</li></ul>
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
    <a class="back" href="#/">${icon("back")} ${esc(t("All roles"))}</a>
    <h1 style="margin-top:18px">${esc(t("Which farmer are you?"))}</h1>
    <p class="lead">${esc(t("Pick your name to see your messages and animals."))}</p>
    <div class="people">${farmers.map(f => `<a class="person" href="#/farmer/${f.id}">
      <div class="initials">${esc(initials(f.name))}</div>
      <div><b>${esc(f.name || t("New farmer"))}</b><div class="m">${esc([f.village, f.district].filter(Boolean).join(", ") || t("Location not shared"))}</div>
      <div class="badges"><span class="badge">${esc(t("{n} animals", { n: f.animal_count }))}</span><span class="badge">${esc(t("{n} sent", { n: f.sent_count }))}</span></div></div>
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
    <a class="back" href="#/">${icon("back")} ${esc(t("All roles"))}</a>
    <h1 style="margin-top:18px">${esc(t("Which doctor are you?"))}</h1>
    <p class="lead">${esc(t("Each doctor sees only the cases sent to their vet hospital."))}</p>
    ${Object.entries(byDistrict).map(([dist, ds]) => `<h2 style="margin:24px 0 12px">${esc(dist)}</h2>
      <div class="people">${ds.map(d => `<a class="person" href="#/doctor/${d.id}">
        <div class="initials">${esc(initials(d.doctor_name))}</div>
        <div><b>${esc(d.doctor_name || t("Doctor"))}</b><div class="m">${esc(hospLabel(d))}</div>
        <div class="badges">${d.red_count ? `<span class="badge red">${esc(t("{n} red", { n: d.red_count }))}</span>` : ""}<span class="badge">${esc(t("{n} open", { n: d.open_count || 0 }))}</span></div></div>
      </a>`).join("")}</div>`).join("")}
  </div>` });
}

/* ------------------------------------------------------------------ farmer views */

function farmerNav(f, active) {
  const base = `#/farmer/${f.id}`;
  return {
    who: { name: f.name || t("Farmer"), role: [f.village, f.district].filter(Boolean).join(", ") || t("Farmer") },
    active,
    nav: [
      { key: "chat", href: base, icon: "message", label: t("Conversations") },
      { key: "log", href: `${base}/log`, icon: "clock", label: t("Message log") },
      { key: "animals", href: `${base}/animals`, icon: "paw", label: t("My animals") },
      { key: "cases", href: `${base}/cases`, icon: "clipboard", label: t("My cases") },
      { key: "telegram", href: `${base}/telegram`, icon: "phone", label: t("Talk on Telegram") },
    ],
  };
}

// ---- the farmer's own Telegram QR code: scanning it links that Telegram chat to this profile
async function renderFarmerTelegram(fid) {
  const [f, tg] = await Promise.all([api(`/api/farmers/${fid}`), api(`/api/farmers/${fid}/telegram`)]);
  screen = {};
  const body = !tg.enabled
    ? `<p class="note">${esc(t("Telegram chat is not connected yet: add TELEGRAM_BOT_TOKEN to .env and restart."))}</p>`
    : `<section class="chat-apps">
        <div class="ca-text">
          <h2>${esc(t("No app needed: just send a voice note"))}</h2>
          <p>${esc(t("Scan this code with your phone camera and tap Start. Choose your language, then speak about your animal. PashuVaani answers with a voice note, and everything appears here in your profile too."))}</p>
          <p class="ca-status ${tg.linked ? "on" : ""}">${tg.linked ? "✅ " + esc(t("Your Telegram is connected to this profile")) : esc(t("Not connected yet"))}</p>
        </div>
        <div class="ca-codes"><a class="ca-code" href="${esc(tg.link)}" target="_blank" rel="noopener">
          <img src="/api/farmers/${f.id}/telegram/qr.svg" alt="${esc(t("QR code to chat with PashuVaani on {app}", { app: "Telegram" }))}" width="200" height="200">
          <b>Telegram</b><span>@${esc(tg.username)}</span>
        </a></div>
      </section>`;
  shell({ ...farmerNav(f, "telegram"),
    main: `<div class="page-title"><div><h1>${esc(t("Talk on Telegram"))}</h1>
      <div class="sub">${esc(t("For farmers who find the app too technical: the same PashuVaani, in Telegram."))}</div></div></div>${body}` });
}

async function renderFarmerLog(fid) {
  const [f, st] = await Promise.all([api(`/api/farmers/${fid}`), getStatus()]);
  screen = {};
  const base = `#/farmer/${f.id}`;
  const sent = f.messages.filter(m => m.direction === "in");
  const count = k => sent.filter(m => m.kind === k).length;
  shell({ ...farmerNav(f, "log"),
    main: `
      <div class="page-title"><div><h1>${esc(t("Message log"))}</h1>
        <div class="sub">${esc(t("Everything you said to PashuVaani, and every reply, newest first."))}</div></div></div>
      ${logFilters("farmer")}
      <div class="list">${messageLog(f.messages, { perspective: "farmer", caseHref: id => `${base}/case/${id}` })}</div>`,
    side: `
      <div><h2 style="margin-bottom:12px">${esc(t("What you sent"))}</h2>
        <div class="tiles">
          <div class="tile"><span class="em">🎙️</span><b>${count("audio")}</b><span>${esc(t("voice notes"))}</span></div>
          <div class="tile"><span class="em">💬</span><b>${count("text")}</b><span>${esc(t("texts"))}</span></div>
          <div class="tile"><span class="em">📷</span><b>${count("image")}</b><span>${esc(t("photos"))}</span></div>
          <div class="tile"><span class="em">📍</span><b>${count("location")}</b><span>${esc(t("locations"))}</span></div>
          <div class="tile"><span class="em">↩️</span><b>${f.messages.length - sent.length}</b><span>${esc(t("replies"))}</span></div>
          <div class="tile"><span class="em">📋</span><b>${f.cases.length}</b><span>${esc(t("cases"))}</span></div>
        </div></div>
      <div class="card flat small muted">${esc(t("Every message is saved as it arrives, with what PashuVaani heard and its English translation, so the vet sees exactly what you said."))}</div>` });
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
  const lastCond = a => (english() ? a.last_condition || a.last_condition_local : a.last_condition_local || a.last_condition) || "";
  const animalRow = a => {
    const s = sp(a.species);
    const caring = a.last_status && OPEN.has(a.last_status);
    return `<a class="li" href="${base}/animal/${a.id}"><span style="font-size:28px">${s[0]}</span>
      <div class="grow"><div class="v">${esc(animalTitle(a))}</div>
      <div class="k">${a.name ? esc(s[1]) : esc(t("Herd count, unnamed"))}${lastCond(a) ? ` · ${esc(t("last: {what}", { what: lastCond(a) }))}` : ""}</div></div>
      ${caring ? badge(a.last_urgency) : `<span class="badge green">${icon("check")} ${esc(t("Healthy"))}</span>`}
      <span class="btn icon-only" aria-hidden="true">${icon("right")}</span></a>`;
  };
  const main = `
    <div class="page-title"><div><h1>${esc(staffBase ? t("{name}'s animals", { name: firstName(f.name) }) : t("My animals"))}</h1>
      <div class="sub">${esc(t("{n} animals. PashuVaani's agent adds them from voice notes: a named animal (\"my cow Gauri\") or a count (\"I have 6 goats\").", { n: herdTotal(f.animals) }))}</div></div></div>
    <section><h2 style="margin-bottom:12px">${esc(t("Named animals"))}</h2>
      <div class="list-card">${named.map(animalRow).join("") || `<div class="empty">${esc(t("No named animals yet."))}</div>`}</div></section>
    <section><h2 style="margin-bottom:12px">${esc(t("Herd counts"))}</h2>
      <div class="list-card">${groups.map(animalRow).join("") || `<div class="empty">${esc(t("No herd counts yet."))}</div>`}</div></section>`;
  const side = `<div><h2 style="margin-bottom:12px">${esc(t("By species"))}</h2><div class="tiles">
      ${Object.entries(bySpecies).map(([k, n]) => `<div class="tile"><span class="em">${sp(k)[0]}</span><b>${n}</b><span>${esc(n === 1 ? sp(k)[1] : sp(k)[2])}</span></div>`).join("")}
    </div></div>`;
  if (staffBase) return { f, main, side };
  shell({ ...farmerNav(f, "animals"), main, side });
}

// Open cases first, then the finished ones, each newest first.
function caseGroups(cases, hrefFor) {
  if (!cases.length) return `<div class="empty">${esc(t("No cases yet."))}</div>`;
  const byNew = (a, b) => b.created_at - a.created_at;
  const open = cases.filter(c => OPEN.has(c.status)).sort(byNew), done = cases.filter(c => !OPEN.has(c.status) && (c.urgency || c.condition_en || c.condition_local || c.claimed_at)).sort(byNew);   // not empty starts
  const group = (title, list, empty) => `<section><div class="section-head"><h2>${esc(title)} <span class="muted">· ${list.length}</span></h2></div>
    <div class="list">${list.map(c => caseCard(c, hrefFor(c), { showFarmer: false, call: false })).join("") || `<div class="empty">${esc(empty)}</div>`}</div></section>`;
  return group(t("Open cases"), open, t("No open cases.")) + group(t("Closed cases"), done, t("No closed cases yet."));
}

async function renderFarmerCases(fid) {
  const f = await api(`/api/farmers/${fid}`);
  screen = {};
  const base = `#/farmer/${f.id}`;
  shell({ ...farmerNav(f, "cases"),
    main: `<div class="page-title"><div><h1>${esc(t("My cases"))}</h1><div class="sub">${esc(t("Each time you asked about a sick animal."))}</div></div></div>
      ${caseGroups(f.cases.filter(c => c.status !== "info"), c => `${base}/case/${c.id}`)}`,
    side: myVet(f) ? `<div><h2 style="margin-bottom:12px">${esc(t("Need help now?"))}</h2>
      <div class="list"><a class="btn call" href="${tel(myVet(f).phone)}">${icon("phone")} ${esc(t("Call {name}", { name: myVet(f).name || t("your vet") }))}</a>
      <a class="btn" href="tel:1962">${icon("phone")} ${esc(t("Animal ambulance 1962"))}</a></div></div>` : "" });
}

/* ------------------------------------------------------------------ one animal (all roles) */

async function renderAnimal(aid, ctx) {
  const a = await api(`/api/animals/${aid}`);
  screen = ctx.role === "farmer" ? {} : { view: "farmer", farmer_id: a.farmer_id, farmer_name: a.farmer_name, vet_id: ctx.vetId };
  const s = sp(a.species);
  const latest = a.cases[0];
  const caring = latest && OPEN.has(latest.status);
  const summary = a.summary ? (english() ? a.summary.en || a.summary.local : a.summary.local || a.summary.en) : "";
  const backHref = ctx.role === "farmer" ? `${ctx.base}/animals` : `${ctx.base}/farmer/${a.farmer_id}`;
  const timeline = a.cases.map(c => `<a class="tl-item ${esc(c.urgency || "")}" href="${ctx.base}/case/${c.id}">
      <span class="tl-dot"><span class="dot ${esc(c.urgency || "")}"></span></span>
      <div class="grow"><div class="k">${fmtDate(c.created_at)} · ${ago(c.created_at)}</div>
        <div class="v">${esc(conditionOf(c))}</div>
        <div class="badges">${badge(c.urgency)}<span class="badge">${esc(statusLabel(c.status))}</span>
          ${c.reportable_disease ? `<span class="badge alert">${icon("alert")} ${esc(disease(c.reportable_disease))}</span>` : ""}</div></div>
      ${icon("right")}</a>`).join("");
  const main = `
    <a class="back" href="${backHref}">${icon("back")} ${esc(ctx.role === "farmer" ? t("My animals") : a.farmer_name || t("Farmer"))}</a>
    <div class="hero ${caring ? esc(latest.urgency || "") : "green"}">
      <div><div class="label">${esc(s[1])}${a.name ? "" : ` · ${esc(t("Herd count, unnamed"))}`}${ctx.role !== "farmer" ? ` · ${esc(a.farmer_name || "")}` : ""}</div>
        <div class="title">${esc(animalTitle(a))}</div></div>
      <div class="art" aria-hidden="true">${s[0]}</div>
      <div class="bar"><span>${icon("pulse")} ${esc(caring ? t("under care") : t("healthy"))}</span>
        <span>${icon("clipboard")} ${esc(t("{n} cases", { n: a.cases.length }))}</span>
        <span>${icon("calendar")} ${esc(t("First seen {date}", { date: fmtDate(a.created_at) }))}</span></div>
    </div>
    <section><h2 style="margin-bottom:12px">${esc(t("Summary"))}</h2>
      <div class="card summary">${summary ? `<p>${esc(summary)}</p>`
        : `<p class="muted">${esc(a.cases.length ? t("The summary could not be made right now. Please open this page again in a minute.") : t("No health problems reported for this animal yet."))}</p>`}</div></section>
    <section><div class="section-head"><h2>${esc(t("Everything this animal went through"))}</h2></div>
      <div class="timeline">${timeline || `<div class="empty">${esc(t("No cases yet."))}</div>`}</div></section>`;
  const open = a.cases.filter(c => OPEN.has(c.status)).length;
  const side = `<div class="mini-stats">
      <div class="stat"><span>${esc(t("Cases"))}</span><b>${a.cases.length}</b></div>
      <div class="stat"><span>${esc(t("Open"))}</span><b>${open}</b></div>
      <div class="stat"><span>${esc(t("Closed"))}</span><b>${a.cases.length - open}</b></div></div>
    ${latest ? `<div><h2 style="margin-bottom:12px">${esc(t("Last case"))}</h2>${caseCard(latest, `${ctx.base}/case/${latest.id}`, { showFarmer: false, call: false })}</div>` : ""}
    ${ctx.role === "farmer" ? `<a class="btn dark" href="${ctx.base}/new">${icon("mic")} ${esc(t("Tell PashuVaani about {name}", { name: animalTitle(a) }))}</a>` : ""}`;
  shell({ ...ctx.navData, main, side });
  bindCommands();
}

/* ------------------------------------------------------------------ case detail (all roles) */

/* what happened to the case, wherever it was done (the app or the doctor's Telegram): who took it and when,
   how it ended, the check-in the doctor set, and the same animal's case before */
function handlingCard(c, ctx) {
  const rows = [];
  if (c.claimed_at) rows.push([t("Taken"), t("{name} accepted it on Telegram, {when}", { name: c.doctor_name || t("Doctor"), when: clock(c.claimed_at) })]);
  if (!OPEN.has(c.status)) rows.push([t("How it ended"), `${closedWhy(c)}${c.closed_at ? ` · ${clock(c.closed_at)}` : ""}`]);
  if (c.doctor_followup_at) rows.push([t("Check-in"), c.doctor_followup_at > Date.now() / 1000
    ? t("PashuVaani will ask the farmer how the animal is on {when}", { when: clock(c.doctor_followup_at) })
    : t("Asked the farmer on {when}", { when: clock(c.doctor_followup_at) })]);
  else if (c.followup_sent_at && c.claimed_at) rows.push([t("Check-in"), t("Asked the farmer on {when}", { when: clock(c.followup_sent_at) })]);
  const p = c.previous_case;
  const prev = p ? `<a href="${ctx.base}/case/${p.id}" style="text-decoration:underline">${esc(t("Case #{n}", { n: p.id }))} · ${esc((english() ? p.condition_en || p.condition_local : p.condition_local || p.condition_en) || "")}</a>
      · ${esc(p.status === "closed" || p.status === "resolved" ? closedWhy(p) : t("still open"))} · ${esc(fmtDate(p.created_at))}` : "";
  if (!rows.length && !prev) return "";
  return `<div class="card facts handling">
    ${rows.map(([k, v]) => `<div class="row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join("")}
    ${prev ? `<div class="row"><span>${esc(t("Same animal before"))}</span><span>${prev}</span></div>` : ""}
  </div>`;
}

// The doctor's buttons in the app, the same as on Telegram: close with a reason, set a check-in.
function handlingActions(c) {
  const opts = (c.followup_options || []).map(([k, label]) => `<option value="${esc(k)}">${esc(t(label))}</option>`).join("");
  const followup = `<label class="followup-pick"><span>⏰ ${esc(t("Ask the farmer how the animal is"))}</span>
      <select id="followup-pick"><option value="">${esc(t("Choose when…"))}</option>${opts}
        ${c.doctor_followup_at && c.doctor_followup_at > Date.now() / 1000 ? `<option value="off">${esc(t("Cancel the check-in"))}</option>` : ""}</select></label>`;
  if (!OPEN.has(c.status)) return followup;
  return `${followup}
    <div class="close-why"><div class="tiny">${esc(t("Close case"))}</div>
      <div class="close-btns">${(c.close_reasons || []).map(([k, label]) => `<button class="btn" data-close="${esc(k)}">${esc(t(label))}</button>`).join("")}</div></div>`;
}

/* where the advice came from: the official guideline pages the AI used (app/guidelines.py) */
function sourcesCard(c) {
  if (c.citations == null) return "";   // advised before citations existed: nothing to say
  const cites = Array.isArray(c.citations) ? c.citations : [];
  const advised = ["advised", "followup_sent", "followup_same", "worse"].includes(c.status) && c.condition_en;
  if (!cites.length && !advised) return "";
  const used = cites.every(x => x.used !== false);
  return `<section><div class="section-head"><h2>${esc(used ? t("Advice based on") : t("Related guideline pages"))}</h2></div>
    <div class="card sources">${cites.length ? cites.map(x => `
      <div class="source"><div><b>${esc(x.title)}</b> <span class="muted small">${esc(x.publisher)} · ${esc(t("page {n}", { n: x.page }))}</span></div>
        <blockquote>“${esc(x.quote)}”</blockquote>
        <div class="small"><a href="/guidelines/${encodeURIComponent(x.file)}#page=${x.page}" target="_blank" rel="noopener">${esc(t("Open the PDF at this page"))}</a>
        ${x.url ? ` · <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(t("Original source"))}</a>` : ""}</div></div>`).join("")
      : `<div class="small muted">${esc(t("No guideline page matched: this advice is from the AI's general knowledge."))}</div>`}</div></section>`;
}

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
      <div><div class="label">${esc(t("Case #{n}", { n: c.id }))} · ${esc(animalLabel(c))}${ctx.role !== "farmer" ? ` · <a href="${farmerHref}" style="text-decoration:underline">${esc(c.farmer_name)}</a>` : ""}</div>
        <div class="title">${esc(conditionOf(c))}</div></div>
      <div class="art" aria-hidden="true">${sp(c.species)[0]}</div>
      <div class="bar"><span>${icon("pulse")} ${esc(c.urgency ? urg(c.urgency) : t("Not triaged yet"))}</span>
        <span>${icon("clipboard")} ${esc(statusLabel(c.status))}</span>
        <span>${icon("pin")} ${esc([c.village, c.district].filter(Boolean).join(", ") || t("No location"))}</span>
        <span>${icon("calendar")} ${fmtDate(c.created_at)}</span></div>
    </div>
    <div class="card facts">
      ${c.facts_en && english() ? `<div class="row"><span>${esc(t("Facts confirmed"))}</span><span>${esc(c.facts_en)}</span></div>` : ""}
      ${Array.isArray(c.symptoms_en) && c.symptoms_en.length && english() ? `<div class="row"><span>${esc(t("Symptoms"))}</span><span>${esc(c.symptoms_en.join(", "))}</span></div>` : ""}
      ${c.animals_affected > 1 ? `<div class="row"><span>${esc(t("Animals sick"))}</span><span>${c.animals_affected}</span></div>` : ""}
      ${c.reportable_disease ? `<div class="row"><span>${esc(t("Reportable"))}</span><span><span class="badge alert">${icon("alert")} ${esc(t("Suspected {name}", { name: disease(c.reportable_disease) }))}</span></span></div>` : ""}
      ${fa.length && (ctx.role === "farmer" || !english()) ? `<div class="row"><span>${esc(t("First aid given"))}</span><ol class="steps">${fa.map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>` : ""}
      ${c.outcome ? `<div class="row"><span>${esc(t("2-day check-in"))}</span><span>${esc(c.outcome)}</span></div>` : ""}
    </div>
    ${ctx.role !== "farmer" ? handlingCard(c, ctx) : ""}
    ${ctx.role !== "farmer" ? sourcesCard(c) : ""}
    ${ctx.role === "farmer"
      ? `<section><div class="section-head"><h2>${esc(t("Conversation"))}</h2><a class="small muted" href="#/farmer/${c.farmer_id}/c/${c.id}">${esc(t("Open in chat"))}</a></div>
          <div class="chat-box"><div class="chat">${bubbles(c.messages.slice().sort((a, b) => a.created_at - b.created_at), { doctorName: c.doctor_name || t("Doctor") })}</div></div></section>`
      : `<section><div class="section-head"><h2>${esc(t("Conversation"))}</h2></div>
          <div class="chat-box" id="case-chat"><div class="chat"></div></div>
          ${(c.notes || []).length ? `<div class="notes-inline">${c.notes.map(n => noteItem(n, false)).join("")}</div>` : ""}
          ${ctx.role === "doctor" ? replyComposer(c) : ""}</section>`}`;
  const side = `
    ${ctx.role === "doctor" ? commandBox(N('Try "play the last voice note" or "call the farmer"')) : ""}
    ${vet ? `<div><h2 style="margin-bottom:12px">${esc(t("Sent to"))}</h2><div class="card">
      <div class="tiny">${esc(t("Doctor"))}</div><b>${esc(c.doctor_name || vet.doctor_name || t("Vet doctor"))}</b>
      ${vet.phone ? `<div class="small muted">${esc(vet.phone)}${vet.distance_km != null ? ` · ${esc(t("{n} km from farmer", { n: vet.distance_km }))}` : ""}</div>` : ""}</div></div>` : ""}
    ${ctx.role !== "farmer" ? `<div><h2 style="margin-bottom:12px">${esc(t("Farmer"))}</h2><div class="card" style="display:flex;gap:12px;align-items:center">
        <div class="initials">${esc(initials(c.farmer_name))}</div><div><b>${esc(c.farmer_name || t("Farmer"))}</b><div class="small muted">${esc(c.farmer_phone || t("No phone shared"))}</div></div></div></div>
      <div class="list">
        ${c.farmer_phone ? `<a class="btn call" href="${tel(c.farmer_phone)}">${icon("phone")} ${esc(t("Call farmer"))}</a>` : ""}
        <a class="btn" href="${farmerHref}">${icon("user")} ${esc(t("Farmer profile & log"))}</a>
        ${c.needs_human ? `<button class="btn" data-clear-human>${icon("check")} ${esc(t("I contacted the farmer"))}</button>` : ""}
        ${ctx.role === "doctor" ? handlingActions(c) : c.status !== "closed" ? `<button class="btn dark" data-close="dashboard">${esc(t("Mark case closed"))}</button>` : ""}
      </div>` : `<div class="list"><a class="btn" href="tel:1962">${icon("phone")} ${esc(t("Animal ambulance 1962"))}</a></div>`}`;
  shell({ ...ctx.navData, main, side });
  bindNotes();
  const cc = $("#case-chat");
  const chatMode = english() ? "en" : "orig";   // the conversation follows the role's language setting
  const drawChat = (mode) => {
    cc.querySelector(".chat").innerHTML = bubbles(c.messages.slice().sort((a, b) => a.created_at - b.created_at),
      { perspective: "doctor", farmerName: c.farmer_name || t("Farmer"), doctorName: c.doctor_name || t("Doctor"), english: mode === "en" })
      || `<div class="empty">${esc(t("No messages yet."))}</div>`;
    bindPlays(c.messages);
    cc.scrollTop = cc.scrollHeight;
    cc.querySelectorAll("img").forEach(img => img.complete || img.addEventListener("load", () => { cc.scrollTop = cc.scrollHeight; }, { once: true }));
  };
  if (cc) drawChat(chatMode);
  else bindPlays(c.messages);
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
  app.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", async () => {
    const why = b.dataset.close;
    await patch(c.id, { status: "closed", needs_human: false, ...(why !== "dashboard" ? { closed_reason: why } : {}) });
    route();
  }));
  app.querySelector("#followup-pick")?.addEventListener("change", async e => {
    if (!e.target.value) return;
    await patch(c.id, { followup: e.target.value });
    route();
  });
  app.querySelector("[data-clear-human]")?.addEventListener("click", async () => { await patch(c.id, { needs_human: false }); route(); });
}

function replyComposer(c) {
  const lang = langName(c.language) || t("their language");
  const who = c.farmer_name || t("the farmer");
  return `<div class="composer-wrap reply-wrap">
    <div class="composer-status" id="reply-hint">${esc(t("Reply to {name}: tap the mic and speak, or type. Check the words, then Send. PashuVaani puts it into {lang} for them.", { name: who, lang }))}</div>
    <form class="composer" id="reply-form" autocomplete="off">
      <input name="q" placeholder="${esc(t("Write to {name}, or tap the mic…", { name: who }))}" aria-label="${esc(t("Reply to the farmer"))}">
      <button type="submit" class="c-btn send" aria-label="${esc(t("Send reply"))}">${icon("send")}</button>
      <button type="button" class="mic-btn" id="reply-mic" aria-label="${esc(t("Record a voice reply"))}" aria-pressed="false">${icon("mic")}</button>
    </form></div>`;
}

// The doctor speaks; the words appear in the box as he talks. He checks or edits them, then taps Send.
// The voice note goes too, so the farmer hears the doctor's own voice as well as the words in their language.
function bindReply(c, refreshChat) {
  const form = $("#reply-form"), mic = $("#reply-mic"), hint = $("#reply-hint");
  if (!form) return;
  const input = form.q;
  const who = c.farmer_name || t("the farmer");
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
        rec.lang = LANG_BCP47[UI] || "en-IN";   // the doctor speaks the language their screen is in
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
    const typedBefore = input.value.trim();
    toggleRecording(mic, hint, async blob => {
      if (rec) await Promise.race([recDone, new Promise(r => setTimeout(r, 1500))]);
      rec = null;
      voice = blob;
      update();
      // No words from the browser (Firefox has no speech recognition, or it heard nothing):
      // let the server write it down, so the doctor can check the words before sending.
      if (input.value.trim() === typedBefore) {
        mic.classList.add("busy");
        hint.textContent = t("Writing down what you said…");
        try {
          const fd = new FormData();
          fd.append("audio", blob, blob.type.includes("ogg") ? "reply.ogg" : blob.type.includes("mp4") ? "reply.m4a" : "reply.webm");
          fd.append("lang", UI || "");
          const r = await api("/api/transcribe", { method: "POST", body: fd });
          if (r.text) {
            input.value = `${typedBefore ? `${typedBefore} ` : ""}${r.text}`.trim();
            hint.textContent = t("Check the words, change anything if needed, then tap Send to {name}.", { name: who });
          } else {
            hint.textContent = t("Could not make out the words. Speak again, or type, then tap Send.");
          }
        } catch (err) {
          console.error(err);
          hint.textContent = String(err).startsWith("Error: 503")
            ? t("Speech-to-text key not set (add GEMINI_API_KEY to .env). Type your reply, or tap Send to send the voice note as it is.")
            : t("Could not write down the words. Type your reply, or tap Send to send the voice note as it is.");
        }
        finally { mic.classList.remove("busy"); update(); }
      } else {
        hint.textContent = t("Check the words, change anything if needed, then tap Send to {name}.", { name: who });
      }
      input.focus();
    }, t("Listening… speak, then tap the mic again to stop"), 120);
  });

  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (recorder && recorder.state === "recording") return;   // stop the recording first
    if (mic.classList.contains("busy")) return;                // still writing down the words, or sending
    const text = input.value.trim();
    if (!text && !voice) return;
    const fd = new FormData();
    if (text) fd.append("text", text);
    if (voice) fd.append("audio", voice, voice.type.includes("ogg") ? "reply.ogg" : voice.type.includes("mp4") ? "reply.m4a" : "reply.webm");
    // show it in the chat straight away
    const chat = $("#case-chat .chat");
    if (chat) {
      chat.querySelector(".empty")?.remove();
      chat.insertAdjacentHTML("beforeend", `<div class="bub me pending"><div>${esc(text || `🎙️ ${t("Voice note")}`)}</div>
        <div class="meta">${esc(t("You, to the farmer"))} · ${esc(t("now"))}</div><div class="receipt">${esc(t("Sending to {name}…", { name: who }))}</div></div>`);
      const cc = $("#case-chat"); cc.scrollTop = cc.scrollHeight;
    }
    input.value = ""; voice = null; update();
    mic.classList.add("busy");
    hint.textContent = t("Sending… PashuVaani is putting it into {lang}", { lang: langName(c.language) || t("the farmer's language") });
    try {
      await api(`/api/cases/${c.id}/reply`, { method: "POST", body: fd });
      await refreshChat();
      hint.textContent = `✓ ${t("Sent to {name}. They are told about it when they open PashuVaani; you will see ✓✓ Seen here.", { name: who })}`;
    } catch (err) {
      console.error(err);
      app.querySelectorAll("#case-chat .pending").forEach(el => el.remove());
      input.value = text; update();
      hint.textContent = t("Could not send. Your text is back in the box; please try again.");
    } finally { mic.classList.remove("busy"); }
  });
}

function noteItem(n, withFarmer = true) {
  return `<div class="note ${n.read_at ? "read" : ""}">
    <div class="note-head">📝 <b>${esc(withFarmer ? t("Note from {name}", { name: n.farmer_name || t("a farmer") }) : t("Note for you"))}</b> · ${ago(n.created_at)}
      ${n.case_id && withFarmer ? `<a class="badge" href="${location.hash.split("/").slice(0, 3).join("/")}/case/${n.case_id}">${esc(t("Case #{n}", { n: n.case_id }))}</a>` : ""}
      ${n.read_at ? "" : `<button class="play" data-read-note="${n.id}">${icon("check")} ${esc(t("Mark read"))}</button>`}</div>
    <div>${esc(english() ? n.text_en || n.text : n.text || n.text_en)}</div>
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
    who: { name: d.doctor_name || t("Doctor"), role: hospLabel(d) },
    active,
    nav: [
      { key: "home", href: base, icon: "home", label: t("Dashboard") },
      { key: "cases", href: `${base}/cases`, icon: "clipboard", label: t("My cases") },
      { key: "attention", href: `${base}/cases?needs_human=1`, icon: "phone", label: t("Call back"), count: d.stats.needs_human },
      { key: "map", href: `${base}/map`, icon: "map", label: t("My area map") },
      { key: "telegram", href: `${base}/telegram`, icon: "phone", label: t("Cases on Telegram") },
    ],
  };
}

async function renderDoctorTelegram(vid) {
  const [d, tg] = await Promise.all([api(`/api/doctors/${vid}`), api(`/api/doctors/${vid}/telegram`)]);
  screen = { view: "cases", vet_id: d.id };
  const body = !tg.enabled
    ? `<p class="note">${esc(t("Telegram chat is not connected yet: add TELEGRAM_BOT_TOKEN to .env and restart."))}</p>`
    : `<section class="chat-apps">
        <div class="ca-text">
          <h2>${esc(t("New cases come to your phone"))}</h2>
          <p>${esc(t("Scan this code with your phone camera and tap Start. When a farmer reports a sick animal, every doctor gets a short summary. The first doctor to tap Accept takes the case; it is open for {n} minutes.", { n: tg.offer_minutes }))}</p>
          <p>${esc(t("After you accept, send a voice note or text in any language. The farmer hears it as a voice note in their own language. Ask any time: \"any cases available?\""))}</p>
          <p class="ca-status ${tg.linked ? "on" : ""}">${tg.linked ? "✅ " + esc(t("Your Telegram is connected")) : esc(t("Not connected yet"))}</p>
          ${tg.linked_doctors.length ? `<p class="small muted">${esc(t("Doctors receiving cases: {names}", { names: tg.linked_doctors.join(", ") }))}</p>` : ""}
        </div>
        <div class="ca-codes"><a class="ca-code" href="${esc(tg.link)}" target="_blank" rel="noopener">
          <img src="/api/doctors/${d.id}/telegram/qr.svg" alt="${esc(t("QR code to get cases on Telegram"))}" width="200" height="200">
          <b>Telegram</b><span>@${esc(tg.username)}</span>
        </a></div>
      </section>`;
  shell({ ...doctorNav(d, "telegram"),
    main: `<div class="page-title"><div><h1>${esc(t("Cases on Telegram"))}</h1>
      <div class="sub">${esc(t("Accept cases and answer farmers from your phone, like a delivery app."))}</div></div></div>${body}` });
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
      <div><div class="label">${esc(t("Most urgent case"))} · ${esc(top.farmer_name)}</div>
        <div class="title">${esc(conditionOf(top))}</div>
        <div class="small muted" style="margin-top:6px">${esc(animalLabel(top))} · ${esc(top.village || "")}</div></div>
      <div class="art" aria-hidden="true">${sp(top.species)[0]}</div>
      <div class="bar"><span>${icon("clock")} ${ago(top.created_at)}</span><span>${icon("pulse")} ${esc(top.urgency ? urg(top.urgency) : t("Not triaged yet"))}</span>
        <span>${icon("phone")} ${esc(top.farmer_phone || t("no phone"))}</span></div></a>`
    : `<div class="hero green"><div><div class="label">${esc(t("All clear"))}</div><div class="title">${esc(t("No open cases sent to you right now."))}</div></div><div class="art">✅</div></div>`;
  shell({ ...doctorNav(d, "home"),
    main: `
      <div class="page-title"><div><h1>${esc(t("Welcome, {name}", { name: d.doctor_name || t("Doctor") }))}</h1>
        <div class="sub">${esc(t("Every case the farmers report reaches you here, most urgent first."))}</div></div></div>
      ${await alertCards(myAlerts, `#/doctor/${d.id}/map`)}
      ${hero}
      <div class="quick">
        <a class="qa danger" href="${base}/cases?urgency=red"><span class="circle">${icon("alert")}</span>${esc(t("Red cases"))}</a>
        <a class="qa" href="${base}/cases?needs_human=1"><span class="circle">${icon("phone")}</span>${esc(t("Call back"))}</a>
        <a class="qa" href="${base}/cases?days=1&open_only=false"><span class="circle">${icon("calendar")}</span>${esc(t("Today"))}</a>
        <a class="qa" href="${base}/cases"><span class="circle">${icon("clipboard")}</span>${esc(t("All open"))}</a>
        <a class="qa" href="${base}/map"><span class="circle">${icon("map")}</span>${esc(t("Map"))}</a>
      </div>
      <div class="stats">
        <div class="stat red"><span>${esc(t("Red this week"))}</span><b>${d.stats.week.red}</b></div>
        <div class="stat yellow"><span>${esc(t("Yellow this week"))}</span><b>${d.stats.week.yellow}</b></div>
        <div class="stat green"><span>${esc(t("Green this week"))}</span><b>${d.stats.week.green}</b></div>
        <div class="stat"><span>${esc(t("Open cases"))}</span><b>${d.stats.open}</b></div>
      </div>
      <section><div class="section-head"><h2>${esc(t("Open cases sent to you"))}</h2><a class="small muted" href="${base}/cases?open_only=false">${esc(t("All cases"))}</a></div>
        <div class="list">${cases.map(c => caseCard(c, `${base}/case/${c.id}`)).join("") || `<div class="empty">${esc(t("No open cases."))}</div>`}</div></section>`,
    side: `
      ${commandBox(N('Try "show red cases this week" or "play the farmer\'s last voice note"'))}
      <div><div class="section-head"><h2>${esc(t("Notes from farmers"))}</h2>${notes.filter(n => !n.read_at).length ? `<span class="badge red">${esc(t("{n} new", { n: notes.filter(n => !n.read_at).length }))}</span>` : ""}</div>
        <div class="list">${notes.slice(0, 6).map(n => noteItem(n)).join("") || `<div class="empty" style="padding:14px">${esc(t("No notes yet. Farmers can say \"tell the doctor…\"."))}</div>`}</div></div>
      <div><h2 style="margin-bottom:12px">${esc(t("Call back queue"))}</h2>
        <div class="list-card">${callBack.map(c => `<a class="li" href="${base}/case/${c.id}"><span class="dotcol"><span class="dot ${esc(c.urgency)}"></span></span>
          <div class="grow"><div class="k">${esc(c.village || "")} · ${ago(c.created_at)}</div><div class="v">${esc(c.farmer_name)}</div></div>
          ${icon("right")}</a>`).join("") || `<div class="empty" style="margin:10px 0">${esc(t("Nobody waiting."))}</div>`}</div></div>
      <div class="mini-stats">
        <div class="stat"><span>${esc(t("Waiting"))}</span><b>${d.stats.needs_human}</b></div>
        <div class="stat"><span>${esc(t("Open"))}</span><b>${d.stats.open}</b></div>
        <div class="stat"><span>${esc(t("Cases"))}</span><b>${cases.length}</b></div>
      </div>` });
  bindNotes();
  bindCommands();
}

function filterChips(baseHref, q) {
  const chip = (label, key, val) => {
    const on = q.get(key) === String(val);
    const nq = new URLSearchParams(q);
    // "Open only" is on by default, so turning it off must say so ("false"), or it comes straight back on
    if (on) key === "open_only" ? nq.set(key, "false") : nq.delete(key);
    else nq.set(key, val);
    return `<a class="chip" aria-pressed="${on}" href="${baseHref}?${nq}">${esc(t(label))}</a>`;
  };
  return `<div class="chips">${chip(N("Open only"), "open_only", "true")} ${chip(N("Red"), "urgency", "red")} ${chip(N("Yellow"), "urgency", "yellow")}
    ${chip(N("Green"), "urgency", "green")} ${chip(N("Today"), "days", 1)} ${chip(N("This week"), "days", 7)} ${chip(N("Call back"), "needs_human", 1)}</div>`;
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
  // with only "Open only" on, the doctor also sees what they closed lately (on Telegram or here), greyed out
  const plain = q.get("open_only") === "true" && [...q.keys()].every(k => k === "open_only");
  const recent = plain ? (await api(`/api/cases?vet_id=${d.id}&days=7`)).filter(c => !OPEN.has(c.status) && (c.urgency || c.condition_en || c.claimed_at))   // not empty starts
    .sort((a, b) => (b.closed_at || b.updated_at || 0) - (a.closed_at || a.updated_at || 0)) : [];
  screen = { view: "cases", vet_id: d.id };
  shell({ ...doctorNav(d, q.get("needs_human") === "1" ? "attention" : "cases"),
    main: `<div class="page-title"><div><h1>${esc(q.get("needs_human") === "1" ? t("Call back") : t("My cases"))}</h1>
        <div class="sub">${esc(t("{n} cases sent to you, most urgent first.", { n: cases.length }))}</div></div></div>
      ${filterChips(`${base}/cases`, q)}
      <div class="list">${cases.map(c => caseCard(c, `${base}/case/${c.id}`)).join("") || `<div class="empty">${esc(t("No cases match."))}</div>`}</div>
      ${recent.length ? `<section><div class="section-head"><h2>${esc(t("Closed in the last 7 days"))}</h2>
          <a class="small muted" href="${base}/cases?open_only=false">${esc(t("All cases"))}</a></div>
        <div class="list">${recent.map(c => caseCard(c, `${base}/case/${c.id}`)).join("")}</div></section>` : ""}`,
    side: commandBox(N('Try "show yellow cases today"')) });
  bindCommands();
}

async function renderStaffFarmer(fid, base, navData, vetId) {
  const [{ f, main: herdMain, side: herdSide }] = await Promise.all([renderFarmerAnimals(fid, base)]);
  screen = { view: "farmer", farmer_id: f.id, farmer_name: f.name, vet_id: vetId };
  shell({ ...navData,
    main: `<a class="back" href="javascript:history.back()">${icon("back")} ${esc(t("Back"))}</a>
      <div class="page-title"><div><h1>${esc(f.name || t("Farmer"))}</h1>
        <div class="sub">${esc([f.village, f.district, f.state].filter(Boolean).join(", ") || t("Location not shared"))} · ${esc(t("speaks {lang}", { lang: langName(f.language) || "—" }))}</div></div>
        ${f.phone ? `<a class="btn call" href="${tel(f.phone)}">${icon("phone")} ${esc(t("Call {name}", { name: firstName(f.name) }))}</a>` : ""}</div>
      <section><div class="section-head"><h2>${esc(t("Cases"))}</h2></div>
        <div class="list">${f.cases.filter(c => c.status !== "info" && (!vetId || c.vet_hospital_id === vetId)).map(c => caseCard(c, `${base}/case/${c.id}`, { showFarmer: false })).join("") || `<div class="empty">${esc(t("No cases yet."))}</div>`}</div></section>
      <section><div class="section-head"><h2>${esc(t("Message log"))}</h2></div>${logFilters("staff")}
        <div class="list" style="margin-top:12px">${messageLog(f.messages, { farmerName: firstName(f.name), caseHref: id => `${base}/case/${id}` })}</div></section>`,
    side: `${vetId ? commandBox(N('Try "play the farmer\'s last voice note"')) : ""}
      <div><h2 style="margin-bottom:12px">${esc(t("Herd · {n} animals", { n: herdTotal(f.animals) }))}</h2>${herdTiles(f.animals, a => `${base}/animal/${a.id}`)}</div>${herdSide}` });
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
    const d = (districts[c.district || t("Unknown")] ||= { red: 0, yellow: 0, green: 0, total: 0, reportable: 0 });
    d.total++; if (c.urgency) d[c.urgency]++; if (c.reportable_disease) d.reportable++;
  });
  const chips = `<div class="chips"><a class="chip" aria-pressed="${!district}" href="${base}/map">${esc(t("All districts"))}</a>
    ${Object.keys(districts).sort().map(n => `<a class="chip" aria-pressed="${district === n}" href="${base}/map?district=${encodeURIComponent(n)}">${esc(n)}</a>`).join("")}</div>`;
  const reportable = cases.filter(c => c.reportable_disease);
  shell({ ...navData,
    main: `
      <div class="page-title"><div><h1>${esc(t(title))}</h1><div class="sub">${esc(t(sub))}</div></div>
        </div>
      ${await alertCards(data.alerts, `${base}/map?focus=alerts`)}
      ${vetId ? "" : chips}
      <div class="map-card"><div id="map" role="application" aria-label="${esc(t("Map of cases"))}"></div>
        <div class="legend"><span><span class="dot red"></span>${esc(t("Red"))}</span><span><span class="dot yellow"></span>${esc(t("Yellow"))}</span><span><span class="dot green"></span>${esc(t("Green"))}</span>
          <span>▢ ${esc(t("vet hospital"))}</span><span>◯ ${esc(t("outbreak zone (10 km)"))}</span><span>${esc(t("Bigger dot = reportable disease"))}</span><span class="credit">© OpenStreetMap</span></div></div>
      ${vetId ? "" : `<div class="stats">${Object.entries(districts).sort().map(([n, d]) => `<a class="stat" href="${base}/map?district=${encodeURIComponent(n)}">
        <span>${esc(n)}</span><b>${d.total}</b><span><span class="dot red"></span> ${d.red} · <span class="dot yellow"></span> ${d.yellow} · <span class="dot green"></span> ${d.green}</span></a>`).join("")}
        <div class="stat"><span>${esc(t("Reportable cases"))}</span><b>${data.cases.filter(c => c.reportable_disease).length}</b><span>${esc(t("last 30 days"))}</span></div></div>`}`,
    side: `
      ${vetId ? commandBox(N('Try "show red cases"')) : busiestAreas(cases)}
      <div><h2 style="margin-bottom:12px">${esc(t("Reportable diseases"))}</h2>
        <div class="list-card">${reportable.map(c => `<a class="li" href="${base}/case/${c.id}"><span class="dotcol"><span class="dot ${esc(c.urgency)}"></span></span>
          <div class="grow"><div class="k">${esc(c.village || "")}, ${esc(c.district || "")} · ${ago(c.created_at)}</div><div class="v">${esc(disease(c.reportable_disease))}</div>
          <div class="k">${esc(c.farmer_name)} · ${esc(animalLabel(c))}</div></div></a>`).join("") || `<div class="empty" style="margin:10px 0">${esc(t("None in this area."))}</div>`}</div></div>` });
  bindCommands();

  if (mapInstance) { mapInstance.remove(); mapInstance = null; }
  mapInstance = L.map("map", { zoomControl: true, scrollWheelZoom: false, attributionControl: false });
  // the mouse wheel scrolls the page until the map is clicked
  mapInstance.on("click focus", () => mapInstance.scrollWheelZoom.enable());
  mapInstance.on("mouseout", () => mapInstance.scrollWheelZoom.disable());
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 18 }).addTo(mapInstance);
  const color = u => ({ red: "#d24848", yellow: "#e0a820", green: "#24895b" }[u] || "#888");
  const pts = [];
  cases.forEach(c => {
    pts.push([c.lat, c.lon]);
    L.circleMarker([c.lat, c.lon], { radius: c.reportable_disease ? 11 : 7, color: "#fff", weight: 2, fillColor: color(c.urgency), fillOpacity: .95 })
      .addTo(mapInstance)
      .bindPopup(`<b>${esc(conditionOf(c))}</b><br>${esc(c.farmer_name)} · ${esc(animalLabel(c))}<br>${esc(c.doctor_name || "")}<br><a href="${base}/case/${c.id}">${esc(t("Open case"))}</a>`);
  });
  data.hospitals.filter(h => h.lat != null && h.lon != null && (!vetId || h.id === vetId)).forEach(h => L.marker([h.lat, h.lon], {
    title: h.name,
    icon: L.divIcon({ className: "", html: '<div style="width:16px;height:16px;background:#fff;border:2px solid #5a5f94;border-radius:4px;font:bold 11px/12px Inter,sans-serif;color:#5a5f94;text-align:center">+</div>', iconSize: [16, 16] }),
  }).addTo(mapInstance).bindPopup(`<b>${esc(h.doctor_name || "")}</b><br>${esc(h.name)}<br>${esc(h.phone)}`));
  data.alerts.forEach(a => L.circle([a.center_lat, a.center_lon], { radius: 10000, color: "#d24848", weight: 2, fillOpacity: .07 })
    .addTo(mapInstance).bindPopup(`${esc(t("Outbreak alert: {name}", { name: a.disease_name }))} (${a.case_ids.length})`));
  if (params.get("focus") === "alerts" && data.alerts.length) mapInstance.setView([data.alerts[0].center_lat, data.alerts[0].center_lon], 11);
  else if (pts.length) mapInstance.fitBounds(pts, { padding: [30, 30], maxZoom: 12 });
  else mapInstance.setView([21, 79], 5);
}

/* ------------------------------------------------------------------ district: the official's own district */

// A district official (district animal husbandry officer) looks after one district: here Kanchipuram, the pilot
// district. They see only that district: its farms, their animals, open cases, the doctors and outbreaks.

const URG_RANK = { red: 3, yellow: 2, green: 1 };
const worstOf = cases => cases.slice().sort((a, b) => (URG_RANK[b.urgency] || 0) - (URG_RANK[a.urgency] || 0))[0];
const animalName = a => (english() ? a.name_en || a.name : a.name || a.name_en);
const emojiOf = sp => (SPECIES[sp] || SPECIES.other)[0];
function herdChips(animals) {
  return animals.map(a => {
    const [emoji, one, many] = SPECIES[a.species] || SPECIES.other;
    return `<span class="v3d-chip">${emoji} ${a.name ? esc(animalName(a)) : (a.count || 1) > 1 ? `${esc(t(many))} × ${a.count}` : esc(t(one))}</span>`;
  }).join("");
}
function herdTotals(animals) {   // { cow: 3, goat: 5 }
  const n = {};
  animals.forEach(a => { n[a.species] = (n[a.species] || 0) + (a.count || 1); });
  return n;
}
const herdLine = animals => Object.entries(herdTotals(animals)).map(([sp, n]) => `${emojiOf(sp)} ${n}`).join("  ");

function districtFarmCard(f, docs) {
  const open = f.cases.filter(c => c.open);
  const doctors = [...new Set(open.map(c => c.vet_hospital_id).filter(Boolean))].map(id => docs.find(d => d.id === id)).filter(Boolean);
  const kmTo = d => f.doctor_km?.[d.id];
  return `
    <div class="v3d-card-head"><div class="initials">${esc(initials(f.name || "?"))}</div>
      <div class="grow"><b>${esc(f.name || t("Farmer"))}</b><div class="k">${esc([f.village, f.district].filter(Boolean).join(", "))}${f.language ? ` · ${esc(t("speaks {lang}", { lang: langName(f.language) || "—" }))}` : ""}</div></div>
      <button class="btn icon-only" type="button" data-dh-back aria-label="${esc(t("Close"))}">✕</button></div>
    <div class="v3d-sec"><div class="k">${esc(t("Animals"))}</div><div class="v3d-chips">${herdChips(f.animals) || `<span class="k">${esc(t("None told yet"))}</span>`}</div></div>
    <div class="v3d-sec"><div class="k">${esc(t("Cases"))}</div>
      ${f.cases.map(c => `<a class="v3d-case" href="#/district/case/${c.id}"><span class="dot ${esc(c.urgency || "")}"></span>
        <span class="grow"><b>${esc(conditionOf(c))}</b><span class="k">${esc(animalLabel(c))} · ${esc(statusLabel(c.status))} · ${ago(c.created_at)}</span></span>
        ${c.reportable_disease ? `<span class="badge alert">${esc(disease(c.reportable_disease))}</span>` : ""}</a>`).join("") || `<div class="k">${esc(t("No cases in the last 30 days."))}</div>`}</div>
    <div class="v3d-sec"><div class="k">${esc(t("Doctor attending"))}</div>
      ${doctors.length ? doctors.map(d => `<button type="button" class="v3d-doc dh-doclink" data-doc="${d.id}">🩺 <b>${esc(d.doctor_name || d.name)}</b>${kmTo(d) != null ? `<span class="k"> · ${esc(t("{km} km away", { km: Math.round(kmTo(d)) }))}</span>` : ""}</button>`).join("")
        : open.length ? `<div class="v3d-doc v3d-warn">${esc(t("No doctor assigned yet"))}</div>` : `<div class="k">${esc(t("No open case"))}</div>`}</div>
    <div class="dh-actions">${f.phone ? `<a class="btn call" href="${tel(f.phone)}">${icon("phone")} ${esc(t("Call"))}</a>` : ""}
      <a class="btn dark" href="#/district/farmer/${f.id}">${esc(t("Open farmer"))} ${icon("right")}</a></div>`;
}

function districtDoctorCard(d, farmers) {
  const theirs = farmers.filter(f => d.farmer_ids.includes(f.id));
  return `
    <div class="v3d-card-head"><div class="initials">🩺</div>
      <div class="grow"><b>${esc(d.doctor_name || d.name)}</b><div class="k">${esc(hospLabel(d))}${d.district ? ` · ${esc(d.district)}` : ""}</div></div>
      <button class="btn icon-only" type="button" data-dh-back aria-label="${esc(t("Close"))}">✕</button></div>
    <div class="v3d-sec"><div class="k">${esc(t("Attending"))}</div>
      ${theirs.map(f => { const w = worstOf(f.cases.filter(c => c.open && c.vet_hospital_id === d.id)); return `<button class="v3d-case" type="button" data-farm="${f.id}"><span class="dot ${esc(w?.urgency || "")}"></span>
        <span class="grow"><b>${esc(f.name)}</b><span class="k">${esc(f.village || "")}${f.doctor_km?.[d.id] != null ? ` · ${esc(t("{km} km away", { km: Math.round(f.doctor_km[d.id]) }))}` : ""}${w ? ` · ${esc(conditionOf(w))}` : ""}</span></span></button>`; }).join("") || `<div class="k">${esc(t("No open cases right now."))}</div>`}</div>
    ${d.phone ? `<div class="dh-actions"><a class="btn call" href="${tel(d.phone)}">${icon("phone")} ${esc(t("Call"))}</a></div>` : ""}`;
}

let districtScene = null;   // the 3D district (district3d.js), disposed when the page changes

async function renderDistrictHome(params) {
  const v = await api("/api/district");
  const D = v.district;
  screen = { view: "map" };

  const farms = v.farmers;
  farms.forEach(f => {
    f._open = f.cases.filter(c => c.open);
    f._worst = worstOf(f._open);
    f._waiting = f._open.some(c => !c.vet_hospital_id);
    const herd = Object.entries(herdTotals(f.animals)).sort((a, b) => b[1] - a[1]);
    f._emoji = emojiOf(f._worst?.species || herd[0]?.[0] || "other");
  });
  farms.sort((a, b) => (URG_RANK[b._worst?.urgency] || 0) - (URG_RANK[a._worst?.urgency] || 0) || b._waiting - a._waiting || a.name.localeCompare(b.name));
  const open = farms.flatMap(f => f._open);
  const animals = farms.reduce((n, f) => n + f.animals.reduce((m, a) => m + (a.count || 1), 0), 0);
  const herd = herdTotals(farms.flatMap(f => f.animals));
  const n = u => open.filter(c => c.urgency === u).length;
  const waiting = open.filter(c => !c.vet_hospital_id).length;
  const FILTERS = [["all", t("All farms")], ["open", t("Open cases")], ["red", t("Emergency")], ["waiting", t("Waiting for a doctor")]];
  let filter = "all";
  const keep = f => filter === "all" || (filter === "open" ? f._open.length : filter === "red" ? f._worst?.urgency === "red" : f._waiting);

  shell({ ...districtNav(params.get("focus") === "alerts" ? "outbreaks" : "home", v.alerts.length), pageClass: "dh",
    main: `
      <div class="page-title"><div><h1>${esc(t("{name} district", { name: D.name }))}</h1>
        <div class="sub">${esc(D.state)} · ${esc(t("Every farm, its animals, open cases, the doctors on their way and the outbreak zones."))}</div></div></div>
      <div class="dh-stats">
        <div class="stat"><span>${esc(t("Farmers"))}</span><b>${farms.length}</b><span>${esc(t("who shared a location"))}</span></div>
        <div class="stat"><span>${esc(t("Animals"))}</span><b>${animals}</b><span class="dh-herd">${Object.entries(herd).map(([sp, c]) => `${emojiOf(sp)} ${c}`).join(" ") || "—"}</span></div>
        <div class="stat ${n("red") ? "hot" : ""}"><span>${esc(t("Open cases"))}</span><b>${open.length}</b><span><span class="dot red"></span> ${n("red")} · <span class="dot yellow"></span> ${n("yellow")} · <span class="dot green"></span> ${n("green")}</span></div>
        <div class="stat ${waiting ? "hot" : ""}"><span>${esc(t("Waiting for a doctor"))}</span><b>${waiting}</b><span>${esc(t("open cases with no doctor"))}</span></div>
        <div class="stat"><span>${esc(t("Doctors"))}</span><b>${v.doctors.length}</b><span>${esc(t("serving this district"))}</span></div>
        <div class="stat ${v.alerts.length ? "hot" : ""}"><span>${esc(t("Outbreak zones"))}</span><b>${v.alerts.length}</b><span>${esc(t("10 km around 3+ cases"))}</span></div>
      </div>
      <div class="dh-body">
        <div class="dh-mapcard">
          <div id="d3" class="d3" role="application" aria-label="${esc(t("3D view of {name} district", { name: D.name }))}"><div class="d3-loading">${esc(t("Building the district…"))}</div></div>
          <div class="dh-tools">
            <button type="button" class="btn dh-fit">${icon("map")} ${esc(t("Whole district"))}</button>
            ${v.alerts.map(a => `<button type="button" class="btn dh-zone" data-alert="${a.id}">⚠ ${esc(disease(a.disease))}</button>`).join("")}
          </div>
          <div class="d3-help">${esc(t("Drag to turn · scroll to zoom · right-drag to move · click a farm"))}</div>
          <div class="dh-legend">
            <span><span class="dh-key u-red"></span>${esc(t("Emergency"))}</span><span><span class="dh-key u-yellow"></span>${esc(t("Vet within 24 h"))}</span>
            <span><span class="dh-key u-green"></span>${esc(t("Home care"))}</span><span><span class="dh-key u-none"></span>${esc(t("No open case"))}</span>
            <span>🩺 ${esc(t("Vet clinic"))}</span><span><i class="dh-route"></i>${esc(t("Doctor looking after a farm"))}</span>
            <span><span class="ring"></span>${esc(t("Outbreak zone (10 km)"))}</span>
          </div>
        </div>
        <aside class="dh-side" id="dh-side" aria-live="polite"></aside>
      </div>` });
  bindCommands();

  const side = $("#dh-side"), box = $("#d3");
  const drawList = () => {
    const shown = farms.filter(keep);
    side.innerHTML = `
      <div class="chips dh-filters">${FILTERS.map(([k, label]) => `<button type="button" class="chip" data-filter="${k}" aria-pressed="${filter === k}">${esc(label)}</button>`).join("")}</div>
      <h3>${esc(t("Farms"))} <span>${shown.length}</span></h3>
      <div class="dh-list">${shown.map(f => `<button type="button" class="dh-li" data-farm="${f.id}">
        <span class="dh-farm sm u-${f._worst?.urgency || "none"}">${f._emoji}</span>
        <span class="grow"><b>${esc(f.name)}</b><span class="k">${esc(f.village || "")} · ${herdLine(f.animals)}</span>
          ${f._worst ? `<span class="k2">${esc(conditionOf(f._worst))} · ${f._waiting ? `<span class="v3d-warn">${esc(t("No doctor yet"))}</span>` : esc(f._worst.doctor_name || "")}</span>` : ""}</span></button>`).join("")
        || `<div class="k dh-none">${esc(t("No farm matches."))}</div>`}</div>
      ${v.doctors.length ? `<h3>${esc(t("Doctors"))} <span>${v.doctors.length}</span></h3>
      <div class="dh-list">${v.doctors.map(d => `<button type="button" class="dh-li" data-doc="${d.id}"><span class="dh-farm sm doc">🩺</span>
        <span class="grow"><b>${esc(d.doctor_name || d.name)}</b><span class="k">${esc(hospLabel(d))}</span>
        <span class="k2">${esc(t("attending {n}", { n: d.farmer_ids.length }))}</span></span></button>`).join("")}</div>` : ""}`;
  };
  const showFarm = id => {
    const f = farms.find(x => x.id === id);
    if (!f) return;
    side.innerHTML = `<div class="dh-card">${districtFarmCard(f, v.doctors)}</div>`;
    districtScene?.select(id);
    districtScene?.focusFarm(id);
  };
  const showDoctor = id => {
    const d = v.doctors.find(x => x.id === id);
    if (!d) return;
    side.innerHTML = `<div class="dh-card">${districtDoctorCard(d, farms)}</div>`;
    districtScene?.select(null);
    districtScene?.focusDoctor(id);
  };
  const back = () => { districtScene?.select(null); drawList(); districtScene?.overview(); };
  side.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.filter) { filter = b.dataset.filter; districtScene?.setFilter(keep); drawList(); }
    else if (b.dataset.farm) showFarm(Number(b.dataset.farm));
    else if (b.dataset.doc) showDoctor(Number(b.dataset.doc));
    else if (b.hasAttribute("data-dh-back")) back();
  });
  app.querySelector(".dh-tools").addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b || !districtScene) return;
    if (b.classList.contains("dh-fit")) back();
    else if (b.dataset.alert) districtScene.focusAlert(Number(b.dataset.alert));
  });
  drawList();

  try {
    const { mountDistrict } = await import("/static/district3d.js?v=85");
    if (!document.body.contains(box)) return;          // the user moved on while it loaded
    box.innerHTML = "";
    districtScene = await mountDistrict(box, v, {
      esc,
      labels: { condition: c => conditionOf(c), noCase: t("No open case"), zone: n => t("{n} cases · 10 km zone", { n }) },
      onSelect: s => (s.kind === "farmer" ? showFarm(s.id) : showDoctor(s.id)),
    });
    if (!document.body.contains(box)) { districtScene.dispose(); districtScene = null; return; }
    if (params.get("focus") === "alerts" && v.alerts.length) districtScene.focusAlert(v.alerts[0].id);
    else districtScene.overview();
  } catch (e) {
    console.error(e);
    box.innerHTML = `<div class="d3-loading">${esc(t("The 3D view could not open on this device."))}</div>`;
  }
}

function districtNav(active, alerts) {
  return {
    who: { name: t("District official"), role: "Kanchipuram, Tamil Nadu" },
    active,
    nav: [
      { key: "home", href: "#/district", icon: "village", label: t("My district") },
      { key: "cases", href: "#/district/cases", icon: "clipboard", label: t("Cases") },
      { key: "outbreaks", href: "#/district?focus=alerts", icon: "alert", label: t("Outbreaks"),
        count: Array.isArray(alerts) ? alerts.length : alerts },
      { key: "telegram", href: "#/district/telegram", icon: "phone", label: t("Emergencies on Telegram") },
    ],
  };
}

async function renderDistrictTelegram() {
  const [tg, alerts] = await Promise.all([api("/api/officials/telegram"), api("/api/alerts")]);
  screen = { view: "cases" };
  const body = !tg.enabled
    ? `<p class="note">${esc(t("Telegram chat is not connected yet: add TELEGRAM_BOT_TOKEN to .env and restart."))}</p>`
    : `<section class="chat-apps">
        <div class="ca-text">
          <h2>${esc(t("Every emergency reaches your phone at once"))}</h2>
          <p>${esc(t("Scan this code with your phone camera and tap Start. When a farmer reports an emergency, PashuVaani does not wait for the farmer to confirm: you get the case straight away with the farmer's phone number and location. The farmer is told to call 1962 and that help is coming."))}</p>
          <p>${esc(t("Tap \"I am calling the farmer\" when you take it. The farmer is told who is calling, and the other officials see that you have it. The doctors get the same case at the same time."))}</p>
          <p class="ca-status ${tg.linked ? "on" : ""}">${tg.linked ? "✅ " + esc(t("Your Telegram is connected")) : esc(t("Not connected yet"))}</p>
        </div>
        <div class="ca-codes"><a class="ca-code" href="${esc(tg.link)}" target="_blank" rel="noopener">
          <img src="/api/officials/telegram/qr.svg" alt="${esc(t("QR code to get emergencies on Telegram"))}" width="200" height="200">
          <b>Telegram</b><span>@${esc(tg.username)}</span>
        </a></div>
      </section>`;
  shell({ ...districtNav("telegram", alerts),
    main: `<div class="page-title"><div><h1>${esc(t("Emergencies on Telegram"))}</h1>
      <div class="sub">${esc(t("For the district veterinary officer or the 1962 desk."))}</div></div></div>${body}` });
}

async function renderDistrictCases(params) {
  const [{ q, cases }, alerts] = await Promise.all([casesFor(params, { mine: "true" }), api("/api/alerts")]);
  screen = { view: "cases" };
  shell({ ...districtNav("cases", alerts),
    main: `<div class="page-title"><div><h1>${esc(t("Cases in {name}", { name: "Kanchipuram" }))}</h1><div class="sub">${esc(t("{n} cases in your district, most urgent first.", { n: cases.length }))}</div></div></div>
      ${filterChips("#/district/cases", q)}
      <div class="list">${cases.map(c => caseCard(c, `#/district/case/${c.id}`)).join("") || `<div class="empty">${esc(t("No cases match."))}</div>`}</div>`,
    side: busiestAreas(cases) });
}

/* ------------------------------------------------------------------ router */

async function route() {
  const [path, qs] = location.hash.replace(/^#/, "").split("?");
  const params = new URLSearchParams(qs || "");
  const p = (path || "/").split("/").filter(Boolean);
  if (mapInstance) { mapInstance.remove(); mapInstance = null; }
  if (districtScene) { districtScene.dispose(); districtScene = null; }
  if (chatPoll) { clearInterval(chatPoll); chatPoll = null; }
  talkSend = null;
  const role = roleOf(location.hash);
  await useLang(role ? roleLang(role) : "en");
  await getStatus();
  try {
    if (!p.length) await renderChooser();
    else if (p[0] === "farmers") await renderFarmerPicker();
    else if (p[0] === "doctors") await renderDoctorPicker();
    else if (p[0] === "farmer") {
      const fid = p[1];
      if (p[2] === "log") await renderFarmerLog(fid);
      else if (p[2] === "telegram") await renderFarmerTelegram(fid);
      else if (p[2] === "animals") await renderFarmerAnimals(fid);
      else if (p[2] === "cases") await renderFarmerCases(fid);
      else if (p[2] === "animal") {
        const f = await api(`/api/farmers/${fid}`);
        await renderAnimal(p[3], { role: "farmer", navData: farmerNav(f, "animals"), base: `#/farmer/${fid}` });
      }
      else if (p[2] === "case") {
        const f = await api(`/api/farmers/${fid}`);
        await renderCase(p[3], { role: "farmer", navData: farmerNav(f, "cases"), backHref: `#/farmer/${fid}/cases`, backLabel: t("My cases") });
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
      else if (p[2] === "telegram") await renderDoctorTelegram(vid);
      else if (p[2] === "case" || p[2] === "farmer" || p[2] === "map" || p[2] === "animal") {
        const d = await api(`/api/doctors/${vid}`);
        if (p[2] === "case") await renderCase(p[3], { role: "doctor", vetId: vid, base, navData: doctorNav(d, "cases"), backHref: `${base}/cases`, backLabel: t("My cases") });
        else if (p[2] === "farmer") await renderStaffFarmer(p[3], base, doctorNav(d, "cases"), vid);
        else if (p[2] === "animal") await renderAnimal(p[3], { role: "doctor", vetId: vid, base, navData: doctorNav(d, "cases") });
        else await renderMapPage({ navData: doctorNav(d, "map"), base, vetId: vid, params, title: N("My area"), sub: N("Your cases from the last 30 days where the farmer shared a location.") });
      } else await renderDoctorHome(vid);
    } else if (p[0] === "district") {
      const alerts = p[1] ? await api("/api/alerts") : null;
      if (p[1] === "cases") await renderDistrictCases(params);
      else if (p[1] === "telegram") await renderDistrictTelegram();
      else if (p[1] === "case") await renderCase(p[2], { role: "district", base: "#/district", navData: districtNav("cases", alerts), backHref: "javascript:history.back()", backLabel: t("Back") });
      else if (p[1] === "farmer") await renderStaffFarmer(p[2], "#/district", districtNav("cases", alerts), null);
      else if (p[1] === "animal") await renderAnimal(p[2], { role: "district", base: "#/district", navData: districtNav("cases", alerts) });
      else await renderDistrictHome(params);   // also #/district/map from older links
    } else await renderChooser();
  } catch (e) {
    app.className = "frame bare";
    app.innerHTML = `<div class="chooser"><a class="back" href="#/">${icon("back")} ${esc(t("Start again"))}</a><div class="empty" style="margin-top:20px">${esc(t("Could not load:"))} ${esc(e.message)}</div></div>`;
    console.error(e);
  }
  bindLangPicker();
  updateVoiceControlText();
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

// Phrases the server asks the app to say; listed here so the translation scripts pick them up.
const SERVER_SAYS = [N("Opening {name}."), N("Calling the animal ambulance, 1962."),
  N("Voice control is off. Tap the mic to start again."), N("Welcome, {name}."),
  N("Starting a new conversation. Tell me about the animal."), N("I can only open your own cases."),
  N("Sorry, I did not understand. Say help to hear what you can ask."),
  N("Sorry, I could not hear clearly. Please speak again."),
  N("You can say: my animals, my cases, new problem, read this, back, or just tell me about your sick animal."),
  N("You can say: show red cases this week, open case 12, play the farmer's last voice note, call the farmer, read this, or back."),
  N("You can say: show outbreak alerts, show red cases this week, open case 12, read this, or back."),
  N("You can say: I am a farmer, I am a doctor, or district official.")];

// Buttons that cannot be undone wait for a spoken "yes".
const VC_DANGER = "[data-close], [data-clear-human], button[value=clear], #reply-form .send";
let pendingConfirm = null;

const vcLabel = el => (el.getAttribute("aria-label") || el.querySelector("h2, b, .t")?.textContent
  || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60);

// Every button and link visible now, numbered, so "open my animals" can press the right one.
function collectActions() {
  const out = [];
  let i = 0;
  app.querySelectorAll("a[href], button, [role=button]").forEach(el => {
    if (!el.getClientRects().length || el.closest("[hidden]") || el.disabled) return;
    const label = vcLabel(el);
    if (!label) return;
    el.dataset.vc = String(++i);
    out.push({ id: String(i), label });
  });
  return out.slice(0, 80);
}

function screenContext() {
  const p = location.hash.replace(/^#\/?/, "").split("?")[0].split("/").filter(Boolean);
  const role = roleOf(location.hash) || "";
  const ctx = { ...screen, role, lang: UI, pending_confirm: !!pendingConfirm, actions: collectActions() };
  if (role === "farmer" && p[1]) {
    ctx.farmer_id = Number(p[1]);
    ctx.view = !p[2] || p[2] === "c" ? "chat" : p[2];
  } else if (!role) ctx.view = p[0] || "start";
  return ctx;
}

// Wait until the app has finished talking (Sarvam voice or the browser's voice), at most 60 s.
function waitIdle(maxMs = 60000) {
  const t0 = Date.now();
  return new Promise(res => {
    const tick = () => {
      const talking = !player.paused && !player.ended;
      const tts = "speechSynthesis" in window && speechSynthesis.speaking;
      if ((!talking && !tts) || Date.now() - t0 > maxMs) res(); else setTimeout(tick, 150);
    };
    setTimeout(tick, 250);
  });
}

// Say something in the screen's language: Sarvam's voice for Indian languages, the browser's for English.
async function vcSay(text, lang = UI) {
  if (!text) return;
  if (lang !== "en") {
    try {
      const r = await api("/api/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, lang }) });
      if (r.url && await playAudio(r.url)) { await waitIdle(); return; }
    } catch { /* fall back to the browser's voice */ }
  }
  speak(text, lang);
  await waitIdle();
}

function pageText() {
  const chat = [...app.querySelectorAll("#chat-scroll .bub:not(.me):not(.typing)")].pop();
  if (chat) return chat.firstElementChild?.textContent.trim() || chat.textContent.trim();
  const bits = [...app.querySelectorAll("h1, .page-title .sub, .hero .title, .lead, .chat-empty p, main h2")]
    .map(el => el.textContent.replace(/\s+/g, " ").trim()).filter(Boolean);
  return [...new Set(bits)].slice(0, 6).join(". ").slice(0, 450);
}

function roleHome() {
  const p = location.hash.replace(/^#\/?/, "").split("?")[0].split("/");
  if (p[0] === "farmer" && p[1]) return `#/farmer/${p[1]}`;
  if (p[0] === "doctor" && p[1]) return `#/doctor/${p[1]}`;
  if (p[0] === "district") return "#/district";
  return "#/";
}

let talkSend = null;   // set by the farmer's chat page: sends a voice note to PashuVaani

// The farmer described the animal to the voice control: hand the same recording to the chat.
async function describeProblem(src, heard) {
  const home = roleHome();
  if (!$("#talk-form")) await navigateTo(home);
  if (!talkSend) return;
  const fd = new FormData();
  if (src.blob) {
    fd.append("audio", src.blob, src.blob.type.includes("ogg") ? "note.ogg" : src.blob.type.includes("mp4") ? "note.m4a" : "note.webm");
    if (heard) fd.append("transcript", heard);
  } else fd.append("text", heard || src.text || "");
  await talkSend(fd, src.blob ? `🎙️ ${heard || t("Voice note")}` : (heard || src.text));
}

async function applyResult(r, src = {}) {
  const v = r.view || {};
  const said = r.say ? t(r.say, r.say_vars || {}) : r.speech;
  feedback(r.transcript, said);
  if (v.name !== "yes" && v.name !== "no") pendingConfirm = null;
  switch (v.name) {
    case "press": {
      const el = app.querySelector(`[data-vc="${CSS.escape(String(v.action_id))}"]`);
      if (!el) { await vcSay(t("Sorry, I did not understand. Say help to hear what you can ask.")); return; }
      if (el.matches(VC_DANGER)) {
        pendingConfirm = el;
        const q = t("Are you sure: {name}? Say yes or no.", { name: vcLabel(el) });
        feedback(r.transcript, q);
        await vcSay(q);
        return;
      }
      el.click();
      if (!el.matches("[data-play], [data-tts], [data-listen], [data-speak], [data-say-en]")) await vcSay(said);
      return;
    }
    case "yes": {
      const el = pendingConfirm;
      pendingConfirm = null;
      if (el && el.isConnected) { el.click(); await vcSay(t("Done.")); }
      else await vcSay(t("Sorry, I did not understand. Say help to hear what you can ask."));
      return;
    }
    case "no": pendingConfirm = null; await vcSay(t("Okay, I did not do it.")); return;
    case "back": history.back(); return;
    case "home": await navigateTo(roleHome()); return;
    case "go": await navigateTo(v.hash); await vcSay(said); return;
    case "read_page": {
      const text = pageText() || t("There is nothing to read on this page.");
      feedback(r.transcript, text);
      await vcSay(text);
      return;
    }
    case "read_last_reply": {
      const b = [...app.querySelectorAll(".bub:not(.me) [data-play], .bub:not(.me) [data-tts], .notice [data-listen]")].pop();
      if (b) { b.click(); await waitIdle(); } else await vcSay(t("There is no answer to play yet."));
      return;
    }
    case "call_1962": await vcSay(said); location.href = "tel:1962"; return;
    case "stop": vcOff(); await vcSay(said); return;
    case "scroll": {
      const box = $("#chat-scroll") || document.scrollingElement;
      box.scrollBy({ top: (v.direction === "up" ? -0.7 : 0.7) * innerHeight, behavior: "smooth" });
      return;
    }
    case "language": {
      const role = roleOf(location.hash);
      if (role) { try { localStorage.setItem(`pv-ui-${role}`, v.lang); } catch { /* private mode */ } }
      await route();
      await vcSay(t("Okay."));
      return;
    }
    case "describe_problem": await describeProblem(src, r.transcript); return;
    case "help": await vcSay(said); return;
  }
  // doctor and district views (filters, a farmer, a case, the map, a call, a voice note)
  const base = staffBase();
  const isDoctor = base.startsWith("#/doctor");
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
  if (r.say) await vcSay(said);
  else {
    const spoken = r.speech_audio_url ? await playAudio(r.speech_audio_url) : false;
    if (!spoken) speak(r.speech, r.speech_language);
    await waitIdle();
  }
  if (v.name === "play") {
    await navigateTo(v.case_id ? `${base}/case/${v.case_id}` : `${base}/farmer/${v.farmer_id}`);
    const el = document.getElementById(`msg-${v.message_id}`);
    if (el) { el.classList.add("playing"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    if (v.media_url) await playAudio(v.media_url);
    else speak(v.transcript, v.language);
    await waitIdle();
  }
}

async function sendCommand({ blob, text }) {
  const fd = new FormData();
  if (blob) fd.append("audio", blob, blob.type.includes("ogg") ? "cmd.ogg" : blob.type.includes("mp4") ? "cmd.m4a" : "cmd.webm");
  if (text) fd.append("text", text);
  fd.append("screen", JSON.stringify(screenContext()));
  $("#mic")?.classList.add("busy");
  vcState("thinking");
  try {
    const r = await api("/api/voice/command", { method: "POST", body: fd });
    vcState(vc.on ? "speaking" : "off");
    await applyResult(r, { blob, text });
  } catch (e) {
    const msg = String(e).startsWith("Error: 503")
      ? t("Voice commands need a speech-to-text key (GEMINI_API_KEY in .env), which is not set. Type the command instead.")
      : t("Sorry, something went wrong. Please try again.");
    feedback("", msg);
    await vcSay(msg);
    console.error(e);
  } finally {
    $("#mic")?.classList.remove("busy");
    if (!vc.on) vcState("off");
  }
}

/* ---------- voice control on every page: tap once, then just talk. It listens, stops by itself when you
   stop speaking, does what you said, answers, and listens again. Say "stop" (or tap) to end it. */
const vc = { on: false, stream: null, rec: null, misses: 0 };

function vcState(s) {
  const dock = $("#vc"), btn = $("#vc-mic");
  if (!dock) return;
  dock.dataset.state = s;
  btn.setAttribute("aria-pressed", String(vc.on));
  $("#vc-status").textContent = { listening: t("Listening…"), thinking: t("Thinking…"), speaking: t("Speaking…"),
    off: t("Voice control") }[s] || "";
}

function vcOff() {
  vc.on = false;
  if (vc.rec && vc.rec.state === "recording") vc.rec.stop();
  vc.stream?.getTracks().forEach(tr => tr.stop());
  vc.stream = null;
  vcState("off");
}

// Record one command. Stops by itself after ~1 s of silence once you have spoken; null if nothing was said.
async function vcListenOnce() {
  if (!vc.stream) vc.stream = await navigator.mediaDevices.getUserMedia({ audio: { noiseSuppression: true, echoCancellation: true } });
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const an = ctx.createAnalyser();
  an.fftSize = 1024;
  ctx.createMediaStreamSource(vc.stream).connect(an);
  const buf = new Float32Array(an.fftSize);
  const rec = new MediaRecorder(vc.stream);
  vc.rec = rec;
  const parts = [];
  rec.ondataavailable = e => e.data.size && parts.push(e.data);
  const done = new Promise(res => { rec.onstop = res; });
  rec.start(100);
  const t0 = performance.now();
  let floor = 0, n = 0, spoke = false, loudFor = 0, quietSince = 0;
  await new Promise(res => {
    const step = () => {
      if (rec.state !== "recording") return res();
      an.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((s, x) => s + x * x, 0) / buf.length);
      const now = performance.now(), el = now - t0;
      if (el < 300) { floor += rms; n++; return setTimeout(step, 50); }
      const thr = Math.max(0.015, (floor / Math.max(n, 1)) * 3);
      if (rms > thr) { loudFor += 50; quietSince = 0; if (loudFor >= 150) spoke = true; }
      else { loudFor = 0; if (!quietSince) quietSince = now; }
      if ((spoke && quietSince && now - quietSince > 1100) || el > 15000 || (!spoke && el > 7000)) { rec.stop(); return res(); }
      setTimeout(step, 50);
    };
    step();
  });
  await done;
  ctx.close();
  if (!spoke) return null;
  const blob = new Blob(parts, { type: rec.mimeType });
  return blob.size > 2000 ? blob : null;
}

async function vcLoop() {
  while (vc.on) {
    vcState("listening");
    let blob = null;
    try { blob = await vcListenOnce(); } catch (e) {
      console.error(e); vcOff(); feedback("", t("Please allow the microphone to speak.")); return;
    }
    if (!vc.on) break;
    if (!blob) {
      if (++vc.misses >= 2) { vcOff(); await vcSay(t("Voice control is off. Tap the mic to start again.")); }
      continue;
    }
    vc.misses = 0;
    await sendCommand({ blob });
    await waitIdle();
  }
  vcState("off");
}

function bindVoiceControl() {
  const btn = $("#vc-mic"), form = $("#vc-form");
  if (!btn) return;
  btn.addEventListener("click", () => {
    if (vc.on) { vcOff(); return; }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { feedback("", t("This browser cannot record. Please type instead.")); return; }
    if (recorder && recorder.state === "recording") recorder.stop();
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    player.pause();
    vc.on = true; vc.misses = 0;
    vcLoop();
  });
  form.addEventListener("submit", e => {
    e.preventDefault();
    const q = form.q.value.trim();
    if (q) { form.q.value = ""; sendCommand({ text: q }); }
  });
  vcState("off");
}

function updateVoiceControlText() {
  $("#vc-mic")?.setAttribute("aria-label", t("Voice control: tap and speak"));
  const q = $("#vc-form input");
  if (q) { q.placeholder = t("Or type a command…"); q.setAttribute("aria-label", t("Type a command")); }
  if (!vc.on) vcState("off");
}

let recorder = null, chunks = [], stopTimer = null;
async function toggleRecording(mic, hint, onBlob, listeningText, maxSeconds = 60) {
  if (vc.on) vcOff();
  if (recorder && recorder.state === "recording") { clearTimeout(stopTimer); recorder.stop(); return; }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { feedback("", t("This browser cannot record. Please type instead.")); return; }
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
    feedback("", t("Please allow the microphone to speak."));
  }
}
function bindCommands() {
  const mic = $("#mic");
  mic?.addEventListener("click", () => toggleRecording(mic, $("#mic-hint"), blob => sendCommand({ blob }), t("Listening… tap again to stop"), 8));
  $("#cmd-form")?.addEventListener("submit", e => {
    e.preventDefault();
    const q = e.target.q.value.trim();
    if (q) { sendCommand({ text: q }); e.target.q.value = ""; }
  });
}

/* ------------------------------------------------------------------ boot: always start at the role chooser */

if (location.hash && location.hash !== "#/") history.replaceState(null, "", "#/");
bindVoiceControl();
route();
