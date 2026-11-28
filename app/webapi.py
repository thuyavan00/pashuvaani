"""REST API for the companion web app, including voice commands."""

from __future__ import annotations

import difflib
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import agent, config, db, geo, languages, speech

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

URGENCY_ORDER = "CASE c.urgency WHEN 'red' THEN 3 WHEN 'yellow' THEN 2 WHEN 'green' THEN 1 ELSE 0 END"
OPEN_STATUSES = ("gathering", "confirming", "advised", "escalated", "followup_sent", "followup_same", "worse")


def _case_rows(where: list[str], params: list[Any], limit: int = 200) -> list[dict[str, Any]]:
    sql = ("SELECT c.*, f.name AS farmer_name, f.phone AS farmer_phone, f.village AS farmer_village"
           " FROM cases c JOIN farmers f ON f.id=c.farmer_id")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {URGENCY_ORDER} DESC, c.needs_human DESC, c.created_at DESC LIMIT {int(limit)}"
    return [db.decode_case(r) for r in db.query(sql, tuple(params))]


def list_cases(urgency: str | None = None, days: int = 0, district: str | None = None,
               open_only: bool = False, farmer_id: int | None = None) -> list[dict[str, Any]]:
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
    return _case_rows(where, params)


@router.get("/cases")
def api_cases(urgency: str | None = None, days: int = 0, district: str | None = None,
              open_only: bool = False, farmer_id: int | None = None):
    return list_cases(urgency, days, district, open_only, farmer_id)


@router.get("/cases/{case_id}")
def api_case(case_id: int):
    rows = _case_rows(["c.id=?"], [case_id], 1)
    if not rows:
        raise HTTPException(404)
    c = rows[0]
    c["messages"] = _messages("case_id=?", (case_id,))
    return c


class CaseUpdate(BaseModel):
    status: str | None = None
    urgency: str | None = None
    needs_human: bool | None = None


@router.patch("/cases/{case_id}")
def api_update_case(case_id: int, body: CaseUpdate):
    fields = {k: (int(v) if isinstance(v, bool) else v) for k, v in body.model_dump().items() if v is not None}
    if fields.get("urgency") and fields["urgency"] not in ("green", "yellow", "red"):
        raise HTTPException(400, "bad urgency")
    if fields:
        db.update_case(case_id, **fields)
    return api_case(case_id)


def _messages(where: str, params: tuple) -> list[dict[str, Any]]:
    rows = db.query(f"SELECT * FROM messages WHERE {where} ORDER BY created_at", params)
    for m in rows:
        p = m.pop("media_path", None)
        m["media_url"] = _media_url(p)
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
        "SELECT f.*, COUNT(c.id) AS case_count, MAX(c.created_at) AS last_case_at FROM farmers f"
        " LEFT JOIN cases c ON c.farmer_id=f.id GROUP BY f.id ORDER BY last_case_at DESC")
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["name"] or "").lower() or ql in (r["village"] or "").lower()
                or ql in (r["phone"] or "")]
    return rows


@router.get("/farmers/{farmer_id}")
def api_farmer(farmer_id: int):
    f = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not f:
        raise HTTPException(404)
    f["language_name"] = languages.LANGUAGES.get(f.get("language") or "", ("", ""))[0]
    f["animals"] = db.query("SELECT * FROM animals WHERE farmer_id=?", (farmer_id,))
    f["cases"] = list_cases(farmer_id=farmer_id)
    f["messages"] = _messages("farmer_id=?", (farmer_id,))
    return f


@router.get("/map")
def api_map(days: int = 30):
    cases = [c for c in list_cases(days=days) if c.get("lat") is not None]
    return {"cases": cases, "alerts": api_alerts(), "hospitals": db.query("SELECT * FROM vet_hospitals")}


@router.get("/alerts")
def api_alerts():
    out = []
    for a in db.query("SELECT * FROM outbreak_alerts WHERE active=1 ORDER BY updated_at DESC"):
        a["case_ids"] = json.loads(a["case_ids"])
        a["disease_name"] = geo.DISEASE_NAMES.get(a["disease"], a["disease"])
        out.append(a)
    return out


@router.get("/stats")
def api_stats():
    week = db.now() - 7 * 86400
    by = {r["urgency"]: r["n"] for r in db.query(
        "SELECT urgency, COUNT(*) AS n FROM cases WHERE created_at>=? GROUP BY urgency", (week,))}
    return {
        "week": {"red": by.get("red", 0), "yellow": by.get("yellow", 0), "green": by.get("green", 0)},
        "open": db.one(f"SELECT COUNT(*) AS n FROM cases WHERE status IN ({','.join('?' * len(OPEN_STATUSES))})",
                       OPEN_STATUSES)["n"],
        "needs_human": db.one("SELECT COUNT(*) AS n FROM cases WHERE needs_human=1 AND status!='closed'")["n"],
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
    try:
        cmd = await agent.parse_command(text, screen)
    except Exception as e:  # no API key, network, refusal
        log.warning("command parse via LLM failed, using keyword parser: %s", e)
        cmd = fallback_parse(text)

    farmer = find_farmer(cmd.farmer_name) if cmd.farmer_name else None
    if not farmer and screen.get("farmer_id"):
        farmer = db.one("SELECT * FROM farmers WHERE id=?", (screen["farmer_id"],))
    if not farmer and screen.get("case_id"):
        farmer = db.one("SELECT f.* FROM farmers f JOIN cases c ON c.farmer_id=f.id WHERE c.id=?", (screen["case_id"],))

    ack = cmd.spoken_ack
    result: dict[str, Any] = {"intent": cmd.intent, "command": cmd.model_dump(), "transcript": text}

    if cmd.intent == "show_farmer":
        if not farmer:
            result |= {"view": None, "speech": f"I could not find a farmer named {cmd.farmer_name}."}
        else:
            n = db.one("SELECT COUNT(*) AS n FROM cases WHERE farmer_id=?", (farmer["id"],))["n"]
            result |= {"view": {"name": "farmer", "farmer_id": farmer["id"]},
                       "speech": f"{ack or 'Showing ' + farmer['name'] + '.'} {n} cases."}
    elif cmd.intent == "list_cases":
        rows = list_cases(cmd.urgency, cmd.period_days, cmd.district or None, cmd.only_open)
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
    elif cmd.intent == "help":
        result |= {"view": None, "speech": "You can say: show Lakshmi's cases, show red cases this week, "
                                           "play the farmer's last voice note, call the farmer, or show the map."}
    else:
        result |= {"view": None, "speech": "Sorry, I did not understand. Say help to hear what you can ask."}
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
            tr = await speech.transcribe(raw)
            heard = tr.text
        except speech.STTError as e:
            raise HTTPException(503, f"speech-to-text unavailable: {e}")
        if not heard:
            return {"intent": "unknown", "view": None, "transcript": "",
                    "speech": "Sorry, I could not hear clearly. Please speak again.", "speech_language": "en"}
    if not heard:
        raise HTTPException(400, "send audio or text")
    result = await execute_command(heard, screen_ctx)
    result["speech_audio_url"] = None
    if speak:
        ogg = await speech.synthesize(result["speech"], result.get("speech_language", "en"))
        result["speech_audio_url"] = _media_url(str(ogg)) if ogg else None
    return result


media_router = APIRouter()


@media_router.get("/media/{path:path}")
def media(path: str):
    # NOTE: demo only. In production, media must sit behind the same login as the web app.
    full = (config.MEDIA_DIR / path).resolve()
    if not full.is_relative_to(config.MEDIA_DIR.resolve()) or not full.is_file():
        raise HTTPException(404)
    return FileResponse(full)
