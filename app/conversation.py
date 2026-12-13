"""Per-farmer conversation flow.

    voice note ─► STT ─► agent turn ─► validate (allowed action + safety) ─► speak reply
                                     │
   gathering ──(≤2 follow-ups)──► confirming ──(farmer says yes)──► advice ──► 2-day check-in
                                     │  └─(corrected, 2nd time)──► human handoff (yellow)
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Protocol

from . import agent, config, db, doctors, gemini, geo, guidelines, languages, lifecycle, listening, officials, redflags, safety, speech
from .channel import InboundMessage

log = logging.getLogger(__name__)

_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
EMERGENCY_WAIT_SECONDS = 12.0
URGENCY_RANK = {"none": 0, "green": 1, "yellow": 2, "red": 3}


class Channel(Protocol):
    name: str

    async def send_text(self, channel_id: str, text: str) -> None: ...
    async def send_voice(self, channel_id: str, ogg: Path) -> None: ...


# ---------------------------------------------------------------- sending

async def say(ch: Channel, farmer: dict[str, Any], lang: str, spoken: str, text: str | None = None,
              case_id: int | None = None) -> None:
    """Send a voice note in the farmer's language plus a text copy/summary, and log both."""
    ogg = await speech.synthesize(spoken, lang)
    if ogg:
        from . import audio
        dur = await audio.duration_seconds(ogg)
        if dur > 40:
            log.warning("voice reply is %.0fs (target < 40s) for farmer %s", dur, farmer["id"])
        await ch.send_voice(farmer["channel_id"], ogg)
    await ch.send_text(farmer["channel_id"], text or spoken)
    db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="out", kind="audio" if ogg else "text",
                   media_path=str(ogg) if ogg else None, transcript=spoken, language=lang)


# ---------------------------------------------------------------- state helpers

PHOTO_ONLY = "[The farmer sent a new photo without speaking.]"
TAPPED = "(The farmer tapped"   # a button press handed to the AI as words: not speech, no language to check
PAST_DAYS = 30


def _ago(t: float | None) -> str:
    s = max(0, db.now() - (t or db.now()))
    if s < 3600:
        return f"{max(1, int(s // 60))} minutes ago"
    if s < 86400:
        return f"{int(s // 3600)} hours ago"
    return f"{int(s // 86400)} days ago"


def recent_cases(farmer_id: int, exclude: int | None = None) -> list[dict[str, Any]]:
    """The farmer's cases from the last PAST_DAYS days with a real problem in them, for the AI to answer
    "what happened to my goat?" from facts, not guesses."""
    rows = db.query(
        "SELECT c.*, a.name AS animal_name, a.name_en AS animal_name_en FROM cases c"
        " LEFT JOIN animals a ON a.id=c.animal_id WHERE c.farmer_id=? AND c.id IS DISTINCT FROM ?"
        " AND c.created_at>=? AND c.status!='info' AND COALESCE(c.demo, 0)=0"
        " AND (c.condition_en IS NOT NULL OR c.facts_en IS NOT NULL) ORDER BY c.created_at DESC LIMIT 5",
        (farmer_id, exclude, db.now() - PAST_DAYS * 86400))
    out = []
    for r in rows:
        c = db.decode_case(r)
        said = db.query("SELECT COALESCE(translation_en, transcript) AS t FROM messages WHERE case_id=? AND"
                        " sender='doctor' ORDER BY created_at DESC LIMIT 2", (c["id"],))
        doctor = db.one("SELECT doctor_name, name FROM vet_hospitals WHERE id=?", (c["claimed_by"],)) \
            if c.get("claimed_by") else None
        ended = c["status"] in ("closed", "resolved")
        out.append({
            "case_id": c["id"],
            "animal": " ".join(x for x in (c.get("species"), c.get("animal_name_en") or c.get("animal_name")) if x),
            "problem": c.get("condition_en") or c.get("facts_en"),
            "urgency": c.get("urgency"),
            "status": "ended" if ended else c["status"],
            "how_it_ended": lifecycle.REASONS.get(c.get("closed_reason") or "", "the farmer said the animal is better"
                                                  if c["status"] == "resolved" else None) if ended else None,
            "ended": _ago(c.get("closed_at") or c.get("updated_at")) if ended else None,
            "started": _ago(c.get("created_at")),
            "doctor": (doctor or {}).get("doctor_name") or (doctor or {}).get("name"),
            "doctor_last_words": [s["t"] for s in reversed(said) if s.get("t")],
            "advice_given": c.get("first_aid") or [],
        })
    return out
PHOTO_ASKED = "(PashuVaani asked for a photo before the read-back; if the farmer has none, read the facts back now.)"


def allowed_actions(conv: dict[str, Any], has_problem: bool = True) -> list[str]:
    """has_problem: the case already holds a health problem. Until then the farmer may just be talking
    about their herd or sending the doctor a note, so a plain reply (no triage) is allowed."""
    stage = conv["stage"]
    if stage == "gathering" and not has_problem:
        return ["ask_followup", "confirm_facts", "escalate_to_human", "just_reply"]
    if stage == "followup":   # the 2-day check-in, or the doctor wrote to the farmer
        return ["followup_update", "escalate_to_human", "just_reply"]
    if stage == "confirming":
        if conv.get("confirm_attempts", 0) >= config.MAX_CONFIRM_ATTEMPTS:
            return ["give_advice", "escalate_to_human"]
        return ["give_advice", "confirm_facts", "escalate_to_human"]
    # gathering
    if conv.get("followups_asked", 0) >= config.MAX_FOLLOWUP_QUESTIONS:
        return ["confirm_facts", "escalate_to_human"]
    return ["ask_followup", "confirm_facts", "escalate_to_human"]


NOT_CONFIRMED = "the farmer has not said yes to the read-back; read the facts back again and ask if they are right"
WRONG_LANGUAGE = "answer in the language the farmer is speaking now"


def validate(turn: agent.TriageTurn, allowed: list[str], said: str | None = None, flags: list[str] | None = None,
             reply_language: tuple[str, ...] = ()) -> list[str]:
    """What is wrong with the AI's answer ([] = fine). `said`: the farmer's own words this turn; `flags`: the
    emergency signs found in them without the AI; `reply_language`: what they are speaking right now."""
    problems = []
    if turn.understood and reply_language and turn.language not in reply_language:
        problems.append(f"{WRONG_LANGUAGE}: {' or '.join(reply_language)}")
    if said is not None and turn.action == "give_advice" and turn.farmer_confirmed == "yes" \
            and not listening.said_yes(said, turn.transcript_en):
        problems.append(NOT_CONFIRMED)
    floor = redflags.minimum_urgency(flags or [])
    if turn.action in ("give_advice", "followup_update") and turn.followup_outcome != "improved" \
            and URGENCY_RANK.get(turn.urgency, 0) < URGENCY_RANK[floor]:
        problems.append(f"the farmer's own words contain emergency signs ({', '.join(flags or [])}): "
                        f"urgency must be at least {floor}")
    if turn.action not in allowed:
        problems.append(f"action {turn.action!r} is not allowed now; choose one of {allowed}")
    if turn.action == "give_advice" and turn.farmer_confirmed != "yes":
        problems.append("give_advice needs the farmer to have confirmed the read-back (farmer_confirmed=yes)")
    if turn.action in ("give_advice", "followup_update") and turn.urgency == "none" and turn.followup_outcome != "improved":
        problems.append("urgency must be green, yellow or red when giving advice")
    if turn.action == "give_advice" and len(turn.first_aid) > 4:
        problems.append("at most four first-aid steps")
    if turn.reportable_disease != "none" and turn.urgency == "green":
        problems.append("a suspected reportable disease is at least yellow")
    spoken = " ".join([turn.reply_text, turn.summary_text, *turn.first_aid])
    problems += [f"safety: {v}" for v in safety.violations(spoken)]
    return problems


def farmer_words(conv: dict[str, Any], case: dict[str, Any] | None, new_text: str) -> str:
    """The words to search for emergency signs: everything the farmer said about this problem. Once they have
    corrected a read-back, only the corrected facts count, so "no, she can stand" is not held against them."""
    if conv["stage"] == "followup":
        return new_text
    if conv.get("confirm_attempts", 0) >= 2:
        return f"{(case or {}).get('facts_en') or ''}. {new_text}"
    return " . ".join([*(h.get("text", "") for h in conv.get("history", []) if h.get("role") == "farmer"), new_text])


def case_context(case: dict[str, Any] | None) -> dict[str, Any]:
    if not case:
        return {}
    keys = ["species", "animals_affected", "symptoms_en", "facts_en", "condition_en", "urgency",
            "reportable_disease", "first_aid", "status"]
    return {k: case.get(k) for k in keys if case.get(k) not in (None, "", [])}


LOOK_ALIKE = [{"cow", "buffalo"}, {"goat", "sheep"}]


def photo_problem(turn: agent.TriageTurn, named: str | None, new_photo: bool) -> str | None:
    """Our own check of a photo the farmer just sent: "not_relevant" (no animal in it) or "wrong_animal" (another
    kind of animal than the one they named before the photo), else None. The AI only says what it sees."""
    if not new_photo or turn.photo_shows == "no_photo":
        return None
    if turn.photo_shows == "no_animal":
        return "not_relevant"
    named = named if named not in (None, "", "unknown", "other") else None
    seen = turn.photo_shows
    if named and seen != "other_animal" and seen != named and not any({seen, named} <= pair for pair in LOOK_ALIKE):
        return "wrong_animal"
    return None


def with_photo_note(spoken: str, turn: agent.TriageTurn, lang: str) -> str:
    """Blurry photo: still answer from the voice note, and ask for a clearer picture."""
    if turn.photo_quality == "blurry":
        return f"{spoken} {languages.phrase('blurry_photo', lang)}"
    return spoken


def advice_speech(turn: agent.TriageTurn, lang: str, vet: dict[str, Any] | None) -> tuple[str, str]:
    """Compose the final spoken reply and the text summary. Safety lines are fixed strings."""
    urgency = turn.urgency if turn.urgency != "none" else "yellow"
    parts = [turn.reply_text.strip()]
    if turn.reportable_disease != "none":
        parts.append(languages.phrase("isolate", lang))
    if urgency in ("yellow", "red"):
        parts.append(languages.phrase("confirm_vet", lang))
        if vet and vet.get("phone"):
            parts.append(languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"]))
        if urgency == "red" or not (vet and vet.get("phone")):
            parts.append(languages.phrase("call_1962", lang))
    spoken = " ".join(p for p in parts if p)

    lines = [f"{languages.URGENCY_EMOJI[urgency]} {languages.urgency_label(urgency, lang)}"]
    if turn.summary_text:
        lines.append(turn.summary_text.strip())
    lines += [f"{i}. {s}" for i, s in enumerate(turn.first_aid[:4], 1)]
    if turn.reportable_disease != "none":
        lines.append("⚠️ " + languages.phrase("isolate", lang))
    if urgency in ("yellow", "red"):
        if vet and vet.get("phone"):
            lines.append("🏥 " + languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"]))
        if urgency == "red" or not (vet and vet.get("phone")):
            lines.append("☎️ " + languages.phrase("call_1962", lang))
        lines.append(languages.phrase("confirm_vet", lang))
    return spoken, "\n".join(lines)


# ---------------------------------------------------------------- entry point

async def handle(msg: InboundMessage, ch: Channel) -> None:
    async with _locks[msg.channel_id]:
        try:
            await _handle(msg, ch)
        except Exception:
            log.exception("failed handling %s", msg.ext_id)
            farmer = db.get_or_create_farmer(msg.channel_id)
            lang = farmer.get("language") or "hi"
            try:
                await say(ch, farmer, lang, languages.phrase("human_handoff", lang))
            except Exception:
                log.exception("could not even send the fallback message")


async def _handle(msg: InboundMessage, ch: Channel) -> None:
    if db.message_seen(msg.ext_id):
        return
    farmer = db.get_or_create_farmer(msg.channel_id, msg.sender_name)
    lang = farmer.get("language") or "hi"
    conv = db.get_conversation(msg.channel_id)
    if conv and conv["stage"] != "followup" and db.now() - conv["updated_at"] > config.CONVERSATION_TIMEOUT_SECONDS:
        db.clear_conversation(msg.channel_id)
        conv = None
    route = msg.raw.get("route")   # "case" / "new": the farmer answered "this animal, or a new one?"
    pend = _pending.get(msg.channel_id)
    if pend and not route and msg.kind == "text" and 0 < len((msg.text or "").split()) <= 4:
        # answered in words instead of with the buttons (or on a channel without buttons)
        db.add_message(case_id=pend["case_id"], farmer_id=farmer["id"], direction="in", kind="text",
                       ext_message_id=msg.ext_id, transcript=msg.text)
        await _choose(msg.channel_id, "new" if _NEW_WORDS.search(msg.text or "") else "case", ch)
        return
    _pending.pop(msg.channel_id, None)   # anything else: the question is dropped, this message decides again
    # A doctor (or the officer) is working on one of this farmer's cases: the photo they asked for, or an
    # answer, goes to that case. A conversation PashuVaani is having right now about another case wins.
    talking = doctors.talking_case(farmer["id"]) if msg.kind != "location" else None
    if route == "new":
        talking, conv = None, None
    elif talking and conv and conv["case_id"] != talking and conv["stage"] != "followup" \
            and db.now() - conv["updated_at"] <= config.REPLY_WINDOW_SECONDS:
        talking = None
    if talking and (not conv or conv["case_id"] != talking):
        conv = {"channel_id": msg.channel_id, "case_id": talking, "stage": "followup",
                "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}

    if msg.kind == "location":
        district = geo.district_for(msg.lat, msg.lon)  # type: ignore[arg-type]
        db.update_farmer(farmer["id"], lat=msg.lat, lon=msg.lon, district=district)
        if conv and conv.get("case_id"):
            vet = geo.doctor_for(msg.lat, msg.lon)
            db.update_case(conv["case_id"], lat=msg.lat, lon=msg.lon, district=district,
                           vet_hospital_id=vet["id"] if vet else None)
        db.add_message(farmer_id=farmer["id"], case_id=conv.get("case_id") if conv else None, direction="in",
                       kind="location", ext_message_id=msg.ext_id, transcript=f"{msg.lat},{msg.lon}")
        farmer = db.get_or_create_farmer(msg.channel_id)
        await say(ch, farmer, lang, languages.phrase("location_received", lang))
        return

    # --- the message carries content: start or continue a case
    if conv is None:
        vet = geo.doctor_for(farmer.get("lat"), farmer.get("lon"))
        case_id = db.create_case(farmer, vet["id"] if vet else None)
        conv = {"channel_id": msg.channel_id, "case_id": case_id, "stage": "gathering",
                "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}
    case_id = conv["case_id"]

    new_text = ""
    stt_lang = None
    msg_id = None
    if msg.kind == "image":
        path = msg.media_path
        conv["photo_paths"].append(str(path))
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="image",
                                ext_message_id=msg.ext_id, media_path=str(path), transcript=msg.text)
        if msg.text:
            new_text = msg.text
        elif not conv["history"] and not talking:
            db.save_conversation(conv)  # hold the photo until the voice note arrives
            await say(ch, farmer, lang, languages.phrase("photo_received", lang), case_id=case_id)
            return
        else:
            new_text = PHOTO_ONLY

    elif msg.kind == "audio" and gemini.enabled() and not await _sarvam_heard(msg, lang):
        # No Sarvam (or Sarvam failed): Gemini listens and answers in the same request.
        heard = (msg.text or "").strip()
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="audio",
                                ext_message_id=msg.ext_id, media_path=str(msg.media_path), transcript=heard or None)
        note = "[The farmer's voice note is attached as audio. Listen to it.]"
        if heard:
            note += f" (The phone's speech recognition guessed: {heard})"
        if talking and _is_emergency(heard):
            await _emergency_while_talking(ch, farmer, conv, talking, heard, lang, msg_id, route,
                                           text=note, audio=msg.media_path)
            return
        if talking and route != "case" and not doctors.replying_to_staff(talking, farmer["id"], heard, msg_id):
            await _ask_which_case(ch, farmer, talking, lang, msg_id=msg_id, text=note, said=heard, audio=msg.media_path)
            return
        if doctors.farmer_said(case_id, msg_id):
            await _to_doctor(ch, farmer, conv, heard, lang)
            return
        await run_agent_turn(ch, farmer, conv, note, None, msg_id, audio=msg.media_path)
        return

    elif msg.kind == "audio":
        path = msg.media_path
        tr = _heard.pop(msg.ext_id, None)
        if tr is None:
            try:
                tr = await speech.transcribe(path, lang_hint=lang)  # type: ignore[arg-type]
            except speech.STTError as e:
                log.warning("server speech-to-text unavailable: %s", e)
                tr = speech.Transcription("", lang, 0.0, "failed", 0.0)
        if (not tr.text or tr.confidence < config.MIN_STT_CONFIDENCE) and (msg.text or "").strip():
            # the app's own speech recognition heard the farmer; use that transcript
            tr = speech.Transcription(msg.text.strip(), lang, 0.8, "browser", tr.duration)
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="audio",
                                ext_message_id=msg.ext_id, media_path=str(path), transcript=tr.text,
                                language=tr.language, stt_confidence=tr.confidence)
        if not tr.text or tr.confidence < config.MIN_STT_CONFIDENCE:
            log.info("low STT confidence %.2f (%s) for %s", tr.confidence, tr.provider, msg.ext_id)
            db.save_conversation(conv)
            heard_lang = (tr.language if tr.text else None) or lang   # nothing heard: stay in the farmer's language
            await say(ch, farmer, heard_lang, languages.phrase("not_heard", heard_lang), case_id=case_id)
            return
        new_text, stt_lang = tr.text, tr.language

    elif msg.kind == "text":
        new_text = msg.text or ""
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="text",
                                ext_message_id=msg.ext_id, transcript=new_text)

    # emergency words always take the emergency path, even in the middle of a talk with a doctor
    if talking and msg.kind != "image" and _is_emergency(new_text):
        await _emergency_while_talking(ch, farmer, conv, talking, new_text, lang, msg_id, route, stt_lang=stt_lang)
        return
    # maybe a new animal, not an answer to the doctor: ask the farmer rather than guess
    if talking and route != "case" and msg.kind != "image" \
            and not doctors.replying_to_staff(talking, farmer["id"], new_text, msg_id):
        await _ask_which_case(ch, farmer, talking, lang, msg_id=msg_id, text=new_text, said=new_text, stt_lang=stt_lang)
        return
    # a doctor who accepted this case on Telegram gets it in English; while they are talking, they answer
    if doctors.farmer_said(case_id, msg_id):
        await _to_doctor(ch, farmer, conv, new_text, lang)
        return
    await run_agent_turn(ch, farmer, conv, new_text, stt_lang, msg_id)


async def _to_doctor(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], said: str, lang: str) -> None:
    conv["history"].append({"role": "farmer", "text": said or "(voice note)"})
    db.save_conversation(conv)
    await say(ch, farmer, lang, languages.phrase("sent_to_doctor", lang), case_id=conv["case_id"])


_heard: dict[str, speech.Transcription] = {}

# ---------------------------------------------------------------- "this animal, or a new one?"

# channel -> the message waiting for the farmer's answer {case_id, msg_id, text, said, stt_lang, audio}
_pending: dict[str, dict[str, Any]] = {}
_NEW_WORDS = re.compile(r"new|another|other|naya|nayi|नया|नई|नवीन|दूसर|புது|புதிய|வேற|ಹೊಸ|ಬೇರೆ|కొత్త|వేరే|নতুন|অন্য|ନୂଆ|ଅନ୍ୟ",
                        re.IGNORECASE)


async def _ask_which_case(ch: Channel, farmer: dict[str, Any], case_id: int, lang: str, *, msg_id: int | None,
                          text: str, said: str, stt_lang: str | None = None, audio: Path | None = None) -> None:
    """The farmer has a case with a doctor and says something that may be about another animal: ask."""
    _pending[farmer["channel_id"]] = {"case_id": case_id, "msg_id": msg_id, "text": text, "said": said,
                                      "stt_lang": stt_lang, "audio": str(audio) if audio else None}
    c = db.get_case(case_id) or {}
    a = db.one("SELECT name, name_en FROM animals WHERE id=?", (c.get("animal_id"),)) if c.get("animal_id") else None
    name = ((a or {}).get("name") or (a or {}).get("name_en") or "").strip()
    question = languages.phrase("which_case", lang, name=name) if name else languages.phrase("which_case_unnamed", lang)
    await say(ch, farmer, lang, question, case_id=case_id)
    if getattr(ch, "name", "") == "telegram":
        same = name or languages.phrase("btn_same_animal", lang)
        await ch.send_text(farmer["channel_id"], f"👇 {question}", reply_markup={"inline_keyboard": [[
            {"text": same, "callback_data": f"which:case:{case_id}"},
            {"text": languages.phrase("btn_new_animal", lang), "callback_data": "which:new"}]]})


async def choose_case(channel_id: str, choice: str, ch: Channel) -> None:
    """The farmer tapped "same animal" ("case") or "new animal" ("new")."""
    async with _locks[channel_id]:
        try:
            await _choose(channel_id, choice, ch)
        except Exception:
            log.exception("could not route the farmer's answer for %s", channel_id)


async def _choose(channel_id: str, choice: str, ch: Channel) -> None:
    p = _pending.pop(channel_id, None)
    if not p:
        return
    farmer = db.one("SELECT * FROM farmers WHERE channel_id=?", (channel_id,))
    lang = farmer.get("language") or "hi"
    if choice == "case" and lifecycle.is_open(db.get_case(p["case_id"])):
        conv = db.get_conversation(channel_id)
        if not conv or conv.get("case_id") != p["case_id"]:
            conv = {"channel_id": channel_id, "case_id": p["case_id"], "stage": "followup",
                    "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}
        doctors.farmer_said(p["case_id"], p["msg_id"])
        await _to_doctor(ch, farmer, conv, p["said"], lang)
        return
    await _start_new_case(ch, farmer, p["msg_id"], p["text"], p["stt_lang"], Path(p["audio"]) if p["audio"] else None)


async def _start_new_case(ch: Channel, farmer: dict[str, Any], msg_id: int | None, text: str,
                          stt_lang: str | None, audio: Path | None = None) -> None:
    """A new animal: a new case with its own number, and PashuVaani's usual questions (or, for emergency
    words, straight to the emergency path: officer and doctors alerted, no read-back)."""
    vet = geo.doctor_for(farmer.get("lat"), farmer.get("lon"))
    case_id = db.create_case(farmer, vet["id"] if vet else None)
    if msg_id:
        db.execute("UPDATE messages SET case_id=? WHERE id=?", (case_id, msg_id))
    conv = {"channel_id": farmer["channel_id"], "case_id": case_id, "stage": "gathering",
            "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}
    await run_agent_turn(ch, farmer, conv, text, stt_lang, msg_id, **({"audio": audio} if audio else {}))


async def choose_past(channel_id: str, choice: str, ch: Channel) -> None:
    """The farmer tapped "<animal>'s last case" ("case:<id>") or "New problem" ("new")."""
    async with _locks[channel_id]:
        try:
            conv = db.get_conversation(channel_id)
            farmer = db.one("SELECT * FROM farmers WHERE channel_id=?", (channel_id,))
            if not conv or not farmer:
                return
            if choice.startswith("case:"):
                conv["past_hint"] = int(choice.split(":")[1])
                text = f"{TAPPED} the button: they are asking about case #{conv['past_hint']}.)"
            else:
                conv["no_past"] = True
                text = f"{TAPPED} the button: this is a new problem, not about an earlier case. Start triage.)"
            await run_agent_turn(ch, farmer, conv, text, None, None)
        except Exception:
            log.exception("could not route the farmer's past-case answer for %s", channel_id)


def _is_emergency(text: str) -> bool:
    return bool(text) and redflags.minimum_urgency(redflags.red_flags(text)) == "red"


async def _emergency_while_talking(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], talking: int,
                                   said: str, lang: str, msg_id: int | None, route: str | None, *,
                                   text: str | None = None, stt_lang: str | None = None,
                                   audio: Path | None = None) -> None:
    """Emergency words while a doctor is working on one of this farmer's cases. Never just a chat message:
    about that animal, the case turns red, the doctor gets a 🚨 line, the officer is alerted and the farmer is
    told to call 1962. About another animal (or unclear): a new case, straight into the emergency path."""
    if route != "case" and not doctors.replying_to_staff(talking, farmer["id"], said, msg_id):
        await _start_new_case(ch, farmer, msg_id, text or said, stt_lang, audio)
        return
    flags = redflags.red_flags(said)
    db.update_case(talking, urgency="red", needs_human=1)
    doctors.farmer_said(talking, msg_id)             # the doctor hears the farmer's own words
    doctors.emergency_note(talking, flags)           # with a 🚨 line on top
    officials.alert(talking)
    spoken = languages.phrase("emergency_alerted" if officials.linked() else "emergency_doctors", lang)
    if not conv or conv.get("case_id") != talking:
        conv = {"channel_id": farmer["channel_id"], "case_id": talking, "stage": "followup",
                "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}
    conv["history"] += [{"role": "farmer", "text": said}, {"role": "pashuvaani", "text": spoken}]
    db.save_conversation(conv)
    log.warning("emergency words while a doctor is on case %s: %s", talking, flags)
    await say(ch, farmer, lang, spoken, case_id=talking)


async def _sarvam_heard(msg: InboundMessage, lang: str) -> bool:
    """With a Sarvam key, Sarvam turns the voice note into text (language detected). Keeps the result for the
    audio branch and returns True; returns False when there is no key or Sarvam failed (Gemini then listens)."""
    if not config.SARVAM_API_KEY:
        return False
    try:
        _heard[msg.ext_id] = await speech.transcribe(msg.media_path, lang_hint=lang)  # type: ignore[arg-type]
        return True
    except speech.STTError as e:
        log.warning("Sarvam speech-to-text failed, Gemini will listen instead: %s", e)
        return False


async def run_agent_turn(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], new_text: str,
                         stt_lang: str | None, msg_id: int | None,
                         audio: Path | None = None) -> agent.TriageTurn | None:
    case_id = conv["case_id"]
    case = db.get_case(case_id)
    vet = geo.doctor_for(farmer.get("lat"), farmer.get("lon"))
    has_problem = bool(case and (case.get("symptoms_en") or case.get("condition_en") or case.get("urgency")))
    allowed = allowed_actions(conv, has_problem)
    if conv["history"] and conv["history"][-1].get("role") == "doctor" and "just_reply" not in allowed:
        allowed.append("just_reply")   # the farmer may be answering the doctor, not PashuVaani
    said = "" if audio is not None or new_text.startswith((PHOTO_ONLY, TAPPED)) else new_text
    reply_language = listening.spoken_languages(said, stt_lang)
    flags = redflags.red_flags(farmer_words(conv, case, new_text))
    ctx = {
        "reply_language": reply_language, "red_flags": flags,
        "stage": conv["stage"], "allowed_actions": allowed, "followups_asked": conv["followups_asked"],
        "confirm_attempts": conv["confirm_attempts"], "stt_language": stt_lang, "history": conv["history"],
        "farmer": {"village": farmer.get("village"), "district": farmer.get("district"),
                   "known_language": farmer.get("language"), "location_shared": farmer.get("lat") is not None,
                   "known_herd": [{"species": a["species"], "name": a["name"] or "", "count": a["count"]}
                                  for a in db.query("SELECT species, name, count FROM animals WHERE farmer_id=?",
                                                    (farmer["id"],))]},
        "case": case_context(case),
    }
    # the farmer's earlier cases: "what happened to my goat?" is answered from them, not triaged as new
    past = recent_cases(farmer["id"], case_id) if conv["stage"] == "gathering" else []
    if past:
        ctx["recent_cases"] = past
        if conv.get("past_hint"):
            allowed[:] = ["about_past_case"]
        elif (not conv.get("no_past") and conv["followups_asked"] == 0 and conv["confirm_attempts"] == 0
              and redflags.minimum_urgency(flags) != "red"):
            allowed += ["about_past_case", "ask_if_past_case"]
    # the official guideline passages that fit this case, for the turn that may give advice (searched on this
    # computer: no extra AI request). The AI names the ones it used; they become citations for the doctor.
    gq = ""
    if "give_advice" in allowed or "followup_update" in allowed:
        gq = guidelines.case_query(case, " ".join(h["text"] for h in conv["history"] if h.get("role") == "farmer"
                                                   and str(h.get("text", "")).isascii()))
        ctx["guidelines"] = guidelines.excerpts(gq)
    photos = [Path(p) for p in conv["photo_paths"] if Path(p).exists()]

    # the language to use when the AI gives no answer
    known = farmer.get("language")
    own_lang = known if known and (not reply_language or known in reply_language) else (
        stt_lang if stt_lang in reply_language else reply_language[0] if reply_language else stt_lang or "hi")
    turn: agent.TriageTurn | None = None
    unconfirmed = False
    for attempt in range(2):
        try:
            ask = (agent.run_turn(ctx, new_text, photos, audio=audio) if audio
                   else agent.run_turn(ctx, new_text, photos))
            # an emergency does not wait for a slow AI: the word lists answer instead
            turn = await (asyncio.wait_for(ask, EMERGENCY_WAIT_SECONDS) if flags else ask)
        except (agent.AgentBusy, TimeoutError) as e:
            log.warning("AI busy: %s", e or type(e).__name__)
            turn = None
            if flags:   # not "try again in a minute": red, 1962 and the doctor, now
                break
            # free-tier limit: keep the conversation where it is, ask the farmer to try again, tell the doctor
            lang = own_lang
            db.update_case(case_id, needs_human=1)
            db.save_conversation(conv)
            await say(ch, farmer, lang, languages.phrase("busy", lang), case_id=case_id)
            return None
        except agent.AgentError as e:
            log.error("agent error: %s", e)
            turn = None
            break
        heard = turn.heard_text if audio is not None else said
        if audio is not None:   # the AI did the listening, so the words are only known now
            flags = redflags.red_flags(farmer_words(conv, case, heard))
            reply_language = listening.spoken_languages(heard)
        if turn.transcript_en:   # the English translation catches dialect words the lists do not know
            flags = list(dict.fromkeys([*flags, *redflags.red_flags(turn.transcript_en)]))
        problems = validate(turn, allowed, heard, flags, reply_language)
        if turn.action in ("about_past_case", "ask_if_past_case") and turn.past_case_id not in {p["case_id"] for p in past}:
            problems.append(f"past_case_id must be one of recent_cases: {[p['case_id'] for p in past]}")
        if attempt == 1 and all(p.startswith(WRONG_LANGUAGE) for p in problems):
            problems = []   # a good answer in the wrong language is better than no answer
        if not problems:
            break
        unconfirmed = problems == [NOT_CONFIRMED]
        log.warning("agent turn rejected (attempt %d): %s", attempt + 1, problems)
        ctx["correction"] = "Your previous answer was rejected: " + "; ".join(problems) + ". Answer again."
        turn = None if attempt == 1 else turn
    lang = languages.normalize(turn.language if turn else own_lang)
    if turn is None and unconfirmed and conv["confirm_attempts"] < config.MAX_CONFIRM_ATTEMPTS and conv["history"]:
        # the AI insists on advising without a yes: repeat the read-back ourselves
        conv["confirm_attempts"] += 1
        readback = next((h["text"] for h in reversed(conv["history"]) if h["role"] == "pashuvaani"), "")
        conv["history"].append({"role": "farmer", "text": new_text})
        conv["history"].append({"role": "pashuvaani", "text": readback})
        db.save_conversation(conv)
        await say(ch, farmer, lang, readback, case_id=case_id)
        return None

    if msg_id and turn:
        db.execute("UPDATE messages SET translation_en=?, language=? WHERE id=?", (turn.transcript_en, lang, msg_id))
        if audio is not None and turn.heard_text.strip():
            db.execute("UPDATE messages SET transcript=?, stt_confidence=? WHERE id=?",
                       (turn.heard_text.strip(), 0.9 if turn.understood else 0.3, msg_id))
            new_text = turn.heard_text.strip()
    if turn and farmer.get("language") != lang:
        db.update_farmer(farmer["id"], language=lang)
        db.update_case(case_id, language=lang)

    if turn is not None and not turn.understood:
        db.save_conversation(conv)
        await say(ch, farmer, lang, languages.phrase("not_heard", lang), case_id=case_id)
        return turn

    # heard clearly, but not about animals: say once what PashuVaani is for (never "please speak again"),
    # and never answer it. Emergency words always win.
    if turn is not None and turn.off_topic and not flags and turn.action not in ("about_past_case", "ask_if_past_case"):
        db.save_conversation(conv)
        await say(ch, farmer, lang, languages.phrase("off_topic", lang), case_id=case_id)
        return turn

    # a photo of something else (no animal, or another kind of animal): ask for the right one; what the farmer
    # said with it is kept, the photo is not used
    new_photo = (db.one("SELECT kind, media_path FROM messages WHERE id=?", (msg_id,)) or {}) if msg_id else {}
    if turn is not None and new_photo.get("kind") == "image" and new_photo.get("media_path") and not flags:
        # a second, separate look at the photo alone: the farmer's words must not decide what it shows
        shows = await agent.what_photo_shows(Path(new_photo["media_path"]))
        if shows:
            turn.photo_shows = shows
    problem = photo_problem(turn, (case or {}).get("species"), new_photo.get("kind") == "image") if turn is not None else None
    if problem:
        turn.photo_quality = problem
    if turn is not None and turn.photo_quality in ("not_relevant", "wrong_animal") and not flags:
        if new_text.strip():
            conv["history"].append({"role": "farmer", "text": f"{new_text}  (English: {turn.transcript_en})"})
        conv["history"].append({"role": "pashuvaani", "text": "(asked for a photo of the right animal)"})
        db.save_conversation(conv)
        await say(ch, farmer, lang, languages.phrase("wrong_photo" if turn.photo_quality == "wrong_animal"
                                                     else "not_animal_photo", lang), case_id=case_id)
        return turn

    if turn is not None:
        conv["history"].append({"role": "farmer", "text": f"{new_text}  (English: {turn.transcript_en})"})
        _record_facts(case_id, farmer, turn)
        if turn.note_for_doctor.strip() or turn.note_for_doctor_en.strip():
            db.add_note(farmer["id"], case_id, vet["id"] if vet else None,
                        turn.note_for_doctor.strip() or turn.note_for_doctor_en.strip(), turn.note_for_doctor_en.strip())

    if turn is not None and case and case.get("needs_human") and case.get("status") in ("gathering", "confirming", "info"):
        db.update_case(case_id, needs_human=0)   # it was flagged only because the AI was busy; it works again

    # An emergency is on the doctor's list as red from the first message, not only once the farmer confirms.
    if turn is not None and conv["stage"] != "followup" and turn.action in ("ask_followup", "confirm_facts"):
        if turn.urgency == "red" or redflags.minimum_urgency(flags) == "red":
            db.update_case(case_id, urgency="red")
        elif turn.farmer_confirmed == "corrected" and (case or {}).get("urgency") == "red":
            db.update_case(case_id, urgency=None)   # the farmer corrected what made it an emergency
        if (turn.urgency == "red" or redflags.minimum_urgency(flags) == "red") and turn.farmer_confirmed != "corrected":
            # An emergency is never read back for a "yes" first: the district officer and every doctor get it
            # now, and the farmer is told help is coming and to call 1962.
            db.update_case(case_id, facts_en=turn.facts_readback_en or turn.transcript_en or None,
                           condition_en=turn.condition_en or None)
            await _escalate(ch, farmer, conv, lang, turn, heard=new_text, flags=flags)
            return turn

    # ---- act
    if turn is None or turn.action == "escalate_to_human":
        await _escalate(ch, farmer, conv, lang, turn, heard=new_text, flags=flags)
        return turn

    photo_asked = any(PHOTO_ASKED in h.get("text", "") for h in conv["history"])
    if (config.ASK_FOR_PHOTO and turn.action == "confirm_facts" and not conv["photo_paths"] and not photo_asked
            and turn.urgency != "red" and redflags.minimum_urgency(flags) != "red"):
        # Before reading the facts back, ask once for a photo: it helps the AI and the doctor. The farmer may
        # send one or say they cannot; the next turn then reads the facts back. Emergencies are not delayed.
        ask = languages.phrase("ask_photo", lang)
        conv["history"].append({"role": "pashuvaani", "text": f"{ask}  {PHOTO_ASKED}"})
        db.save_conversation(conv)
        await say(ch, farmer, lang, ask, case_id=case_id)
        return turn

    if turn.action in ("about_past_case", "ask_if_past_case"):
        if not has_problem:
            db.update_case(case_id, status="info")   # a question, not a new case on the doctors' lists
        conv["history"].append({"role": "pashuvaani", "text": turn.reply_text})
        if turn.action == "about_past_case":
            db.clear_conversation(conv["channel_id"])  # answered: their next words start fresh
        else:
            db.save_conversation(conv)
        await say(ch, farmer, lang, turn.reply_text.strip() or "✅", case_id=case_id)
        if turn.action == "ask_if_past_case" and getattr(ch, "name", "") == "telegram":
            p = next(x for x in past if x["case_id"] == turn.past_case_id)
            label = (p["animal"].split(" ", 1)[-1] if " " in p["animal"] else p["animal"]) or f"#{p['case_id']}"
            await ch.send_text(farmer["channel_id"], f"👇 #{p['case_id']}", reply_markup={"inline_keyboard": [[
                {"text": languages.phrase("btn_that_case", lang, name=label), "callback_data": f"past:case:{p['case_id']}"},
                {"text": languages.phrase("btn_new_problem", lang), "callback_data": "past:new"}]]})
        return turn

    if turn.action == "just_reply":
        # not a health problem (herd update, note for the doctor, greeting): answer, keep the chat open,
        # and keep this conversation off the doctor's case list unless a problem comes up later
        if not has_problem:
            db.update_case(case_id, status="info")
        conv["history"].append({"role": "pashuvaani", "text": turn.reply_text})
        db.save_conversation(conv)
        await say(ch, farmer, lang, turn.reply_text.strip() or "✅", case_id=case_id)
        return turn

    if (case or {}).get("status") == "info":
        db.update_case(case_id, status="gathering")   # a health problem came up in this conversation

    if turn.action == "ask_followup":
        if not new_text.startswith(PHOTO_ONLY):   # re-asking after a photo-only message does not use up a question
            conv["followups_asked"] += 1
        spoken = with_photo_note(turn.reply_text, turn, lang)
        conv["history"].append({"role": "pashuvaani", "text": spoken})
        db.save_conversation(conv)
        await say(ch, farmer, lang, spoken, case_id=case_id)
        return turn

    if turn.action == "confirm_facts":
        conv["confirm_attempts"] += 1
        conv["stage"] = "confirming"
        conv["history"].append({"role": "pashuvaani", "text": turn.reply_text})
        db.update_case(case_id, status="confirming", facts_en=turn.facts_readback_en)
        db.save_conversation(conv)
        spoken = with_photo_note(turn.reply_text, turn, lang)
        if (turn.urgency == "red" or redflags.minimum_urgency(flags) == "red") and "1962" not in spoken:
            spoken += " " + languages.phrase("call_1962", lang)   # never wait for the "yes" to say this
        await say(ch, farmer, lang, spoken, case_id=case_id)
        return turn

    if turn.action == "give_advice":
        spoken, summary = advice_speech(turn, lang, vet)
        spoken = with_photo_note(spoken, turn, lang)
        db.update_case(
            case_id, status="advised", urgency=turn.urgency, condition_en=turn.condition_en,
            condition_local=turn.condition_local, first_aid=turn.first_aid[:4], advice_text=spoken,
            reportable_disease=None if turn.reportable_disease == "none" else turn.reportable_disease,
            nearest_vet=vet, vet_hospital_id=vet["id"] if vet else None,
            followup_due=db.now() + config.FOLLOWUP_DELAY_SECONDS,
            citations=guidelines.cite(turn.guideline_refs, ctx.get("guidelines") or [],
                                      f"{gq} {turn.condition_en} {' '.join(turn.symptoms_en)}"),
        )
        db.clear_conversation(conv["channel_id"])
        await say(ch, farmer, lang, spoken, summary, case_id=case_id)
        doctors.case_ready(case_id)   # every doctor on Telegram gets a short card: first to accept takes it
        if turn.urgency == "red":
            officials.alert(case_id)
        if turn.reportable_disease != "none":
            alert = geo.check_outbreak(case_id)
            if alert:
                log.warning("OUTBREAK ALERT %s: %s cases near %.3f,%.3f", alert["disease"],
                            alert["case_ids"], alert["center_lat"], alert["center_lon"])
        return turn

    if turn.action == "followup_update":
        outcome = turn.followup_outcome if turn.followup_outcome != "not_applicable" else "same"
        status = {"improved": "resolved", "same": "followup_same", "worse": "worse"}[outcome]
        fields: dict[str, Any] = {"status": status, "outcome": outcome}
        was_closed = (case or {}).get("status") == "closed"
        if was_closed:   # a doctor's check-in on a closed case: it stays closed; the doctor hears the answer
            fields.pop("status")
        if outcome == "improved":
            spoken, summary = turn.reply_text, turn.summary_text or turn.reply_text
        else:
            spoken, summary = advice_speech(turn, lang, vet)
            prev = (case or {}).get("urgency") or "green"
            new = turn.urgency if turn.urgency != "none" else "yellow"
            fields["urgency"] = new if URGENCY_RANK[new] > URGENCY_RANK[prev] else prev
            fields["needs_human"] = 1 if outcome == "worse" and not was_closed else (case or {}).get("needs_human", 0)
            cites = guidelines.cite(turn.guideline_refs, ctx.get("guidelines") or [], f"{gq} {turn.condition_en}")
            if cites:
                fields["citations"] = cites
        db.update_case(case_id, **fields)
        db.clear_conversation(conv["channel_id"])
        if outcome == "improved":
            lifecycle.release(case_id)   # resolved: the case has ended
        await say(ch, farmer, lang, spoken, summary, case_id=case_id)
        if outcome == "worse" and not was_closed:
            doctors.case_ready(case_id)
        return turn
    return turn


def _record_facts(case_id: int, farmer: dict[str, Any], turn: agent.TriageTurn) -> None:
    fields: dict[str, Any] = {}
    patient_id = None
    for h in turn.herd:  # herd tracking: named animals and herd counts the farmer mentioned
        if h.species == "unknown" and not h.name:
            continue
        species = h.species if h.species != "unknown" else (turn.animal if turn.animal != "unknown" else "other")
        update = h.update if h.update != "none" or not h.count or h.name else "set"  # a bare number = herd size
        aid = db.apply_herd_update(farmer["id"], species, h.name, update, h.count, case_id if h.is_patient else None,
                                   name_en=h.name_en)
        if h.is_patient:
            patient_id = aid
    if turn.animal not in ("unknown",):
        fields["species"] = turn.animal
        if not patient_id:  # keep an animal linked earlier in this case if it is the same species
            prev = db.one("SELECT a.id FROM cases c JOIN animals a ON a.id=c.animal_id WHERE c.id=? AND a.species=?",
                          (case_id, turn.animal))
            patient_id = prev["id"] if prev else None
        fields["animal_id"] = patient_id or db.upsert_animal(farmer["id"], turn.animal, case_id=case_id)
    elif patient_id:
        fields["animal_id"] = patient_id
    if turn.animals_affected:
        fields["animals_affected"] = turn.animals_affected
    if turn.symptoms_en:
        fields["symptoms_en"] = turn.symptoms_en
    if turn.condition_en:
        fields["condition_en"] = turn.condition_en
    if fields:
        db.update_case(case_id, **fields)


async def _escalate(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], lang: str,
                    turn: agent.TriageTurn | None, heard: str = "", flags: list[str] | None = None) -> None:
    """Unsure after two read-backs, a safety failure, or an agent error: yellow + human handoff.
    Without an AI answer, the farmer's own words are still checked for emergency signs (app/redflags.py):
    those cases become red and the farmer is told to call 1962 now."""
    case_id = conv["case_id"]
    case = db.get_case(case_id) or {}
    urgency = turn.urgency if turn and URGENCY_RANK.get(turn.urgency, 0) >= URGENCY_RANK["yellow"] else "yellow"
    disease = turn.reportable_disease if turn and turn.reportable_disease != "none" else None
    flags = flags or []
    if turn is not None and redflags.minimum_urgency(flags) == "red":
        urgency = "red"
    if turn is None:   # no AI answer: fall back to the word lists
        said = farmer_words(conv, case, heard)
        disease = disease or (None if redflags.reportable(said) == "none" else redflags.reportable(said))
        if flags:
            urgency = "red"
            log.warning("AI unavailable; emergency signs found without it for case %s: %s", case_id, flags)
    if URGENCY_RANK.get(case.get("urgency") or "none", 0) > URGENCY_RANK[urgency]:
        urgency = case["urgency"]
    # red: "emergency, the officer and the doctors are alerted, call 1962"; otherwise "a doctor will call you"
    spoken = languages.phrase(("emergency_alerted" if officials.linked() else "emergency_doctors") if urgency == "red"
                              else "human_handoff", lang)
    if disease:
        spoken += " " + languages.phrase("isolate", lang)
    vet = geo.doctor_for(farmer.get("lat"), farmer.get("lon"))
    if vet and vet.get("phone"):
        spoken += " " + languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"])
    extra = {"symptoms_en": flags} if flags and not case.get("symptoms_en") else {}
    db.update_case(case_id, status="escalated", urgency=urgency, needs_human=1, nearest_vet=vet,
                   vet_hospital_id=vet["id"] if vet else case.get("vet_hospital_id"),
                   reportable_disease=disease, followup_due=db.now() + config.FOLLOWUP_DELAY_SECONDS, **extra)
    try:   # no AI advice here: the doctor still sees the guideline pages that match, marked "related"
        db.update_case(case_id, citations=guidelines.related(db.get_case(case_id)))
    except Exception:
        log.exception("could not find guideline pages for case %s", case_id)
    db.clear_conversation(conv["channel_id"])
    text = f"{languages.URGENCY_EMOJI[urgency]} {languages.urgency_label(urgency, lang)}\n{spoken}"
    if urgency == "red":
        officials.alert(case_id)   # before the voice note is made: seconds count
    doctors.case_ready(case_id)
    await say(ch, farmer, lang, spoken, text, case_id=case_id)
    if disease:
        geo.check_outbreak(case_id)


# ---------------------------------------------------------------- two-day check-in

async def send_due_followups(ch: Channel, prefix: str = "app:") -> int:
    due = db.query(
        "SELECT c.*, f.channel_id FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE c.followup_due <= ?"
        " AND c.followup_sent_at IS NULL AND c.status IN ('advised','escalated')", (db.now(),))
    sent = 0
    for c in due:
        if not str(c["channel_id"]).startswith(prefix):
            continue  # belongs to another channel
        async with _locks[c["channel_id"]]:
            if db.get_conversation(c["channel_id"]):
                continue  # farmer is mid-conversation about something else; try again later
            farmer = db.one("SELECT * FROM farmers WHERE id=?", (c["farmer_id"],))
            lang = c["language"] or farmer.get("language") or "hi"
            text = languages.phrase("followup", lang)
            db.save_conversation({"channel_id": c["channel_id"], "case_id": c["id"], "stage": "followup",
                                  "followups_asked": 0, "confirm_attempts": 0,
                                  "history": [{"role": "pashuvaani", "text": text}], "photo_paths": []})
            db.update_case(c["id"], status="followup_sent", followup_sent_at=db.now())
            try:
                await say(ch, farmer, lang, text, case_id=c["id"])
                sent += 1
            except Exception:
                log.exception("follow-up send failed for case %s", c["id"])
    return sent


async def send_doctor_followups(ch: Channel, prefix: str = "app:") -> int:
    """Check-ins a doctor scheduled from Telegram (⏰): PashuVaani asks the farmer how the animal is now. The
    answer goes to that doctor and PashuVaani answers it like the 2-day check-in. Works on closed cases too:
    the case stays closed, the doctor just hears how the animal is."""
    due = db.query("SELECT c.*, f.channel_id FROM cases c JOIN farmers f ON f.id=c.farmer_id"
                   " WHERE c.doctor_followup_at <= ?", (db.now(),))
    sent = 0
    for c in due:
        if not str(c["channel_id"]).startswith(prefix):
            continue
        async with _locks[c["channel_id"]]:
            if db.get_conversation(c["channel_id"]):
                continue   # mid-conversation about something else: try again in a moment
            farmer = db.one("SELECT * FROM farmers WHERE id=?", (c["farmer_id"],))
            lang = c["language"] or farmer.get("language") or "hi"
            vet = db.one("SELECT doctor_name, name FROM vet_hospitals WHERE id=?",
                         (c["doctor_followup_by"] or c["claimed_by"],)) or {}
            a = db.one("SELECT name, name_en FROM animals WHERE id=?", (c["animal_id"],)) if c.get("animal_id") else None
            animal = ((a or {}).get("name") or "").strip() or languages.phrase("your_animal", lang)
            text = languages.phrase("doctor_followup", lang, doctor=vet.get("doctor_name") or vet.get("name") or "Doctor",
                                    animal=animal)
            db.save_conversation({"channel_id": c["channel_id"], "case_id": c["id"], "stage": "followup",
                                  "followups_asked": 0, "confirm_attempts": 0,
                                  "history": [{"role": "pashuvaani", "text": text}], "photo_paths": []})
            db.execute("UPDATE cases SET doctor_followup_at=NULL, followup_sent_at=? WHERE id=?", (db.now(), c["id"]))
            try:
                await say(ch, farmer, lang, text, case_id=c["id"])
                doctors.followup_sent_note(c["id"])
                sent += 1
            except Exception:
                log.exception("doctor check-in send failed for case %s", c["id"])
    return sent


async def followup_loop(ch: Channel, every: float = 30.0, prefix: str = "app:") -> None:
    while True:
        try:
            if prefix == "app:":   # once, not per channel
                lifecycle.auto_close_due()
            await send_due_followups(ch, prefix)
            await send_doctor_followups(ch, prefix)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("follow-up loop error")
        await asyncio.sleep(every)
