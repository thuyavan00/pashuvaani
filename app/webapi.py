"""REST API for the companion web app, including voice commands."""

from __future__ import annotations

import difflib
import unicodedata
import json
import logging
import time
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import agent, config, db, doctors, geo, languages, lifecycle, speech

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

URGENCY_ORDER = "CASE c.urgency WHEN 'red' THEN 3 WHEN 'yellow' THEN 2 WHEN 'green' THEN 1 ELSE 0 END"
OPEN_STATUSES = ("gathering", "confirming", "advised", "escalated", "followup_sent", "followup_same", "worse")


def _case_rows(where: list[str], params: list[Any], limit: int = 200) -> list[dict[str, Any]]:
    sql = ("SELECT c.*, f.name AS farmer_name, f.phone AS farmer_phone, f.village AS farmer_village,"
           " a.name AS animal_name, a.name_en AS animal_name_en, h.doctor_name AS doctor_name, h.name AS hospital_name"
           " FROM cases c JOIN farmers f ON f.id=c.farmer_id LEFT JOIN animals a ON a.id=c.animal_id"
           " LEFT JOIN vet_hospitals h ON h.id=c.vet_hospital_id")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {URGENCY_ORDER} DESC, c.needs_human DESC, c.created_at DESC LIMIT {int(limit)}"
    return [db.decode_case(r) for r in db.query(sql, tuple(params))]


def list_cases(urgency: str | None = None, days: int = 0, district: str | None = None,
               open_only: bool = False, farmer_id: int | None = None,
               vet_id: int | None = None) -> list[dict[str, Any]]:
    where: list[str] = []
    params: list[Any] = []
    if urgency and urgency != "any":
        where.append("c.urgency=?"); params.append(urgency)
    if days:
        where.append("c.created_at >= ?"); params.append(db.now() - days * 86400)
    if district:
        where.append("LOWER(c.district)=LOWER(?)"); params.append(district)
    if open_only:
        where.append(f"c.status IN ({','.join('?' * len(OPEN_STATUSES))})"); params += OPEN_STATUSES
    if farmer_id:
        where.append("c.farmer_id=?"); params.append(farmer_id)
    else:
        where.append("c.status!='info'")   # plain chats (herd updates, notes) are not cases for the doctor
    if vet_id:
        where.append("c.vet_hospital_id=?"); params.append(vet_id)
    return _case_rows(where, params)


_name_tries: dict[int, float] = {}


async def fill_animal_names() -> None:
    """Animals named before English spellings were kept (or when the AI left it out): spell them in
    English letters once, so English readers see "Celestine", not "செலஸ்டின்". Cheap when nothing is missing."""
    rows = db.query("SELECT id, name FROM animals WHERE name IS NOT NULL AND name!='' AND (name_en IS NULL OR name_en='')")
    rows = [r for r in rows if db.now() - _name_tries.get(r["id"], 0) > 300]
    if not rows:
        return
    for r in rows:
        _name_tries[r["id"]] = db.now()
    ascii_rows = [r for r in rows if r["name"].isascii()]
    for r in ascii_rows:
        db.execute("UPDATE animals SET name_en=? WHERE id=?", (r["name"], r["id"]))
    rows = [r for r in rows if not r["name"].isascii()]
    if not rows:
        return
    try:
        names = await agent.names_in_english([r["name"] for r in rows])
    except agent.AgentError as e:
        log.warning("could not spell animal names in English: %s", e)
        return
    for r, n in zip(rows, names):
        if n:
            db.execute("UPDATE animals SET name_en=? WHERE id=?", (n, r["id"]))


@router.get("/cases")
async def api_cases(urgency: str | None = None, days: int = 0, district: str | None = None,
              open_only: bool = False, farmer_id: int | None = None, vet_id: int | None = None,
              mine: bool = False):
    """mine: only the cases in the district official's district."""
    await fill_animal_names()
    rows = list_cases(urgency, days, district, open_only, farmer_id, vet_id)
    return [c for c in rows if in_district(c.get("district"))] if mine else rows


@router.get("/doctors")
def api_doctors():
    """One doctor per government vet hospital (demo). Each sees only the cases sent to their hospital."""
    return db.query(
        "SELECT h.*, COUNT(c.id) AS case_count,"
        f" SUM(CASE WHEN c.status IN ({','.join('?' * len(OPEN_STATUSES))}) THEN 1 ELSE 0 END) AS open_count,"
        " SUM(CASE WHEN c.urgency='red' AND c.status!='closed' AND c.status!='resolved' THEN 1 ELSE 0 END) AS red_count"
        " FROM vet_hospitals h LEFT JOIN cases c ON c.vet_hospital_id=h.id WHERE h.demo=0 GROUP BY h.id ORDER BY h.district, h.id",
        OPEN_STATUSES)


@router.get("/doctors/{vet_id}")
def api_doctor(vet_id: int):
    h = db.one("SELECT * FROM vet_hospitals WHERE id=?", (vet_id,))
    if not h:
        raise HTTPException(404)
    h["stats"] = api_stats(vet_id)
    return h


@router.get("/cases/{case_id}")
async def api_case(case_id: int):
    await fill_animal_names()
    rows = _case_rows(["c.id=?"], [case_id], 1)
    if not rows:
        raise HTTPException(404)
    c = rows[0]
    c["messages"] = _messages("case_id=?", (case_id,))
    await _fill_english(c["messages"])
    c["notes"] = db.query("SELECT * FROM notes WHERE case_id=? ORDER BY created_at", (case_id,))
    _add_handling(c)
    return c


def _add_handling(c: dict[str, Any]) -> None:
    """What the doctor did on Telegram, so the app shows the same: when they took the case, how it ended,
    the check-in they set, and this animal's case before."""
    c["closed_reason_label"] = lifecycle.REASONS.get(c.get("closed_reason") or "") if c.get("status") == "closed" else None
    c["followup_options"] = [[k, label] for k, label, _ in doctors.FOLLOWUP_WHEN + ([doctors.FOLLOWUP_TEST] if config.DEV_MODE else [])]
    c["close_reasons"] = [["recovered", "Recovered"], ["referred", "Referred to a clinic"], ["died", "The animal died"]]
    c["previous_case"] = None
    if c.get("animal_id"):
        c["previous_case"] = db.one(
            "SELECT id, condition_en, condition_local, urgency, status, closed_reason, created_at FROM cases"
            " WHERE animal_id=? AND id<? AND created_at>=? AND status!='info'"
            " AND (condition_en IS NOT NULL OR facts_en IS NOT NULL) ORDER BY id DESC LIMIT 1",
            (c["animal_id"], c["id"], db.now() - 30 * 86400))
        if c["previous_case"]:
            p = c["previous_case"]
            p["closed_reason_label"] = lifecycle.REASONS.get(p.get("closed_reason") or "") if p["status"] == "closed" else None


@router.get("/cases/{case_id}/state")
def api_case_state(case_id: int):
    """Cheap check for the doctor's open case: which messages exist and which the farmer has seen."""
    return {"messages": [[m["id"], m["read_at"]] for m in
                         db.query("SELECT id, read_at FROM messages WHERE case_id=? ORDER BY id", (case_id,))]}


@router.get("/notes")
def api_notes(vet_id: int | None = None, unread_only: bool = False):
    """Notes farmers asked PashuVaani to pass to the doctor."""
    where, params = ["1=1"], []
    if vet_id:
        where.append("(n.vet_hospital_id=? OR n.vet_hospital_id IS NULL)"); params.append(vet_id)
    if unread_only:
        where.append("n.read_at IS NULL")
    return db.query("SELECT n.*, f.name AS farmer_name FROM notes n JOIN farmers f ON f.id=n.farmer_id"
                    f" WHERE {' AND '.join(where)} ORDER BY n.read_at IS NOT NULL, n.created_at DESC LIMIT 100",
                    tuple(params))


@router.post("/notes/{note_id}/read")
def api_note_read(note_id: int):
    db.execute("UPDATE notes SET read_at=? WHERE id=? AND read_at IS NULL", (db.now(), note_id))
    return {"ok": True}


class CaseUpdate(BaseModel):
    status: str | None = None
    urgency: str | None = None
    needs_human: bool | None = None
    closed_reason: str | None = None   # recovered / referred / died, as on Telegram
    followup: str | None = None        # a check-in, as the ⏰ button on Telegram: 1h, 1d, 3d, 7d (2m in dev), off


@router.patch("/cases/{case_id}")
async def api_update_case(case_id: int, body: CaseUpdate):
    fields = {k: (int(v) if isinstance(v, bool) else v) for k, v in body.model_dump().items() if v is not None}
    if fields.get("urgency") and fields["urgency"] not in ("green", "yellow", "red"):
        raise HTTPException(400, "bad urgency")
    reason = fields.pop("closed_reason", None)
    if reason is not None and reason not in ("recovered", "referred", "died"):
        raise HTTPException(400, "bad close reason")
    followup = fields.pop("followup", None)
    if followup is not None:
        c = doctors._case(case_id)
        if not c:
            raise HTTPException(404)
        vet = doctors._vet(c.get("claimed_by") or c.get("vet_hospital_id"))
        allowed = {k for k, _, _ in doctors.FOLLOWUP_WHEN} | ({doctors.FOLLOWUP_TEST[0]} if config.DEV_MODE else set()) | {"off"}
        if not vet or followup not in allowed:
            raise HTTPException(400, "bad check-in time")
        doctors.schedule_followup(vet, c, followup)
    if fields.pop("status", None) == "closed":   # closed for good: frees the doctor and the farmer's chat too
        if lifecycle.close(case_id, reason or "dashboard"):
            await doctors.closed_on_app(case_id)
    if fields:
        db.update_case(case_id, **fields)
    return await api_case(case_id)


async def _fill_english(msgs: list[dict[str, Any]]) -> None:
    """The doctor reads the conversation in English. Messages saved without English (PashuVaani's replies,
    a voice note whose turn failed) are translated once, in one request, and stored."""
    todo = [m for m in msgs if (m.get("transcript") or "").strip() and not (m.get("translation_en") or "").strip()
            and m.get("kind") != "location" and languages.normalize(m.get("language")) != "en"]
    if not todo:
        return
    try:
        english = await agent.translate_to_english([m["transcript"] for m in todo])
    except agent.AgentError as e:
        log.warning("could not translate the conversation to English now: %s", e)
        return
    for m, en in zip(todo, english):
        if en.strip():
            m["translation_en"] = en.strip()
            db.execute("UPDATE messages SET translation_en=? WHERE id=?", (en.strip(), m["id"]))


def _messages(where: str, params: tuple) -> list[dict[str, Any]]:
    rows = db.query(f"SELECT * FROM messages WHERE {where} ORDER BY created_at", params)
    for m in rows:
        p = m.pop("media_path", None)
        m["media_url"] = _media_url(p)
        m["tts_url"] = _media_url(m.pop("tts_path", None))
    return rows


def _media_url(path: str | None) -> str | None:
    if not path:
        return None
    try:
        rel = Path(path).resolve().relative_to(config.MEDIA_DIR.resolve())
    except ValueError:
        return None
    return f"/media/{rel.as_posix()}"


@router.get("/farmers")
def api_farmers(q: str = ""):
    rows = db.query(
        "SELECT f.*, COUNT(c.id) AS case_count, MAX(c.created_at) AS last_case_at,"
        " (SELECT COALESCE(SUM(a.count), 0) FROM animals a WHERE a.farmer_id=f.id AND a.count>0) AS animal_count,"
        " (SELECT COUNT(*) FROM messages m WHERE m.farmer_id=f.id AND m.direction='in') AS sent_count FROM farmers f"
        " LEFT JOIN cases c ON c.farmer_id=f.id WHERE f.channel_id NOT LIKE 'demo:%' GROUP BY f.id ORDER BY last_case_at DESC")
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["name"] or "").lower() or ql in (r["village"] or "").lower()
                or ql in (r["phone"] or "")]
    return rows


@router.get("/farmers/{farmer_id}")
async def api_farmer(farmer_id: int):
    await fill_animal_names()
    f = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not f:
        raise HTTPException(404)
    f["language_name"] = languages.LANGUAGES.get(f.get("language") or "", ("", ""))[0]
    f["animals"] = db.query(
        "SELECT a.*, c.urgency AS last_urgency, c.status AS last_status, c.condition_en AS last_condition, c.condition_local AS last_condition_local,"
        " c.created_at AS last_case_at FROM animals a LEFT JOIN cases c ON c.id=a.last_case_id"
        " WHERE a.farmer_id=? AND a.count>0 ORDER BY a.species, a.name IS NULL, a.name", (farmer_id,))
    f["notes"] = db.query("SELECT * FROM notes WHERE farmer_id=? ORDER BY created_at DESC", (farmer_id,))
    f["labels"] = languages.button_labels(f.get("language") or "en")
    conv = db.get_conversation(f["channel_id"])
    f["active_case_id"] = conv["case_id"] if conv else None   # the conversation still going on, if any
    f["stage"] = conv["stage"] if conv else None
    f["cases"] = list_cases(farmer_id=farmer_id)
    f["messages"] = _messages("farmer_id=?", (farmer_id,))
    return f


@router.get("/animals/{animal_id}")
async def api_animal(animal_id: int):
    """One animal and everything it went through: every case about it, newest first, and a short summary
    (the farmer's language and English). The summary is made once and remade only when a case changes."""
    await fill_animal_names()
    a = db.one("SELECT a.*, f.name AS farmer_name, f.language AS farmer_language FROM animals a"
               " JOIN farmers f ON f.id=a.farmer_id WHERE a.id=?", (animal_id,))
    if not a:
        raise HTTPException(404)
    cases = sorted(_case_rows(["c.animal_id=?", "c.status!='info'"], [animal_id]), key=lambda c: c["created_at"], reverse=True)
    a["cases"] = cases
    a["summary"] = None
    if cases:
        changed = max(c.get("updated_at") or c["created_at"] for c in cases)
        cached = json.loads(a["summary_json"]) if a.get("summary_json") else None
        if cached and (a.get("summary_at") or 0) >= changed:
            a["summary"] = cached
        else:
            history = {
                "animal": {"species": a["species"], "name": a.get("name_en") or a.get("name") or "",
                           "unnamed_group_size": a["count"] if not a.get("name") else None},
                "cases_oldest_first": [{
                    "date": time.strftime("%d %b %Y", time.localtime(c["created_at"])),
                    "problem": c.get("condition_en"), "symptoms": c.get("symptoms_en"), "urgency": c.get("urgency"),
                    "status": c.get("status"), "facts": c.get("facts_en"), "advice_given": c.get("first_aid"),
                    "two_day_checkin": c.get("outcome"),
                    "vet_said": [m["translation_en"] or m["transcript"] for m in _messages("case_id=? AND sender='doctor'", (c["id"],))
                                 if m.get("translation_en") or m.get("transcript")],
                } for c in reversed(cases)],
            }
            try:
                a["summary"] = await agent.animal_summary(history, a.get("farmer_language") or "hi")
                db.execute("UPDATE animals SET summary_json=?, summary_at=? WHERE id=?",
                           (json.dumps(a["summary"], ensure_ascii=False), db.now(), animal_id))
            except agent.AgentError as e:
                log.warning("could not summarise animal %s: %s", animal_id, e)
                a["summary"] = cached
    a.pop("summary_json", None)
    return a


@router.get("/status")
def api_status():
    """What is connected, so the app can tell the tester instead of failing silently."""
    import os
    return {"ai": bool(config.GEMINI_API_KEY or os.getenv("ANTHROPIC_API_KEY")),
            "ai_provider": "gemini" if config.GEMINI_API_KEY else ("claude" if os.getenv("ANTHROPIC_API_KEY") else None),
            "server_stt": bool(config.SARVAM_API_KEY or config.GEMINI_API_KEY or config.WHISPER_URL
                               or (config.BHASHINI_URL and config.BHASHINI_KEY)),
            "server_tts": bool(config.SARVAM_API_KEY),
            # keys set by whoever runs the server; when missing, visitors can add their own in the app
            "own_keys": {"gemini": bool(config._ENV_GEMINI_KEY), "sarvam": bool(config._ENV_SARVAM_KEY)}}


_notice_audio: dict[str, str | None] = {}


@router.get("/farmers/{farmer_id}/notifications")
async def api_farmer_notifications(farmer_id: int):
    """Doctor replies the farmer has not heard yet, with one short spoken line in their language
    ("You have a new reply from the doctor"). The spoken line is made once per language and reused."""
    f = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not f:
        raise HTTPException(404)
    unread = _messages("farmer_id=? AND sender='doctor' AND read_at IS NULL", (farmer_id,))
    if not unread:
        return {"unread": [], "phrase": None, "phrase_audio_url": None}
    lang = languages.normalize(f.get("language") or unread[-1].get("language"))
    if lang not in _notice_audio:
        ogg = await speech.synthesize(languages.phrase("doctor_replied", lang), lang)
        _notice_audio[lang] = _media_url(str(ogg)) if ogg else None
    return {"unread": unread, "language": lang, "phrase": languages.phrase("doctor_replied", lang),
            "phrase_audio_url": _notice_audio[lang]}


@router.post("/farmers/{farmer_id}/notifications/seen")
def api_farmer_notifications_seen(farmer_id: int, case_id: int | None = None):
    sql = "UPDATE messages SET read_at=? WHERE farmer_id=? AND sender='doctor' AND read_at IS NULL"
    params: tuple = (db.now(), farmer_id)
    if case_id:
        sql += " AND case_id=?"; params += (case_id,)
    db.execute(sql, params)
    return {"ok": True}


@router.get("/languages")
def api_languages():
    """Languages a farmer can speak in the app: code, English name, BCP-47 tag for speech recognition."""
    native = {"hi": "हिन्दी", "bho": "भोजपुरी", "mr": "मराठी", "kn": "ಕನ್ನಡ", "ta": "தமிழ்", "te": "తెలుగు",
              "bn": "বাংলা", "or": "ଓଡ଼ିଆ", "en": "English"}
    return [{"code": k, "name": n, "native": native.get(k, n), "bcp47": tag}
            for k, (n, tag) in languages.LANGUAGES.items()]


@router.get("/map")
async def api_map(days: int = 30):
    await fill_animal_names()
    cases = [c for c in list_cases(days=days) if c.get("lat") is not None]
    return {"cases": cases, "alerts": api_alerts(), "hospitals": db.query("SELECT * FROM vet_hospitals")}


async def _farms(days: int = 30):
    """Every farmer who shared a location, with their animals, their recent or still-open cases and the district
    their farm is in (worked out from the map), plus every doctor and the farmers they attend."""
    await fill_animal_names()
    since = db.now() - days * 86400
    farmers = db.query("SELECT id, name, village, district, state, language, phone, lat, lon FROM farmers"
                       " WHERE lat IS NOT NULL AND lon IS NOT NULL ORDER BY id")
    by_id = {f["id"]: f for f in farmers}
    for f in farmers:
        f["animals"] = []
        f["cases"] = []
    for a in db.query("SELECT id, farmer_id, species, name, name_en, count FROM animals"
                      " WHERE count>0 ORDER BY species, name IS NULL, name"):
        if a["farmer_id"] in by_id:
            by_id[a["farmer_id"]]["animals"].append(a)
    for c in _case_rows(["c.status!='info'"], [], limit=5000):
        if c["farmer_id"] in by_id and (c["status"] in OPEN_STATUSES or c["created_at"] >= since):
            by_id[c["farmer_id"]]["cases"].append(
                {k: c.get(k) for k in ("id", "animal_id", "species", "animals_affected", "status", "urgency",
                                       "condition_en", "condition_local", "reportable_disease", "needs_human",
                                       "vet_hospital_id", "doctor_name", "animal_name", "animal_name_en",
                                       "created_at")} | {"open": c["status"] in OPEN_STATUSES})
    doctors = []
    for h in db.query("SELECT id, name, doctor_name, phone, district, lat, lon, demo FROM vet_hospitals"):
        h["farmer_ids"] = sorted({f["id"] for f in farmers for c in f["cases"] if c["open"] and c["vet_hospital_id"] == h["id"]})
        for fid in h["farmer_ids"]:   # how far the doctor has to go to each farm
            f = by_id[fid]
            f.setdefault("doctor_km", {})[h["id"]] = (round(geo.haversine_km(f["lat"], f["lon"], h["lat"], h["lon"]), 1)
                                                      if h.get("lat") is not None else None)
        doctors.append(h)
    return farmers, doctors


# The one district the district official looks after (the pilot district). Farms count as in it by the district
# their farmer gave; both spellings of the name are in use.
DISTRICT = {"name": "Kanchipuram", "state": "Tamil Nadu", "names": {"kanchipuram", "kancheepuram"}}


def in_district(name: str | None) -> bool:
    return (name or "").strip().lower() in DISTRICT["names"]


@router.get("/district")
async def api_district(days: int = 30):
    """The district official's district: its farms with their animals and cases, the doctors who serve them, and
    the outbreak alerts in it."""
    farmers, doctors = await _farms(days)
    mine = [f for f in farmers if in_district(f["district"])]
    ids = {f["id"] for f in mine}
    serving = [h for h in doctors if set(h["farmer_ids"]) & ids or in_district(h.get("district"))]
    for h in serving:
        h["farmer_ids"] = [i for i in h["farmer_ids"] if i in ids]
    alerts = [a for a in api_alerts() if in_district(a.get("district"))
              or any(c["id"] in a["case_ids"] for f in mine for c in f["cases"])]
    return {"district": {"name": DISTRICT["name"], "state": DISTRICT["state"]},
            "farmers": mine, "doctors": serving, "alerts": alerts}


@router.get("/alerts")
def api_alerts():
    out = []
    for a in db.query("SELECT * FROM outbreak_alerts WHERE active=1 ORDER BY updated_at DESC"):
        a["case_ids"] = json.loads(a["case_ids"])
        a["disease_name"] = geo.DISEASE_NAMES.get(a["disease"], a["disease"])
        out.append(a)
    return out


@router.get("/stats")
def api_stats(vet_id: int | None = None):
    week = db.now() - 7 * 86400
    scope, sp = ("AND vet_hospital_id=?", (vet_id,)) if vet_id else ("", ())
    by = {r["urgency"]: r["n"] for r in db.query(
        f"SELECT urgency, COUNT(*) AS n FROM cases WHERE created_at>=? {scope} GROUP BY urgency", (week, *sp))}
    return {
        "week": {"red": by.get("red", 0), "yellow": by.get("yellow", 0), "green": by.get("green", 0)},
        "open": db.one(f"SELECT COUNT(*) AS n FROM cases WHERE status IN ({','.join('?' * len(OPEN_STATUSES))})"
                       f" {scope}", (*OPEN_STATUSES, *sp))["n"],
        "needs_human": db.one(f"SELECT COUNT(*) AS n FROM cases WHERE needs_human=1 AND status!='closed' {scope}",
                              sp)["n"],
        "farmers": db.one("SELECT COUNT(*) AS n FROM farmers")["n"],
        "alerts": len(api_alerts()),
    }


# ---------------------------------------------------------------- voice commands

def find_farmer(name: str) -> dict[str, Any] | None:
    if not name:
        return None
    farmers = db.query("SELECT * FROM farmers WHERE name IS NOT NULL")
    names = {f["name"].lower(): f for f in farmers}
    firsts = {f["name"].split()[0].lower(): f for f in farmers}
    key = name.lower().strip()
    for table in (names, firsts):
        if key in table:
            return table[key]
    match = difflib.get_close_matches(key, list(names) + list(firsts), n=1, cutoff=0.6)
    if match:
        return names.get(match[0]) or firsts.get(match[0])
    return None


# ---- voice control for every page: match short commands and visible labels here, before asking the AI.
# Faster than a Gemini round trip, and it keeps working when Gemini is busy.

# Words that only say "do it" ("open", "show me", "my"), dropped before matching a label.
_FILLER = {
    "open", "show", "go", "to", "the", "my", "me", "please", "take", "tap", "click", "press", "on", "page", "a",
    "khol", "kholo", "kholiye", "dikhao", "dikhaiye", "mera", "meri", "mere", "pe", "par", "jao", "chalo",
    "खोलो", "खोलिए", "दिखाओ", "दिखाइए", "मेरा", "मेरी", "मेरे", "पर", "जाओ", "चलो", "कृपया",
    "திற", "திறங்க", "திறக்கவும்", "காட்டு", "காட்டுங்க", "காட்டவும்", "என்", "என்னுடைய", "போ", "போங்க", "தயவுசெய்து",
}

QUICK: dict[str, list[str]] = {
    "go_back": ["back", "go back", "previous", "पीछे", "वापस", "पीछे जाओ", "peeche", "wapas", "பின்னால்", "பின்னால் போ",
                "திரும்பு", "முந்தைய", "பின்னோக்கி", "பின்னோக்கி போ"],
    "go_home": ["home", "main page", "home page", "होम", "मुख्य पेज", "முகப்பு", "முதல் பக்கம்"],
    "stop_listening": ["stop", "stop listening", "bas", "बस", "रुको", "बंद करो", "போதும்", "நிறுத்து", "நிறுத்துங்க"],
    "yes": ["yes", "haan", "ha", "han", "हाँ", "हां", "जी हाँ", "ஆம்", "ஆமா", "ஆமாம்", "சரி", "ok", "okay", "confirm"],
    "no": ["no", "nahi", "nahin", "नहीं", "ना", "இல்லை", "வேண்டாம்", "cancel"],
    "scroll_down": ["scroll down", "down", "scroll", "नीचे", "नीचे करो", "கீழே", "கீழே போ"],
    "scroll_up": ["scroll up", "up", "ऊपर", "ऊपर करो", "மேலே", "மேலே போ"],
    "read_page": ["read", "read this", "read the page", "read it", "पढ़ो", "पढ़कर सुनाओ", "पढ़ के सुनाओ", "படி", "படிங்க",
                  "படித்து காட்டு", "வாசி"],
    "read_last_reply": ["play the answer", "repeat", "say again", "play again", "फिर से", "दोबारा", "दोबारा बोलो",
                        "फिर से सुनाओ", "மீண்டும்", "திரும்ப சொல்", "மறுபடி சொல்"],
    "call_1962": ["1962", "call 1962", "ambulance", "animal ambulance", "एम्बुलेंस", "ஆம்புலன்ஸ்"],
    "help": ["help", "what can i say", "मदद", "सहायता", "உதவி"],
    "new_problem": ["new problem", "new conversation", "another animal", "नई समस्या", "नई बात", "दूसरा जानवर",
                    "புதிய பிரச்சனை", "புதிய உரையாடல்", "வேறு மாடு"],
}
_ROLE_WORDS = {
    "farmer": ["farmer", "किसान", "kisan", "விவசாயி"],
    "doctor": ["doctor", "vet", "डॉक्टर", "डाक्टर", "மருத்துவர்", "டாக்டர்"],
    "district": ["district", "official", "district official", "अधिकारी", "जिला", "அதிகாரி", "மாவட்ட அதிகாரி"],
}
_LANG_WORDS = {
    "ta": ["tamil", "தமிழ்", "तमिल"], "hi": ["hindi", "हिंदी", "हिन्दी", "இந்தி"], "en": ["english", "अंग्रेजी", "ஆங்கிலம்"],
    "te": ["telugu", "తెలుగు"], "kn": ["kannada", "ಕನ್ನಡ"], "mr": ["marathi", "मराठी"], "bn": ["bengali", "বাংলা"],
    "or": ["odia", "ଓଡ଼ିଆ"], "bho": ["bhojpuri", "भोजपुरी"],
}


def _norm(s: str) -> str:
    # keep letters, vowel signs (Tamil ் ா, Hindi ा ी are "marks", not \\w) and digits; everything else is a space
    s = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in (s or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def _words(s: str) -> list[str]:
    return [w for w in _norm(s).split() if w not in _FILLER]


def match_action(text: str, actions: list[dict[str, Any]]) -> str | None:
    """The id of the visible button or link the words name, or None. "open my animals" -> "My animals"."""
    said = " ".join(_words(text))
    if not said:
        return None
    best, best_score = None, 0.0
    for a in actions or []:
        label = " ".join(_words(str(a.get("label", ""))))
        if not label:
            continue
        score = difflib.SequenceMatcher(None, said, label).ratio()
        lw, sw = label.split(), said.split()
        # the whole label said inside a short command: "lakshmi please" / "case details open"
        if f" {label} " in f" {said} " and len(sw) <= len(lw) + 1:
            score = max(score, 0.9)
        if score > best_score:
            best, best_score = a.get("id"), score
    return str(best) if best is not None and best_score >= 0.82 else None


def quick_intent(text: str) -> tuple[str, dict[str, Any]] | None:
    """Short, fixed commands in English, Hindi and Tamil ("back", "பின்னால்", "बस")."""
    n = _norm(text)
    if not n:
        return None
    words = n.split()
    for intent, phrases in QUICK.items():
        for p in phrases:
            pn = _norm(p)
            if n == pn or (len(words) <= 4 and len(pn.split()) > 1 and f" {pn} " in f" {n} ") or (p == "1962" and "1962" in n):
                if intent.startswith("scroll_"):
                    return "scroll", {"direction": intent.split("_")[1]}
                return intent, {}
    if len(words) <= 5:
        for lang, names in _LANG_WORDS.items():
            if any(_norm(w) in words for w in names) and any(w in n for w in ("language", "भाषा", "மொழி", "speak", "में", "bolo", "பேசு")):
                return "change_language", {"ui_language": lang}
        for role, names in _ROLE_WORDS.items():
            if any(_norm(w) in words for w in names) and (len(words) <= 2 or any(
                    w in n for w in ("i am", "i m", "मैं", "நான்", "switch", "बदलो", "மாற்று"))):
                name = ""
                if role == "farmer":
                    rest = [w for w in words if w not in {_norm(x) for x in _ROLE_WORDS["farmer"]} | {"i", "am", "m", "मैं", "हूँ", "हूं", "நான்"}]
                    name = " ".join(rest)
                return "choose_role", {"role": role, "farmer_name": name}
    return None


# Words that ask the app to do something. Without the AI, a sentence with one of these is never sent to
# PashuVaani as the farmer's message about the animal: the farmer is told it was not understood instead.
_COMMAND_WORDS = {"show", "open", "go", "back", "read", "play", "call", "page", "list", "scroll", "menu",
                  "dikhao", "kholo", "दिखाओ", "खोलो", "पढ़ो", "காட்டு", "காட்டுங்க", "திற", "திறங்க", "படி"}


def _sounds_like_command(text: str) -> bool:
    return bool(set(_norm(text).split()) & {_norm(w) for w in _COMMAND_WORDS})


def _cmd(intent: str, **kw: Any) -> agent.WebCommand:
    base: dict[str, Any] = dict(intent=intent, farmer_name="", urgency="any", period_days=0, district="", case_id=0,
                                only_open=False, language="en", spoken_ack="")
    return agent.WebCommand(**(base | kw))


def fallback_parse(text: str) -> agent.WebCommand:
    """Keyword parser used when the LLM is unavailable (English/Hindi basics)."""
    t = text.lower()
    urgency = next((u for u, ws in {"red": ["red", "laal", "लाल", "emergency"],
                                    "yellow": ["yellow", "peela", "पीला"],
                                    "green": ["green", "hara", "हरा"]}.items() if any(w in t for w in ws)), "any")
    days = 1 if "today" in t or "aaj" in t else 7 if "week" in t or "hafte" in t else 30 if "month" in t else 0
    intent = "unknown"
    name = ""
    if any(w in t for w in ["play", "sunao", "सुनाओ", "voice note", "recording"]):
        intent = "play_last_voice_note"
    elif any(w in t for w in ["call", "phone", "फोन"]):
        intent = "call_farmer"
    elif any(w in t for w in ["alert", "outbreak"]):
        intent = "show_alerts"
    elif "map" in t or "dashboard" in t:
        intent = "show_map"
    elif m := re.search(r"case (?:number )?(\d+)", t):
        return agent.WebCommand(intent="open_case", farmer_name="", urgency="any", period_days=0, district="",
                                case_id=int(m.group(1)), only_open=False, language="en", spoken_ack="Opening case.")
    elif "help" in t:
        intent = "help"
    elif "case" in t or urgency != "any":
        intent = "list_cases"
    not_names = {"red", "yellow", "green", "open", "all", "the", "my", "new", "pending", "today", "this", "farmer"}
    if (m := re.search(r"(?:show|open)\s+([a-z]+?)(?:'s)?\s+(?:cases|record|profile)", t)) and m.group(1) not in not_names:
        name, intent = m.group(1), "show_farmer"
    elif m := re.search(r"([a-z]+)(?:'s)?\s+(?:last|latest)", t):
        name = m.group(1) if m.group(1) not in ("the", "farmer", "farmers") else ""
    district = next((d for d in ("belagavi", "nashik", "gaya") if d in t), "")
    return agent.WebCommand(intent=intent, farmer_name=name, urgency=urgency, period_days=days, district=district,
                            case_id=0, only_open="open" in t or "pending" in t, language="en", spoken_ack="")


async def execute_command(text: str, screen: dict[str, Any]) -> dict[str, Any]:
    role = screen.get("role") or ""
    view = screen.get("view") or ""
    in_chat = role == "farmer" and view == "chat"
    actions = screen.get("actions") or []

    # 1. fixed short commands, 2. a visible button or link by name, 3. the AI, 4. the keyword parser
    cmd: agent.WebCommand | None = None
    if q := quick_intent(text):
        intent, extra = q
        # On the farmer's chat, "yes" / "no" answer PashuVaani's question, unless the app itself asked.
        if in_chat and intent in ("yes", "no") and not screen.get("pending_confirm"):
            intent, extra = "describe_problem", {}
        cmd = _cmd(intent, **extra)
    elif aid := match_action(text, actions):
        cmd = _cmd("press", action_id=aid)
    else:
        try:
            cmd = await agent.parse_command(text, screen)
        except Exception as e:  # no API key, network, refusal
            log.warning("command parse via LLM failed, using keyword parser: %s", e)
            cmd = fallback_parse(text)
    if cmd.intent == "press" and not any(str(a.get("id")) == cmd.action_id for a in actions):
        cmd = _cmd("unknown")
    if in_chat and cmd.intent == "unknown" and not _sounds_like_command(text):
        cmd = _cmd("describe_problem")

    result: dict[str, Any] = {"intent": cmd.intent, "command": cmd.model_dump(), "transcript": text,
                              "view": None, "speech": "", "say": "", "say_vars": {}}

    def say(key: str, **kw: Any) -> None:
        """Spoken in the user's language by the app (the key is the English text, translated in web/i18n)."""
        result["say"], result["say_vars"] = key, kw

    # ---- every role
    if cmd.intent == "press":
        label = next((a.get("label", "") for a in actions if str(a.get("id")) == cmd.action_id), "")
        result["view"] = {"name": "press", "action_id": cmd.action_id}
        say("Opening {name}.", name=label)
        return result
    simple = {"go_back": "back", "go_home": "home", "read_page": "read_page", "read_last_reply": "read_last_reply",
              "call_1962": "call_1962", "stop_listening": "stop", "yes": "yes", "no": "no",
              "describe_problem": "describe_problem"}
    if cmd.intent in simple:
        result["view"] = {"name": simple[cmd.intent]}
        if cmd.intent == "call_1962":
            say("Calling the animal ambulance, 1962.")
        elif cmd.intent == "stop_listening":
            say("Voice control is off. Tap the mic to start again.")
        return result
    if cmd.intent == "scroll":
        result["view"] = {"name": "scroll", "direction": "up" if cmd.direction == "up" else "down"}
        return result
    if cmd.intent == "change_language":
        result["view"] = {"name": "language", "lang": cmd.ui_language if cmd.ui_language in languages.LANGUAGES or cmd.ui_language == "en" else "en"}
        return result
    if cmd.intent == "choose_role":
        target = {"farmer": "#/farmers", "doctor": "#/doctors", "district": "#/district"}.get(cmd.role.lower(), "#/")
        if cmd.role == "farmer" and cmd.farmer_name and (f := find_farmer(cmd.farmer_name)):
            target = f"#/farmer/{f['id']}"
            say("Welcome, {name}.", name=f["name"])
        result["view"] = {"name": "go", "hash": target}
        return result
    if cmd.intent == "help":
        result["view"] = {"name": "help"}
        say({"farmer": "You can say: my animals, my cases, new problem, read this, back, or just tell me about "
                       "your sick animal.",
             "doctor": "You can say: show red cases this week, open case 12, play the farmer's last voice note, "
                       "call the farmer, read this, or back.",
             "district": "You can say: show outbreak alerts, show red cases this week, open case 12, read this, "
                         "or back."}.get(role, "You can say: I am a farmer, I am a doctor, or district official."))
        return result

    # ---- the farmer: only their own records, never another farmer's
    if role == "farmer":
        me = int(screen.get("farmer_id") or 0)
        if cmd.intent == "new_problem":
            result["view"] = {"name": "go", "hash": f"#/farmer/{me}/new"}
            say("Starting a new conversation. Tell me about the animal.")
        elif cmd.intent == "list_cases" or (cmd.intent == "show_farmer" and not cmd.farmer_name):
            result["view"] = {"name": "go", "hash": f"#/farmer/{me}/cases"}
        elif cmd.intent == "open_case":
            own = db.one("SELECT id FROM cases WHERE id=? AND farmer_id=?", (cmd.case_id, me))
            if own:
                result["view"] = {"name": "go", "hash": f"#/farmer/{me}/case/{cmd.case_id}"}
            else:
                say("I can only open your own cases.")
        elif cmd.intent == "play_last_voice_note":
            result["view"] = {"name": "read_last_reply"}
        else:   # another farmer, calling, maps and alerts are for the doctor and the district
            say("Sorry, I did not understand. Say help to hear what you can ask.")
        return result
    if cmd.intent in ("new_problem", "describe_problem"):
        say("Sorry, I did not understand. Say help to hear what you can ask.")
        return result

    # ---- doctor and district
    farmer = find_farmer(cmd.farmer_name) if cmd.farmer_name else None
    if not farmer and screen.get("farmer_id"):
        farmer = db.one("SELECT * FROM farmers WHERE id=?", (screen["farmer_id"],))
    if not farmer and screen.get("case_id"):
        farmer = db.one("SELECT f.* FROM farmers f JOIN cases c ON c.farmer_id=f.id WHERE c.id=?", (screen["case_id"],))

    ack = cmd.spoken_ack
    if cmd.intent == "show_farmer":
        if not farmer:
            result |= {"view": None, "speech": f"I could not find a farmer named {cmd.farmer_name}."}
        else:
            n = db.one("SELECT COUNT(*) AS n FROM cases WHERE farmer_id=?", (farmer["id"],))["n"]
            result |= {"view": {"name": "farmer", "farmer_id": farmer["id"]},
                       "speech": f"{ack or 'Showing ' + farmer['name'] + '.'} {n} cases."}
    elif cmd.intent == "list_cases":
        rows = list_cases(cmd.urgency, cmd.period_days, cmd.district or None, cmd.only_open,
                          vet_id=screen.get("vet_id"))
        result |= {"view": {"name": "cases", "filters": {"urgency": cmd.urgency, "days": cmd.period_days,
                                                         "district": cmd.district, "open_only": cmd.only_open}},
                   "speech": f"{ack or 'Showing cases.'} {len(rows)} found."}
    elif cmd.intent == "open_case":
        result |= {"view": {"name": "case", "case_id": cmd.case_id}, "speech": ack or f"Opening case {cmd.case_id}."}
    elif cmd.intent == "play_last_voice_note":
        where, params = ("farmer_id=?", (farmer["id"],)) if farmer else ("1=1", ())
        m = db.one(f"SELECT * FROM messages WHERE {where} AND direction='in' AND kind='audio'"
                   " ORDER BY created_at DESC LIMIT 1", params)
        if not m:
            result |= {"view": None, "speech": "There is no voice note to play."}
        else:
            who = db.one("SELECT name FROM farmers WHERE id=?", (m["farmer_id"],))["name"]
            result |= {"view": {"name": "play", "message_id": m["id"], "media_url": _media_url(m["media_path"]),
                                "transcript": m["transcript"], "translation_en": m["translation_en"],
                                "language": m["language"], "case_id": m["case_id"], "farmer_id": m["farmer_id"]},
                       "speech": f"Playing the last voice note from {who}."}
    elif cmd.intent == "call_farmer":
        if farmer and farmer.get("phone"):
            result |= {"view": {"name": "call", "phone": farmer["phone"], "farmer_id": farmer["id"]},
                       "speech": f"Calling {farmer['name']}."}
        else:
            result |= {"view": None, "speech": "This farmer has not shared a phone number yet."}
    elif cmd.intent == "show_map":
        result |= {"view": {"name": "map"}, "speech": ack or "Showing the district map."}
    elif cmd.intent == "show_alerts":
        n = len(api_alerts())
        result |= {"view": {"name": "map", "focus": "alerts"}, "speech": f"{ack or 'Outbreak alerts.'} {n} active."}
    else:
        say("Sorry, I did not understand. Say help to hear what you can ask.")
    result["speech_language"] = cmd.language if cmd.spoken_ack else "en"
    return result


@router.post("/voice/command")
async def api_voice_command(audio: UploadFile | None = File(None), text: str = Form(""), screen: str = Form("{}"),
                            speak: bool = Form(True)):
    screen_ctx = json.loads(screen or "{}")
    heard = text.strip()
    if audio is not None:
        raw = config.MEDIA_DIR / "web" / f"{uuid.uuid4().hex}{Path(audio.filename or 'a.webm').suffix or '.webm'}"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(await audio.read())
        try:
            # the screen's language helps the speech-to-text with short Tamil / Hindi commands
            hint = screen_ctx.get("lang") if screen_ctx.get("lang") not in (None, "", "en") else None
            tr = await speech.transcribe(raw, hint)
            heard = tr.text
        except speech.STTError as e:
            raise HTTPException(503, f"speech-to-text unavailable: {e}")
        finally:
            raw.unlink(missing_ok=True)
        if not heard:
            return {"intent": "unknown", "view": None, "transcript": "", "speech": "", "speech_audio_url": None,
                    "say": "Sorry, I could not hear clearly. Please speak again.", "say_vars": {}, "heard_nothing": True}
    if not heard:
        raise HTTPException(400, "send audio or text")
    result = await execute_command(heard, screen_ctx)
    result["speech_audio_url"] = None
    if speak and result.get("speech"):
        ogg = await speech.synthesize(result["speech"], result.get("speech_language", "en"))
        result["speech_audio_url"] = _media_url(str(ogg)) if ogg else None
    return result


class SpeakIn(BaseModel):
    text: str
    lang: str = "en"


@router.post("/speak")
async def api_speak(body: SpeakIn):
    """The app's own spoken answers ("Opening My animals."), in the user's language with Sarvam's voice."""
    text = body.text.strip()[:500]
    ogg = await speech.synthesize(text, body.lang) if text else None
    return {"url": _media_url(str(ogg)) if ogg else None}


@router.post("/transcribe")
async def api_transcribe(audio: UploadFile = File(...), lang: str = Form("")):
    """Speech to text only, so the speaker can check and edit the words before anything is sent."""
    raw = config.MEDIA_DIR / "web" / f"{uuid.uuid4().hex}{Path(audio.filename or 'a.webm').suffix or '.webm'}"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(await audio.read())
    try:
        tr = await speech.transcribe(raw, lang or None)
    except speech.STTError as e:
        raise HTTPException(503, f"speech-to-text unavailable: {e}")
    finally:
        raw.unlink(missing_ok=True)
    return {"text": tr.text, "language": tr.language}


media_router = APIRouter()


@media_router.get("/media/{path:path}")
def media(path: str):
    # NOTE: demo only. In production, media must sit behind the same login as the web app.
    full = (config.MEDIA_DIR / path).resolve()
    if not full.is_relative_to(config.MEDIA_DIR.resolve()) or not full.is_file():
        raise HTTPException(404)
    return FileResponse(full)
