"""Doctors on Telegram, like a delivery app for sick animals.

1. A doctor scans the QR code in their own Doctor tab (t.me/<bot>?start=d<code>): that Telegram chat is
   now the doctor's.
2. When a farmer's case is ready (advice given, or handed to a human), every linked doctor gets a short
   summary with Accept / Pass buttons. The offer is open for OFFER_TIMEOUT_SECONDS (5 minutes).
3. The first doctor to accept takes the case. The others' offers change to "Taken by Dr X", and a late tap
   gets "Dr X is already working on this case". The farmer is told which doctor is looking at it.
4. Nobody accepts in time: a red case tells the farmer to call 1962 (animal ambulance) now; a yellow case
   tells them honestly that the doctors are busy. The case stays on the list and can still be accepted.
5. After accepting, the doctor gets the full case (the farmer's words in English, photo, voice note) and
   simply talks: a voice note or text in any language is translated into the farmer's language and sent
   to the farmer as a voice note. The farmer's answers come back to the doctor in English.
6. The doctor can ask any time, by voice or text: "any cases available?", "my case", "done".
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from . import agent, config, db, languages, speech

log = logging.getLogger(__name__)

URGENCY = {"red": "🔴 URGENT", "yellow": "🟡 See soon", "green": "🟢 Home care"}
OPEN_CASE_STATES = ("offered", "expired")
_tasks: set[asyncio.Task] = set()


def _bot():
    from . import messaging
    return messaging.telegram


def _spawn(coro) -> None:
    try:
        t = asyncio.get_running_loop().create_task(coro)
    except RuntimeError:   # no event loop (a plain function call in a script): nothing to send
        coro.close()
        return
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


def doctor_name(vet: dict[str, Any] | None) -> str:
    if not vet:
        return "Another doctor"
    return vet.get("doctor_name") or vet.get("name") or "Doctor"


def _vet(vet_id: int | None) -> dict[str, Any] | None:
    return db.one("SELECT * FROM vet_hospitals WHERE id=?", (vet_id,)) if vet_id else None


def _chat(vet: dict[str, Any]) -> str:
    return str(vet["tg_chat"]).split(":", 1)[1]


# ---------------------------------------------------------------- linking a doctor's Telegram

def link_code(vet_id: int) -> str:
    v = db.one("SELECT link_code FROM vet_hospitals WHERE id=?", (vet_id,))
    if v and v.get("link_code"):
        return v["link_code"]
    code = uuid.uuid4().hex[:12]
    db.execute("UPDATE vet_hospitals SET link_code=? WHERE id=?", (code, vet_id))
    return code


def doctor_for_chat(chat_channel: str) -> dict[str, Any] | None:
    return db.one("SELECT * FROM vet_hospitals WHERE tg_chat=?", (chat_channel,))


def link(chat_channel: str, code: str) -> dict[str, Any] | None:
    """The doctor scanned their QR code: this chat is now theirs (and no longer a farmer's or another doctor's)."""
    vet = db.one("SELECT * FROM vet_hospitals WHERE link_code=?", (code,))
    if not vet:
        return None
    db.execute("UPDATE vet_hospitals SET tg_chat=NULL WHERE tg_chat=?", (chat_channel,))
    db.execute("UPDATE officials SET tg_chat=NULL WHERE tg_chat=?", (chat_channel,))
    db.execute("DELETE FROM chat_links WHERE chat_channel=?", (chat_channel,))
    db.execute("UPDATE vet_hospitals SET tg_chat=? WHERE id=?", (chat_channel, vet["id"]))
    return _vet(vet["id"])


def unlink_chat(chat_channel: str) -> None:
    """This chat scanned a farmer's QR code: it stops being a doctor's (or an official's) chat."""
    db.execute("UPDATE vet_hospitals SET tg_chat=NULL, active_case_id=NULL WHERE tg_chat=?", (chat_channel,))
    db.execute("UPDATE officials SET tg_chat=NULL WHERE tg_chat=?", (chat_channel,))


def linked_doctors() -> list[dict[str, Any]]:
    return db.query("SELECT * FROM vet_hospitals WHERE tg_chat IS NOT NULL ORDER BY id")


# The buttons under the doctor's chat. Telegram keeps them until a message brings new ones, so they are sent
# again whenever the doctor takes or finishes a case: "Done" only shows while there is a case to finish.
KEYBOARD_IDLE = {"keyboard": [[{"text": "📋 Available cases"}]], "resize_keyboard": True, "is_persistent": True}
KEYBOARD_ON_CASE = {"keyboard": [[{"text": "📋 Available cases"}, {"text": "🩺 My case"}],
                                 [{"text": "✅ Done with this case"}]], "resize_keyboard": True, "is_persistent": True}


def keyboard(vet: dict[str, Any] | None) -> dict[str, Any]:
    return KEYBOARD_ON_CASE if vet and vet.get("active_case_id") else KEYBOARD_IDLE


def talking_case(farmer_id: int) -> int | None:
    """The case of this farmer that a Telegram doctor has accepted and is working on now, if any. The farmer's
    messages (a photo the doctor asked for, an answer) belong to that case, even after PashuVaani's advice."""
    if not _bot().enabled:
        return None
    # only while it is live: the case is open and the doctor (or the official calling about an emergency) took
    # it or spoke on it recently. A doctor who forgets "Done" never cuts the farmer off from PashuVaani.
    since = db.now() - config.CONVERSATION_TIMEOUT_SECONDS
    last_staff = "(SELECT MAX(created_at) FROM messages m WHERE m.case_id=c.id AND m.sender='doctor')"
    row = db.one(
        "SELECT c.id FROM cases c LEFT JOIN vet_hospitals v ON v.id=c.claimed_by AND v.active_case_id=c.id"
        " AND v.tg_chat IS NOT NULL LEFT JOIN officials o ON o.id=c.official_id AND o.tg_chat IS NOT NULL"
        " WHERE c.farmer_id=? AND c.status NOT IN ('closed','resolved') AND (v.id IS NOT NULL OR o.id IS NOT NULL)"
        f" AND MAX(COALESCE({last_staff}, 0), COALESCE(c.claimed_at, 0), COALESCE(c.official_at, 0)) > ?"
        " ORDER BY MAX(COALESCE(c.claimed_at, 0), COALESCE(c.official_at, 0)) DESC LIMIT 1", (farmer_id, since))
    return row["id"] if row else None


def welcome_text(vet: dict[str, Any]) -> str:
    return (f"👩‍⚕️ Welcome, {doctor_name(vet)}. This chat is now linked to PashuVaani.\n\n"
            "• When a farmer reports a sick animal, you get a short summary here. Tap ✅ Accept to take it: "
            f"the first doctor to accept gets the case, and it is open for {config.OFFER_TIMEOUT_SECONDS // 60} minutes.\n"
            "• Ask any time, by voice or text: \"any cases available?\"\n"
            "• After you accept, just send a voice note or text, in English or any language. PashuVaani "
            "translates it and the farmer hears it as a voice note in their own language.\n"
            "• Tap ✅ Done with this case when you have finished.")


# ---------------------------------------------------------------- the case card

def _case(case_id: int) -> dict[str, Any] | None:
    c = db.get_case(case_id)
    if not c:
        return None
    c["farmer"] = db.one("SELECT * FROM farmers WHERE id=?", (c["farmer_id"],)) or {}
    c["animal"] = db.one("SELECT * FROM animals WHERE id=?", (c["animal_id"],)) if c.get("animal_id") else None
    return c


def summary(c: dict[str, Any], full: bool = False) -> str:
    """The short card a doctor sees before accepting (no phone number until they accept)."""
    f, a = c.get("farmer") or {}, c.get("animal") or {}
    urgency = URGENCY.get(c.get("urgency") or "", "⚪ Not triaged yet")
    animal = (c.get("species") or "animal").capitalize()
    name = (a.get("name_en") or a.get("name") or "").strip()
    if name:
        animal += f" ({name})"
    if (c.get("animals_affected") or 0) > 1:
        animal += f", {c['animals_affected']} animals"
    place = ", ".join(x for x in (f.get("village") or c.get("village"), f.get("district") or c.get("district")) if x)
    lines = [f"{urgency} · Case #{c['id']}", f"🐄 {animal}"]
    lines.append(f"🩺 {c.get('condition_en') or 'Not sure yet'}")
    symptoms = [s for s in (c.get("symptoms_en") or []) if s][:5]
    if symptoms:
        lines.append("Signs: " + ", ".join(symptoms))
    who = (f.get("name") or "A farmer").split()[0]
    lines.append(f"👨‍🌾 {who}" + (f" · {place}" if place else ""))
    if c.get("reportable_disease"):
        lines.append(f"⚠️ Possible notifiable disease: {c['reportable_disease']}")
    if full:
        if c.get("facts_en"):
            lines.append(f"\nWhat the farmer confirmed: {c['facts_en']}")
        if f.get("phone"):
            lines.append(f"📞 {f['phone']}")
        lat, lon = c.get("lat") or f.get("lat"), c.get("lon") or f.get("lon")
        if lat and lon:
            lines.append(f"📍 https://maps.google.com/?q={lat},{lon}")
    return "\n".join(lines)


def _offer_text(c: dict[str, Any]) -> str:
    until = time.strftime("%H:%M", time.localtime(c.get("offer_expires_at") or db.now()))
    return f"{summary(c)}\n\n⏱ Open for {config.OFFER_TIMEOUT_SECONDS // 60} min (until {until}). First to accept takes it."


def _buttons(case_id: int, with_pass: bool = True) -> dict[str, Any]:
    row = [{"text": "✅ Accept", "callback_data": f"acc:{case_id}"}]
    if with_pass:
        row.append({"text": "Pass", "callback_data": f"pass:{case_id}"})
    return {"inline_keyboard": [row]}


# ---------------------------------------------------------------- offering a case to every doctor

def case_ready(case_id: int) -> None:
    """Called when a case has advice or was handed to a human. Offers it to every linked doctor; if a doctor
    already has it, tells that doctor the case changed. Does nothing when Telegram is off."""
    bot = _bot()
    if not bot.enabled:
        return
    c = db.get_case(case_id)
    if not c:
        return
    farmer = db.one("SELECT channel_id FROM farmers WHERE id=?", (c["farmer_id"],)) or {}
    if str(farmer.get("channel_id", "")).startswith("demo:"):
        return
    if c.get("claimed_by"):
        _spawn(_tell_claimed_doctor(case_id))
        return
    if not linked_doctors():
        return
    if c.get("offer_state") != "offered":
        db.update_case(case_id, offer_state="offered", offer_expires_at=db.now() + config.OFFER_TIMEOUT_SECONDS)
    _spawn(send_offers(case_id))


async def _send(chat_id: str, text: str, markup: dict | None = None) -> int | None:
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text[:4000]}
    if markup:
        payload["reply_markup"] = markup
    sent = await _bot()._call("sendMessage", json=payload)
    return sent.get("message_id") if isinstance(sent, dict) else None


async def _edit(chat_id: str, message_id: int | None, text: str, markup: dict | None = None) -> None:
    if not message_id:
        return
    payload: dict[str, Any] = {"chat_id": chat_id, "message_id": message_id, "text": text[:4000]}
    payload["reply_markup"] = markup or {"inline_keyboard": []}
    try:
        await _bot()._call("editMessageText", json=payload)
    except Exception as e:   # the doctor may have deleted the message
        log.info("could not edit offer %s: %s", message_id, e)


async def send_offers(case_id: int) -> int:
    """Send the case card to every linked doctor who has not had it yet. Returns how many were sent."""
    c = _case(case_id)
    if not c or c.get("claimed_by"):
        return 0
    sent = 0
    for vet in linked_doctors():
        if db.one("SELECT 1 AS x FROM case_offers WHERE case_id=? AND vet_id=? AND status='open'", (case_id, vet["id"])):
            continue
        try:
            mid = await _send(_chat(vet), _offer_text(c), _buttons(case_id))
        except Exception as e:
            log.warning("could not offer case %s to doctor %s: %s", case_id, vet["id"], e)
            continue
        db.execute("INSERT INTO case_offers(case_id, vet_id, chat_id, message_id, sent_at) VALUES(?,?,?,?,?)",
                   (case_id, vet["id"], _chat(vet), mid, db.now()))
        sent += 1
    return sent


async def _tell_farmer(c: dict[str, Any], key: str, **kw: str) -> None:
    """A short message to the farmer in their language, by voice where possible, saved in their log."""
    from . import messaging
    farmer = c.get("farmer") or db.one("SELECT * FROM farmers WHERE id=?", (c["farmer_id"],))
    lang = farmer.get("language") or c.get("language") or "hi"
    text = languages.phrase(key, lang, **kw)
    if key == "no_doctor_red":
        vet = c.get("nearest_vet") or {}
        if vet.get("phone"):
            text += " " + languages.phrase("nearest_vet", lang, name=vet.get("name", ""), phone=vet["phone"])
    voice = None
    try:
        voice = await speech.synthesize(text, lang)
    except Exception as e:
        log.warning("could not voice a message for farmer %s: %s", farmer["id"], e)
    db.add_message(case_id=c["id"], farmer_id=farmer["id"], direction="out", kind="audio" if voice else "text",
                   media_path=str(voice) if voice else None, transcript=text, language=lang)
    await messaging.deliver(farmer, text, voice)


def claim(vet_id: int, case_id: int) -> bool:
    """Only the first doctor wins: the update only happens while nobody has the case."""
    n = db.changed("UPDATE cases SET claimed_by=?, claimed_at=?, offer_state='taken', vet_hospital_id=?, updated_at=?"
                   " WHERE id=? AND claimed_by IS NULL", (vet_id, db.now(), vet_id, db.now(), case_id))
    return n == 1


async def _close_other_offers(c: dict[str, Any], winner: dict[str, Any]) -> None:
    for o in db.query("SELECT * FROM case_offers WHERE case_id=? AND status IN ('open','expired','passed')", (c["id"],)):
        mine = o["vet_id"] == winner["id"]
        db.execute("UPDATE case_offers SET status=? WHERE id=?", ("accepted" if mine else "taken", o["id"]))
        note = "✅ You accepted this case." if mine else f"✋ Taken by {doctor_name(winner)}."
        await _edit(o["chat_id"], o["message_id"], f"{summary(c)}\n\n{note}")


async def accept(vet: dict[str, Any], case_id: int) -> tuple[bool, str]:
    """A doctor taps Accept (or says "accept"). Returns (taken by this doctor?, what to tell them)."""
    c = _case(case_id)
    if not c:
        return False, f"There is no case #{case_id}."
    if c.get("claimed_by") and c["claimed_by"] != vet["id"]:
        return False, f"{doctor_name(_vet(c['claimed_by']))} is already working on case #{case_id}."
    if c.get("claimed_by") != vet["id"] and not claim(vet["id"], case_id):
        c = _case(case_id) or c
        return False, f"{doctor_name(_vet(c.get('claimed_by')))} is already working on case #{case_id}."
    db.execute("UPDATE vet_hospitals SET active_case_id=? WHERE id=?", (case_id, vet["id"]))
    c = _case(case_id) or c
    await _close_other_offers(c, vet)
    try:
        await _tell_farmer(c, "doctor_accepted", name=doctor_name(vet))
    except Exception:
        log.exception("could not tell the farmer that case %s was accepted", case_id)
    return True, f"✅ Case #{case_id} is yours."


def clean_facts(facts: str | None) -> str:
    """"You said your cow has a fever. Is that right?" -> "Their cow has a fever." (the read-back, as a fact)."""
    t = re.sub(r"\s*(is (that|this|it) (right|correct)|am i right|did i understand)[^.]*\?\s*$", "", (facts or "").strip(),
               flags=re.I)
    t = re.sub(r"^(so,?\s*)?you (said|told me|mentioned)( that)?,?\s*", "", t, flags=re.I)
    t = re.sub(r"^your\b", "their", t, flags=re.I)
    return (t[:1].upper() + t[1:]) if t else ""


def _ogg(m: dict[str, Any]) -> bool:
    return str(m.get("media_path") or "").endswith(".ogg") and Path(m["media_path"]).exists()


def complaint_voice(msgs: list[dict[str, Any]]) -> str | None:
    """The farmer's own voice note describing the problem: the longest one, never a short "yes" to the read-back."""
    from . import listening
    best, best_len = None, 0
    for m in msgs:
        if m["kind"] != "audio" or m["direction"] != "in" or not _ogg(m):
            continue
        words = (m.get("translation_en") or m.get("transcript") or "").strip()
        if len(words.split()) <= 6 and listening.said_yes(m.get("transcript") or "", m.get("translation_en") or ""):
            continue
        if len(words) > best_len or best is None:
            best, best_len = m["media_path"], len(words)
    return best


def _detail_buttons(case_id: int, has_voice: bool) -> dict[str, Any]:
    row = [{"text": "📜 Read the chat", "callback_data": f"chat:{case_id}"}]
    if has_voice:
        row.append({"text": "🎧 Hear the farmer", "callback_data": f"hear:{case_id}"})
    return {"inline_keyboard": [row]}


def case_card(c: dict[str, Any]) -> str:
    """Only what matters about the case: who, what, how urgent, what PashuVaani already told the farmer."""
    text = summary(c, full=False)
    facts = clean_facts(c.get("facts_en"))
    if facts:
        text += f"\n\n📝 {facts}"
    if c.get("status") in ("advised", "followup_sent", "followup_same", "worse") and c.get("condition_en"):
        text += f"\n💬 PashuVaani told the farmer: {c['condition_en']} ({URGENCY.get(c.get('urgency') or '', 'not triaged')})"
    elif c.get("status") == "escalated":
        text += "\n💬 PashuVaani gave no advice: it handed the case straight to a doctor."
    f = c.get("farmer") or {}
    text += f"\n\n📞 {f['phone']}" if f.get("phone") else "\n\n📞 No phone number: talk to the farmer here."
    lat, lon = c.get("lat") or f.get("lat"), c.get("lon") or f.get("lon")
    if lat and lon:
        text += f"\n📍 https://maps.google.com/?q={lat},{lon}"
    return text


async def send_photos(chat: str, msgs: list[dict[str, Any]], caption: str = "📷 From the farmer") -> None:
    for m in [m for m in msgs if m["kind"] == "image" and m.get("media_path") and Path(m["media_path"]).exists()][-3:]:
        try:
            with Path(m["media_path"]).open("rb") as fh:
                await _bot()._call("sendPhoto", data={"chat_id": chat, "caption": caption},
                                   files={"photo": (Path(m["media_path"]).name, fh)})
        except Exception as e:
            log.info("could not send the farmer's photo: %s", e)


async def send_case_details(vet: dict[str, Any], case_id: int) -> None:
    """Once the case is theirs: a short card (no transcript), the photos, and buttons to read the whole chat
    or hear the farmer's own description, if the doctor wants them."""
    from .webapi import _fill_english
    c = _case(case_id)
    if not c:
        return
    chat = _chat(vet)
    msgs = db.query("SELECT * FROM messages WHERE case_id=? ORDER BY created_at", (case_id,))
    await _fill_english(msgs)
    await _send(chat, case_card(c), _detail_buttons(case_id, bool(complaint_voice(msgs))))
    await send_photos(chat, msgs)
    lang = languages.LANGUAGES.get(languages.normalize(c['farmer'].get('language') or c.get('language')),
                                   ('their language',))[0]
    await _send(chat, f"🎙 Reply now by voice note or text, in English or any language. The farmer hears it in {lang}.",
                KEYBOARD_ON_CASE)


async def send_chat(chat: str, case_id: int) -> None:
    """The whole conversation in English, only when asked (📜)."""
    from .webapi import _fill_english
    msgs = db.query("SELECT * FROM messages WHERE case_id=? ORDER BY created_at", (case_id,))
    await _fill_english(msgs)
    talk = []
    for m in msgs:
        words = (m.get("translation_en") or m.get("transcript") or "").strip()
        if not words or m["kind"] == "location":
            continue
        who = "Doctor" if m.get("sender") == "doctor" else ("PashuVaani" if m["direction"] == "out" else "Farmer")
        talk.append(f"{who}: {words}")
    await _send(chat, f"📜 Case #{case_id}, the chat in English:\n\n" + ("\n".join(talk[-20:]) or "Nothing yet."))


async def send_voice(chat: str, case_id: int) -> bool:
    """The farmer's own voice note describing the problem (🎧)."""
    msgs = db.query("SELECT * FROM messages WHERE case_id=? ORDER BY created_at", (case_id,))
    path = complaint_voice(msgs)
    if not path:
        return False
    with Path(path).open("rb") as fh:
        await _bot()._call("sendVoice", data={"chat_id": chat, "caption": f"🎧 The farmer, case #{case_id}"},
                           files={"voice": (Path(path).name, fh, "audio/ogg")})
    return True


async def _tell_claimed_doctor(case_id: int) -> None:
    c = _case(case_id)
    vet = _vet(c.get("claimed_by")) if c else None
    if not vet or not vet.get("tg_chat"):
        return
    try:
        await _send(_chat(vet), f"🔔 Update on your case:\n{summary(c)}")
    except Exception as e:
        log.warning("could not update doctor %s: %s", vet["id"], e)


# ---------------------------------------------------------------- nobody accepted in time

async def expire_due() -> int:
    """Offers past their 5 minutes: tell the farmer (1962 for red cases) and mark the doctors' cards."""
    due = db.query("SELECT id FROM cases WHERE offer_state='offered' AND claimed_by IS NULL AND offer_expires_at<=?",
                   (db.now(),))
    done = 0
    for row in due:
        if db.changed("UPDATE cases SET offer_state='expired' WHERE id=? AND offer_state='offered' AND claimed_by IS NULL",
                      (row["id"],)) != 1:
            continue
        c = _case(row["id"])
        red = c.get("urgency") == "red"
        note = ("⌛ No doctor accepted in time. The farmer was told to call 1962 now. You can still accept it."
                if red else "⌛ No doctor accepted in time. It is still waiting: you can still accept it.")
        for o in db.query("SELECT * FROM case_offers WHERE case_id=? AND status='open'", (c["id"],)):
            db.execute("UPDATE case_offers SET status='expired' WHERE id=?", (o["id"],))
            await _edit(o["chat_id"], o["message_id"], f"{summary(c)}\n\n{note}", _buttons(c["id"], with_pass=False))
        try:
            if red:
                await _tell_farmer(c, "no_doctor_red")
            elif c.get("urgency") == "yellow" or c.get("status") == "escalated":
                await _tell_farmer(c, "no_doctor_wait")
        except Exception:
            log.exception("could not tell the farmer that no doctor took case %s", c["id"])
        done += 1
    return done


async def offer_loop(every: float = 10.0) -> None:
    while True:
        try:
            await expire_due()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("offer loop error")
        await asyncio.sleep(every)


# ---------------------------------------------------------------- the doctor talks to the bot

def _norm(text: str) -> str:
    keep = "".join(ch if unicodedata.category(ch)[0] in "LMN" or ch.isspace() else " " for ch in text.lower())
    return " ".join(keep.split())


COMMANDS: dict[str, list[str]] = {
    "list": ["available", "available cases", "any case", "any cases", "any new case", "new case", "new cases",
             "pending", "pending cases", "open cases", "waiting", "cases", "list", "next case",
             "கேஸ் இருக்கா", "கேஸ்", "புது கேஸ்", "வழக்கு", "केस", "कोई केस", "नया केस", "मामले"],
    "mine": ["my case", "my cases", "active case", "current case", "case details", "details",
             "என் கேஸ்", "मेरा केस"],
    "done": ["done", "done with this case", "finished", "close case", "close this case", "end case",
             "முடிந்தது", "முடிஞ்சது", "हो गया", "खत्म"],
    "accept": ["accept", "i accept", "accept it", "accept case", "i will take it", "i ll take it", "take it",
               "ஏற்கிறேன்", "எடுக்கிறேன்", "स्वीकार", "मैं लूंगा", "मैं लूँगा"],
    "help": ["help", "start", "what can you do"],
}


def command_of(text: str, on_case: bool = False) -> tuple[str | None, int | None]:
    """A short doctor command ("any cases available?", "accept 12", "case 12", "done"), else (None, None).
    Anything longer, or without a command word, is a message for the farmer. While the doctor is talking
    with a farmer (on_case), only an exact command or button counts: "take it to the clinic" is advice."""
    t = _norm(text)
    num = re.search(r"\d+", t)
    n = int(num.group()) if num else None
    words = t.split()
    if not words or len(words) > 7:
        return None, None
    if re.fullmatch(r"(case|கேஸ்|केस)\s*\d+", t):
        return "switch", n
    if on_case:
        bare = re.sub(r"\s*\d+$", "", t)
        for intent in ("accept", "done", "mine", "list", "help"):
            if any(bare == _norm(p) for p in COMMANDS[intent]):
                return intent, n
        return None, None
    for intent in ("accept", "done", "mine", "list", "help"):
        for phrase in COMMANDS[intent]:
            p = _norm(phrase)
            if t == p or (len(p.split()) > 1 and p in t) or (len(words) <= 4 and p in words):
                return intent, n
    if t in ("yes", "ok", "okay", "ஆமா", "சரி", "हाँ", "हां", "ठीक है"):
        return "yes", None
    return None, None


def _waiting_cases() -> list[dict[str, Any]]:
    return db.query("SELECT id FROM cases WHERE claimed_by IS NULL AND offer_state IN ('offered','expired')"
                    " AND status NOT IN ('closed','resolved') ORDER BY CASE urgency WHEN 'red' THEN 0"
                    " WHEN 'yellow' THEN 1 ELSE 2 END, created_at DESC LIMIT 5")


async def list_cases(vet: dict[str, Any]) -> tuple[str, str, dict | None]:
    """(text, short spoken version, buttons) for "any cases available?"."""
    waiting = [_case(r["id"]) for r in _waiting_cases()]
    mine = db.query("SELECT id FROM cases WHERE claimed_by=? AND status NOT IN ('closed','resolved')"
                    " ORDER BY claimed_at DESC LIMIT 3", (vet["id"],))
    parts, rows = [], []
    if waiting:
        parts.append(f"📋 {len(waiting)} case{'s' if len(waiting) > 1 else ''} waiting for a doctor:")
        for c in waiting:
            parts.append("\n" + summary(c))
            rows.append([{"text": f"✅ Accept #{c['id']}", "callback_data": f"acc:{c['id']}"}])
        spoken = (f"There {'are' if len(waiting) > 1 else 'is'} {len(waiting)} case{'s' if len(waiting) > 1 else ''} "
                  f"waiting. The most urgent: {(waiting[0].get('species') or 'an animal')}, "
                  f"{waiting[0].get('condition_en') or 'not sure yet'}. Tap accept to take it.")
    else:
        parts.append("✅ No cases waiting right now. You will get a message here as soon as a farmer reports one.")
        spoken = "No cases are waiting right now."
    if mine:
        parts.append("\n🩺 Your cases: " + ", ".join(f"#{r['id']}" for r in mine)
                     + (f" (talking about #{vet['active_case_id']})" if vet.get("active_case_id") else ""))
    return "\n".join(parts), spoken, {"inline_keyboard": rows} if rows else None


async def _answer(vet: dict[str, Any], text: str, spoken: str | None, by_voice: bool, markup: dict | None = None) -> None:
    """Reply to the doctor in text, and also by voice when the doctor spoke."""
    chat = _chat(vet)
    if by_voice and spoken:
        try:
            ogg = await speech.synthesize(spoken, "en")
            if ogg:
                with ogg.open("rb") as fh:
                    await _bot()._call("sendVoice", data={"chat_id": chat}, files={"voice": (ogg.name, fh, "audio/ogg")})
        except Exception as e:
            log.info("could not voice the answer to the doctor: %s", e)
    await _send(chat, text, markup)


async def handle(vet: dict[str, Any], p: dict[str, Any]) -> None:
    """One Telegram update from a linked doctor's chat."""
    bot = _bot()
    chat = _chat(vet)
    if p["kind"] == "doctor_cb":
        action, _, num = p["data"].partition(":")
        case_id = int(num) if num.isdigit() else 0
        if action in ("chat", "hear"):
            c = db.get_case(case_id)
            mine = bool(c) and c.get("claimed_by") == vet["id"]
            note = "" if mine else "Only the doctor who accepted this case can open it."
            await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"], "text": note,
                                                         "show_alert": not mine})
            if mine and action == "chat":
                await send_chat(chat, case_id)
            elif mine and not await send_voice(chat, case_id):
                await _send(chat, "The farmer did not send a voice note about this case.")
            return
        if action != "acc" and action != "pass":
            await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
            return
        if action == "pass":
            db.execute("UPDATE case_offers SET status='passed' WHERE case_id=? AND vet_id=? AND status='open'",
                       (case_id, vet["id"]))
            c = _case(case_id)
            await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"], "text": "Passed"})
            if c:
                await _edit(chat, p.get("reply_to"), f"{summary(c)}\n\nYou passed. Others can still take it.",
                            _buttons(case_id, with_pass=False))
            return
        ok, said = await accept(vet, case_id)
        await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"], "text": said,
                                                     "show_alert": not ok})
        if ok:
            await send_case_details(_vet(vet["id"]), case_id)
        return
    if p["kind"] == "start":
        await _send(chat, welcome_text(vet), keyboard(vet))
        return
    if p["kind"] not in ("text", "audio"):
        await _send(chat, "Please send a voice note or text. (Photos and other files are not passed to the farmer yet.)")
        return

    by_voice = p["kind"] == "audio"
    said, media = (p.get("text") or "").strip(), None
    if by_voice:
        await bot.typing(vet["tg_chat"], "typing")
        media = await bot.download(p["file_id"], "doctor", ".ogg")
        try:
            said = (await speech.transcribe(media, min_seconds=0.4)).text.strip()   # "Accept" is short
        except speech.STTError as e:
            log.warning("could not transcribe the doctor's voice note: %s", e)
            said = ""
        if not said:
            await _answer(vet, "Sorry, I could not hear that clearly. Please say it again, or type it.",
                          "Sorry, I could not hear that clearly. Please say it again.", True)
            return
    vet = _vet(vet["id"]) or vet
    active = vet.get("active_case_id")
    intent, num = command_of(said, on_case=bool(active))

    if intent in ("list", "help") or (intent == "yes" and not active and not _latest_offer(vet)):
        text, spoken, markup = await list_cases(vet)
        if intent == "help":
            text = welcome_text(vet) + "\n\n" + text
        await _answer(vet, text, spoken, by_voice, markup)
        return
    if intent in ("accept", "yes") and not (intent == "yes" and active):
        case_id = num or _latest_offer(vet)
        if not case_id:
            msg = _taken_note(vet) or "There is no case waiting to accept right now."
            await _answer(vet, msg, msg, by_voice)
            return
        ok, msg = await accept(vet, case_id)
        await _answer(vet, msg, msg, by_voice)
        if ok:
            await send_case_details(_vet(vet["id"]), case_id)
        return
    if intent == "switch":
        c = db.get_case(num or 0)
        if c and c.get("claimed_by") == vet["id"]:
            db.execute("UPDATE vet_hospitals SET active_case_id=? WHERE id=?", (c["id"], vet["id"]))
            await send_case_details(_vet(vet["id"]), c["id"])
        elif c and not c.get("claimed_by") and c.get("offer_state") in OPEN_CASE_STATES:
            await _send(chat, summary(_case(c["id"])), _buttons(c["id"], with_pass=False))
        else:
            await _answer(vet, f"Case #{num} is not yours or not available.", "That case is not available.", by_voice)
        return
    if intent == "mine":
        if active:
            await send_case_details(vet, active)
        else:
            text, spoken, markup = await list_cases(vet)
            await _answer(vet, "You are not on a case right now.\n\n" + text, spoken, by_voice, markup)
        return
    if intent == "done":
        db.execute("UPDATE vet_hospitals SET active_case_id=NULL WHERE id=?", (vet["id"],))
        msg = (f"✅ Finished with case #{active}. The farmer still gets PashuVaani's 2-day check-in."
               if active else "You have no case open.")
        await _answer(vet, msg, "Done. Finished with this case." if active else msg, by_voice, KEYBOARD_IDLE)
        return

    # anything else is for the farmer on the doctor's current case
    if not active:
        taken = _taken_note(vet)
        text, spoken, markup = await list_cases(vet)
        first = (f"{taken} This was not sent to the farmer." if taken
                 else "You have not accepted a case yet, so this was not sent to anyone.")
        await _answer(vet, f"{first}\n\n{text}", f"{first} {spoken}", by_voice, markup)
        return
    try:
        out = await send_reply(active, said, media, vet["id"])
    except Exception:
        log.exception("doctor %s could not reply on case %s", vet["id"], active)
        await _send(chat, "Sorry, that could not be sent to the farmer. Please try again.")
        return
    farmer = db.one("SELECT f.name FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE c.id=?", (active,)) or {}
    echo = f"✅ Sent to {farmer.get('name') or 'the farmer'} (case #{active}), as a voice note:\n{out['for_farmer']}"
    if out["said_en"] and out["said_en"] != out["for_farmer"]:
        echo += f"\n\n(You said: {out['said_en']})"
    await _send(chat, echo)


def _taken_note(vet: dict[str, Any]) -> str | None:
    """The doctor tries to answer a case someone else took in the last hour: say who has it."""
    row = db.one("SELECT o.case_id, c.claimed_by FROM case_offers o JOIN cases c ON c.id=o.case_id WHERE o.vet_id=?"
                 " AND o.status='taken' AND c.claimed_at>? ORDER BY c.claimed_at DESC LIMIT 1",
                 (vet["id"], db.now() - 3600))
    if not row:
        return None
    return f"{doctor_name(_vet(row['claimed_by']))} is already working on case #{row['case_id']}."


def _latest_offer(vet: dict[str, Any]) -> int | None:
    row = db.one("SELECT o.case_id FROM case_offers o JOIN cases c ON c.id=o.case_id WHERE o.vet_id=?"
                 " AND o.status IN ('open','expired') AND c.claimed_by IS NULL ORDER BY o.sent_at DESC LIMIT 1",
                 (vet["id"],))
    if row:
        return row["case_id"]
    waiting = _waiting_cases()
    return waiting[0]["id"] if waiting else None


# ---------------------------------------------------------------- the doctor's reply reaches the farmer

async def _voice_doctor_reply(message_id: int, text: str, lang: str, farmer: dict | None = None,
                              doctor: str | None = None) -> None:
    from . import messaging
    tts = None
    try:
        tts = await speech.synthesize(text, lang)
        if tts:
            db.execute("UPDATE messages SET tts_path=? WHERE id=?", (str(tts), message_id))
    except Exception:   # the farmer still has the words and the doctor's own voice
        log.exception("could not voice the doctor's reply %s", message_id)
    if farmer and messaging.is_chat_app(farmer["channel_id"]):   # a Telegram / WhatsApp farmer gets it in their chat
        await messaging.deliver(farmer, text, tts, header=f"👩‍⚕️ {doctor or 'Doctor'}:")


async def send_reply(case_id: int, said: str, media_path: Path | None, vet_id: int | None = None,
                     wait_for_voice: bool = True, official: dict[str, Any] | None = None) -> dict[str, Any]:
    """The doctor's words (any language) -> the farmer's language -> saved, spoken and sent to the farmer.
    Used by the web dashboard, the doctor's Telegram chat and the official handling an emergency."""
    case = db.get_case(case_id)
    if not case:
        raise ValueError(f"no case {case_id}")
    farmer = db.one("SELECT * FROM farmers WHERE id=?", (case["farmer_id"],))
    farmer_lang = farmer.get("language") or case.get("language") or "hi"
    for_farmer, said_en = said, said
    if said:
        try:
            out = await agent.doctor_reply_for_farmer(said, farmer_lang)
            for_farmer, said_en = out.text_for_farmer.strip() or said, out.text_en.strip() or said
        except agent.AgentError as e:
            log.warning("could not translate the doctor's reply, sending it as said: %s", e)
    mid = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="out", sender="doctor",
                         kind="audio" if media_path else "text", media_path=str(media_path) if media_path else None,
                         tts_path=None, transcript=for_farmer or None,
                         translation_en=said_en or None, language=farmer_lang)
    vet_id = None if official else (vet_id or case.get("vet_hospital_id"))
    if vet_id and not case.get("claimed_by") and claim(vet_id, case_id):   # replying from the dashboard takes the case
        c, vet = _case(case_id), _vet(vet_id)
        if c and vet and _bot().enabled:
            _spawn(_close_other_offers(c, vet))
    if for_farmer:
        vet = _vet(vet_id) or {}
        who = official["name"] if official else (doctor_name(vet) if vet else None)
        job = _voice_doctor_reply(mid, for_farmer, farmer_lang, farmer, who)
        if wait_for_voice:
            await job
        else:
            _spawn(job)
    db.update_case(case_id, needs_human=0)   # the doctor has been in touch
    conv = db.get_conversation(farmer["channel_id"])
    if conv and conv.get("case_id") == case_id:   # the farmer is mid-conversation on this case: tell PashuVaani
        conv["history"].append({"role": "doctor", "text": said_en or for_farmer or "(voice note)"})
        db.save_conversation(conv)
    elif not conv or official or (vet_id and (_vet(vet_id) or {}).get("active_case_id") == case_id):
        # no conversation, or one about something else: the farmer's next words answer the doctor on this case
        db.save_conversation({"channel_id": farmer["channel_id"], "case_id": case_id, "stage": "followup",
                              "followups_asked": 0, "confirm_attempts": 0, "photo_paths": [],
                              "history": [{"role": "doctor", "text": said_en or for_farmer or "(voice note)"}]})
    return {"message_id": mid, "for_farmer": for_farmer, "said_en": said_en}


# ---------------------------------------------------------------- the farmer's answers reach the doctor

def farmer_said(case_id: int | None, message_id: int | None) -> bool:
    """A farmer's new message on a case a Telegram doctor has accepted: pass it to the doctor in English.
    True when that doctor is talking with the farmer right now: then the doctor answers, not PashuVaani."""
    if not case_id or not message_id or not _bot().enabled:
        return False
    c = db.get_case(case_id)
    if not c:
        return False
    vet = _vet(c.get("claimed_by"))
    off = db.one("SELECT * FROM officials WHERE id=? AND tg_chat IS NOT NULL", (c["official_id"],)) \
        if c.get("official_id") else None
    staff = False
    if vet and vet.get("tg_chat"):
        _spawn(_forward(_chat(vet), case_id, message_id))
        staff = vet.get("active_case_id") == case_id
    if off:   # the official calling about this emergency hears the farmer too
        _spawn(_forward(_chat(off), case_id, message_id))
        staff = staff or (c.get("official_at") or 0) > db.now() - config.CONVERSATION_TIMEOUT_SECONDS
    return staff


async def _forward(chat: str, case_id: int, message_id: int) -> None:
    from .webapi import _fill_english
    m = db.one("SELECT * FROM messages WHERE id=?", (message_id,))
    if not m:
        return
    await asyncio.sleep(1.5)   # the transcript of a voice note may still be being saved
    m = db.one("SELECT * FROM messages WHERE id=?", (message_id,)) or m
    await _fill_english([m])
    name = (db.one("SELECT name FROM farmers WHERE id=?", (m["farmer_id"],)) or {}).get("name") or "Farmer"
    words = (m.get("translation_en") or m.get("transcript") or "").strip()
    try:
        if m["kind"] == "audio" and str(m.get("media_path", "")).endswith(".ogg") and Path(m["media_path"]).exists():
            with Path(m["media_path"]).open("rb") as fh:
                await _bot()._call("sendVoice", data={"chat_id": chat, "caption": f"👨‍🌾 {name} (case #{case_id})"},
                                   files={"voice": (Path(m["media_path"]).name, fh, "audio/ogg")})
        if m["kind"] == "image" and m.get("media_path") and Path(m["media_path"]).exists():
            with Path(m["media_path"]).open("rb") as fh:
                await _bot()._call("sendPhoto", data={"chat_id": chat, "caption": f"👨‍🌾 {name} (case #{case_id})"},
                                   files={"photo": (Path(m["media_path"]).name, fh)})
        if words:
            original = (m.get("transcript") or "").strip()
            text = f"👨‍🌾 {name} (case #{case_id}): {words}"
            if original and original != words:
                text += f"\n({original})"
            await _send(chat, text)
    except Exception as e:
        log.info("could not forward the farmer's message to chat %s: %s", chat, e)

