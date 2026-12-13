"""The district veterinary officer (or the 1962 desk) on Telegram: every emergency, at once.

A red case is never read back to the farmer for a "yes" first. The moment PashuVaani sees an emergency
(the AI's urgency, or the emergency words in app/redflags.py), every linked official gets the case with the
farmer's phone number and location, and the farmer is told help is coming and to call 1962. The official
taps "📞 I am calling the farmer": the other officials see who has it, and the farmer is told who is calling.
The doctors get the same case as a red offer at the same time (app/doctors.py).

An official links their Telegram by scanning the QR code on the district page (t.me/<bot>?start=o<code>).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from . import config, db, doctors

log = logging.getLogger(__name__)

DEFAULT_NAME = "District Veterinary Officer"


def _official(official_id: int | None) -> dict[str, Any] | None:
    return db.one("SELECT * FROM officials WHERE id=?", (official_id,)) if official_id else None


def default_official() -> dict[str, Any]:
    """The district's officer (one row, made on first use)."""
    row = db.one("SELECT * FROM officials ORDER BY id LIMIT 1")
    if row:
        return row
    db.execute("INSERT INTO officials(name, district, link_code, created_at) VALUES(?,?,?,?)",
               (DEFAULT_NAME, "Kanchipuram",
                uuid.uuid4().hex[:12], db.now()))
    return db.one("SELECT * FROM officials ORDER BY id LIMIT 1")


def link_code(official_id: int) -> str:
    o = _official(official_id) or {}
    if o.get("link_code"):
        return o["link_code"]
    code = uuid.uuid4().hex[:12]
    db.execute("UPDATE officials SET link_code=? WHERE id=?", (code, official_id))
    return code


def official_for_chat(chat_channel: str) -> dict[str, Any] | None:
    return db.one("SELECT * FROM officials WHERE tg_chat=?", (chat_channel,))


def linked() -> list[dict[str, Any]]:
    return db.query("SELECT * FROM officials WHERE tg_chat IS NOT NULL ORDER BY id")


def link(chat_channel: str, code: str) -> dict[str, Any] | None:
    """The official scanned the district QR code: this chat now gets every emergency (and stops being a
    doctor's or a farmer's chat)."""
    o = db.one("SELECT * FROM officials WHERE link_code=?", (code,))
    if not o:
        return None
    db.execute("UPDATE vet_hospitals SET tg_chat=NULL, active_case_id=NULL WHERE tg_chat=?", (chat_channel,))
    db.execute("DELETE FROM chat_links WHERE chat_channel=?", (chat_channel,))
    db.execute("UPDATE officials SET tg_chat=? WHERE id=?", (chat_channel, o["id"]))
    return _official(o["id"])


def welcome_text(o: dict[str, Any]) -> str:
    return (f"🚨 Welcome, {o['name']}. This chat now gets every emergency PashuVaani hears, the moment it hears it.\n\n"
            "• Each alert has the farmer's phone number and location. The farmer is told to call 1962 and that "
            "help is coming.\n"
            "• Tap 📞 I am calling the farmer when you take it: the other officials see that you have it, and the "
            "farmer is told who is calling.\n"
            "• The doctors get the same case at the same time and can talk to the farmer through PashuVaani.")


# ---------------------------------------------------------------- the alert

def _buttons(case_id: int, has_phone: bool = True) -> dict[str, Any]:
    take = "📞 I am calling the farmer" if has_phone else "🙋 I will handle it"
    return {"inline_keyboard": [[{"text": take, "callback_data": f"call:{case_id}"}],
                                [{"text": "📜 Read the chat", "callback_data": f"chat:{case_id}"},
                                 {"text": "🎧 Hear the farmer", "callback_data": f"hear:{case_id}"}]]}


def _has_phone(c: dict[str, Any]) -> bool:
    return bool((c.get("farmer") or {}).get("phone"))


def alert_text(c: dict[str, Any]) -> str:
    how = ("" if _has_phone(c) else "\n\nNo phone number saved: tap 🙋 I will handle it, then send a voice note or "
           "text here. The farmer hears it in their own language, and their answers come back here.")
    return ("🚨 EMERGENCY. Please contact the farmer now.\n\n" + doctors.case_card(c)
            + "\n\nThe farmer was told to call 1962 and that help is coming. The doctors have it too." + how)


def alert(case_id: int) -> None:
    """A red case: every linked official gets it now (once per case). Does nothing when Telegram is off."""
    if not doctors._bot().enabled or not linked():
        return
    farmer = db.one("SELECT f.channel_id FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE c.id=?", (case_id,)) or {}
    if str(farmer.get("channel_id", "")).startswith("demo:"):
        return
    doctors._spawn(send_alerts(case_id))


async def send_alerts(case_id: int) -> int:
    c = doctors._case(case_id)
    if not c:
        return 0
    msgs = db.query("SELECT * FROM messages WHERE case_id=? ORDER BY created_at", (case_id,))
    sent = 0
    for o in linked():
        if db.one("SELECT 1 AS x FROM official_alerts WHERE case_id=? AND official_id=?", (case_id, o["id"])):
            continue
        chat = doctors._chat(o)
        try:
            mid = await doctors._send(chat, alert_text(c), _buttons(case_id, _has_phone(c)))
            await doctors.send_photos(chat, msgs)
        except Exception as e:
            log.warning("could not alert official %s about case %s: %s", o["id"], case_id, e)
            continue
        db.execute("INSERT INTO official_alerts(case_id, official_id, chat_id, message_id, sent_at) VALUES(?,?,?,?,?)",
                   (case_id, o["id"], chat, mid, db.now()))
        sent += 1
    return sent


async def take(o: dict[str, Any], case_id: int) -> tuple[bool, str]:
    """"I am calling the farmer": the first official to tap has it; the farmer is told who is calling."""
    if db.changed("UPDATE cases SET official_id=?, official_at=? WHERE id=? AND official_id IS NULL",
                  (o["id"], db.now(), case_id)) != 1:
        c = db.get_case(case_id) or {}
        if c.get("official_id") == o["id"]:
            return True, "You already have this one."
        return False, f"{(_official(c.get('official_id')) or {}).get('name', 'Another official')} is already calling."
    c = doctors._case(case_id)
    for a in db.query("SELECT * FROM official_alerts WHERE case_id=?", (case_id,)):
        if a["official_id"] == o["id"]:
            note = ("📞 You are calling the farmer." if _has_phone(c) else
                    "🙋 It is yours. Send a voice note or text here: the farmer hears it in their own language.")
        else:
            note = f"✋ {o['name']} has this one."
        await doctors._edit(a["chat_id"], a["message_id"], f"{alert_text(c)}\n\n{note}",
                            {"inline_keyboard": _buttons(case_id)["inline_keyboard"][1:]})
    try:
        await doctors._tell_farmer(c, "official_calling", name=o["name"])
    except Exception:
        log.exception("could not tell the farmer that the official is calling (case %s)", case_id)
    return True, "Thank you. The farmer has been told you are on it."


async def handle(o: dict[str, Any], p: dict[str, Any]) -> None:
    """One Telegram update from an official's chat."""
    bot = doctors._bot()
    chat = doctors._chat(o)
    if p["kind"] == "doctor_cb":
        action, _, num = p["data"].partition(":")
        case_id = int(num) if num.isdigit() else 0
        if action == "call":
            ok, said = await take(o, case_id)
            await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"], "text": said,
                                                         "show_alert": not ok})
            return
        await bot._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
        if action == "chat" and db.get_case(case_id):
            await doctors.send_chat(chat, case_id)
        elif action == "hear" and db.get_case(case_id) and not await doctors.send_voice(chat, case_id):
            await doctors._send(chat, "The farmer did not send a voice note about this case.")
        return
    if p["kind"] == "start":
        await doctors._send(chat, welcome_text(o), {"remove_keyboard": True})
        return
    case_id = handling(o)
    if case_id and p["kind"] in ("text", "audio"):
        await reply(o, case_id, p)
        return
    open_red = db.query("SELECT id FROM cases WHERE urgency='red' AND status NOT IN ('closed','resolved')"
                        " AND created_at>? ORDER BY created_at DESC LIMIT 5", (db.now() - 24 * 3600,))
    text = ("You get every emergency here as soon as PashuVaani hears it. "
            + (f"Open emergencies today: {', '.join('#' + str(r['id']) for r in open_red)}." if open_red
               else "No open emergencies today."))
    await doctors._send(chat, text)


def handling(o: dict[str, Any]) -> int | None:
    """The emergency this official took ("I will handle it") and is still on, if any."""
    row = db.one("SELECT id FROM cases WHERE official_id=? AND official_at>? AND status NOT IN ('closed','resolved')"
                 " ORDER BY official_at DESC LIMIT 1", (o["id"], db.now() - config.CONVERSATION_TIMEOUT_SECONDS))
    return row["id"] if row else None


async def reply(o: dict[str, Any], case_id: int, p: dict[str, Any]) -> None:
    """The official's voice note or text -> the farmer's language -> the farmer, like a doctor's reply."""
    from . import speech
    bot = doctors._bot()
    chat = doctors._chat(o)
    said, media = (p.get("text") or "").strip(), None
    if p["kind"] == "audio":
        media = await bot.download(p["file_id"], "doctor", ".ogg")
        try:
            said = (await speech.transcribe(media, min_seconds=0.4)).text.strip()
        except speech.STTError as e:
            log.warning("could not transcribe the official's voice note: %s", e)
            said = ""
        if not said:
            await doctors._send(chat, "Sorry, I could not hear that clearly. Please say it again, or type it.")
            return
    try:
        out = await doctors.send_reply(case_id, said, media, official=o)
    except Exception:
        log.exception("official %s could not reply on case %s", o["id"], case_id)
        await doctors._send(chat, "Sorry, that could not be sent to the farmer. Please try again.")
        return
    await doctors._send(chat, f"✅ Sent to the farmer (case #{case_id}), as a voice note:\n{out['for_farmer']}")
