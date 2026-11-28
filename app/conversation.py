"""Per-farmer conversation flow.

    voice note ─► STT ─► agent turn ─► validate (allowed action + safety) ─► speak reply
                                     │
   gathering ──(≤2 follow-ups)──► confirming ──(farmer says yes)──► advice ──► 2-day check-in
                                     │  └─(corrected, 2nd time)──► human handoff (yellow)
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any, Protocol

from . import agent, config, db, geo, languages, safety, speech
from .channel import InboundMessage

log = logging.getLogger(__name__)

_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
URGENCY_RANK = {"none": 0, "green": 1, "yellow": 2, "red": 3}


class Channel(Protocol):
    name: str

    async def download(self, file_id: str, subdir: str, suffix: str) -> Path: ...
    def keyboard(self, labels: dict[str, str], need_phone: bool) -> dict[str, Any]: ...
    async def send_text(self, channel_id: str, text: str, reply_markup: dict | None = None) -> None: ...
    async def send_voice(self, channel_id: str, ogg: Path, reply_markup: dict | None = None) -> None: ...


# ---------------------------------------------------------------- sending

async def say(ch: Channel, farmer: dict[str, Any], lang: str, spoken: str, text: str | None = None,
              case_id: int | None = None) -> None:
    """Send a voice note in the farmer's language plus a text copy/summary, and log both."""
    markup = ch.keyboard(languages.button_labels(lang), need_phone=not farmer.get("phone"))
    ogg = await speech.synthesize(spoken, lang)
    if ogg:
        from . import audio
        dur = await audio.duration_seconds(ogg)
        if dur > 40:
            log.warning("voice reply is %.0fs (target < 40s) for farmer %s", dur, farmer["id"])
        await ch.send_voice(farmer["channel_id"], ogg)
    await ch.send_text(farmer["channel_id"], text or spoken, reply_markup=markup)
    db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="out", kind="audio" if ogg else "text",
                   media_path=str(ogg) if ogg else None, transcript=spoken, language=lang)


# ---------------------------------------------------------------- state helpers

def allowed_actions(conv: dict[str, Any]) -> list[str]:
    stage = conv["stage"]
    if stage == "followup":
        return ["followup_update", "escalate_to_human"]
    if stage == "confirming":
        if conv.get("confirm_attempts", 0) >= config.MAX_CONFIRM_ATTEMPTS:
            return ["give_advice", "escalate_to_human"]
        return ["give_advice", "confirm_facts", "escalate_to_human"]
    # gathering
    if conv.get("followups_asked", 0) >= config.MAX_FOLLOWUP_QUESTIONS:
        return ["confirm_facts", "escalate_to_human"]
    return ["ask_followup", "confirm_facts", "escalate_to_human"]


def validate(turn: agent.TriageTurn, allowed: list[str]) -> list[str]:
    problems = []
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


def case_context(case: dict[str, Any] | None) -> dict[str, Any]:
    if not case:
        return {}
    keys = ["species", "animals_affected", "symptoms_en", "facts_en", "condition_en", "urgency",
            "reportable_disease", "first_aid", "status"]
    return {k: case.get(k) for k in keys if case.get(k) not in (None, "", [])}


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
        if vet:
            parts.append(languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"]))
        if urgency == "red" or not vet:
            parts.append(languages.phrase("call_1962", lang))
    spoken = " ".join(p for p in parts if p)

    lines = [f"{languages.URGENCY_EMOJI[urgency]} {languages.urgency_label(urgency, lang)}"]
    if turn.summary_text:
        lines.append(turn.summary_text.strip())
    lines += [f"{i}. {s}" for i, s in enumerate(turn.first_aid[:4], 1)]
    if turn.reportable_disease != "none":
        lines.append("⚠️ " + languages.phrase("isolate", lang))
    if urgency in ("yellow", "red"):
        if vet:
            lines.append("🏥 " + languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"]))
        if urgency == "red" or not vet:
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

    if msg.kind == "start":
        db.add_message(farmer_id=farmer["id"], direction="in", kind="text", ext_message_id=msg.ext_id, transcript="/start")
        await say(ch, farmer, lang, languages.phrase("welcome", lang))
        return

    if msg.kind == "contact":
        db.update_farmer(farmer["id"], phone=msg.phone)
        db.add_message(farmer_id=farmer["id"], direction="in", kind="text", ext_message_id=msg.ext_id,
                       transcript="[shared phone number]")
        farmer = db.get_or_create_farmer(msg.channel_id)
        await ch.send_text(farmer["channel_id"], "✅", reply_markup=ch.keyboard(languages.button_labels(lang), False))
        return

    if msg.kind == "location":
        district = geo.district_for(msg.lat, msg.lon)  # type: ignore[arg-type]
        db.update_farmer(farmer["id"], lat=msg.lat, lon=msg.lon, district=district)
        if conv and conv.get("case_id"):
            db.update_case(conv["case_id"], lat=msg.lat, lon=msg.lon, district=district)
        db.add_message(farmer_id=farmer["id"], case_id=conv.get("case_id") if conv else None, direction="in",
                       kind="location", ext_message_id=msg.ext_id, transcript=f"{msg.lat},{msg.lon}")
        farmer = db.get_or_create_farmer(msg.channel_id)
        await say(ch, farmer, lang, languages.phrase("location_received", lang))
        return

    if msg.kind == "unsupported":
        await say(ch, farmer, lang, languages.phrase("welcome", lang))
        return

    # --- the message carries content: start or continue a case
    if conv is None:
        case_id = db.create_case(farmer)
        conv = {"channel_id": msg.channel_id, "case_id": case_id, "stage": "gathering",
                "followups_asked": 0, "confirm_attempts": 0, "history": [], "photo_paths": []}
    case_id = conv["case_id"]

    new_text = ""
    stt_lang = None
    msg_id = None
    if msg.kind == "image":
        path = msg.media_path or await ch.download(msg.media_file_id, "photos", ".jpg")  # type: ignore[arg-type]
        conv["photo_paths"].append(str(path))
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="image",
                                ext_message_id=msg.ext_id, media_path=str(path), transcript=msg.text)
        if msg.text:
            new_text = msg.text
        elif not conv["history"]:
            db.save_conversation(conv)  # hold the photo until the voice note arrives
            await say(ch, farmer, lang, languages.phrase("photo_received", lang), case_id=case_id)
            return
        else:
            new_text = "[The farmer sent a new photo without speaking.]"

    elif msg.kind == "audio":
        path = msg.media_path or await ch.download(msg.media_file_id, "voice", ".ogg")  # type: ignore[arg-type]
        try:
            tr = await speech.transcribe(path, lang_hint=lang)
        except speech.STTError as e:
            log.error("all STT providers failed: %s", e)
            tr = speech.Transcription("", lang, 0.0, "failed", 0.0)
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="audio",
                                ext_message_id=msg.ext_id, media_path=str(path), transcript=tr.text,
                                language=tr.language, stt_confidence=tr.confidence)
        if not tr.text or tr.confidence < config.MIN_STT_CONFIDENCE:
            log.info("low STT confidence %.2f (%s) for %s", tr.confidence, tr.provider, msg.ext_id)
            db.save_conversation(conv)
            await say(ch, farmer, tr.language or lang, languages.phrase("not_heard", tr.language or lang), case_id=case_id)
            return
        new_text, stt_lang = tr.text, tr.language

    elif msg.kind == "text":
        new_text = msg.text or ""
        msg_id = db.add_message(case_id=case_id, farmer_id=farmer["id"], direction="in", kind="text",
                                ext_message_id=msg.ext_id, transcript=new_text)

    await run_agent_turn(ch, farmer, conv, new_text, stt_lang, msg_id)


async def run_agent_turn(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], new_text: str,
                         stt_lang: str | None, msg_id: int | None) -> agent.TriageTurn | None:
    case_id = conv["case_id"]
    case = db.get_case(case_id)
    vet = geo.nearest_hospital(farmer.get("lat"), farmer.get("lon"))
    allowed = allowed_actions(conv)
    ctx = {
        "stage": conv["stage"], "allowed_actions": allowed, "followups_asked": conv["followups_asked"],
        "confirm_attempts": conv["confirm_attempts"], "stt_language": stt_lang, "history": conv["history"],
        "farmer": {"village": farmer.get("village"), "district": farmer.get("district"),
                   "known_language": farmer.get("language"), "location_shared": farmer.get("lat") is not None},
        "case": case_context(case),
    }
    photos = [Path(p) for p in conv["photo_paths"] if Path(p).exists()]

    turn: agent.TriageTurn | None = None
    for attempt in range(2):
        try:
            turn = await agent.run_turn(ctx, new_text, photos)
        except agent.AgentError as e:
            log.error("agent error: %s", e)
            turn = None
            break
        problems = validate(turn, allowed)
        if not problems:
            break
        log.warning("agent turn rejected (attempt %d): %s", attempt + 1, problems)
        ctx["correction"] = "Your previous answer was rejected: " + "; ".join(problems) + ". Answer again."
        turn = None if attempt == 1 else turn
    lang = languages.normalize(turn.language if turn else (stt_lang or farmer.get("language")))

    if msg_id and turn:
        db.execute("UPDATE messages SET translation_en=?, language=? WHERE id=?", (turn.transcript_en, lang, msg_id))
    if turn and farmer.get("language") != lang:
        db.update_farmer(farmer["id"], language=lang)
        db.update_case(case_id, language=lang)

    if turn is not None and not turn.understood:
        db.save_conversation(conv)
        await say(ch, farmer, lang, languages.phrase("not_heard", lang), case_id=case_id)
        return turn

    if turn is not None:
        conv["history"].append({"role": "farmer", "text": f"{new_text}  (English: {turn.transcript_en})"})
        _record_facts(case_id, farmer, turn)

    # ---- act
    if turn is None or turn.action == "escalate_to_human":
        await _escalate(ch, farmer, conv, lang, turn)
        return turn

    if turn.action == "ask_followup":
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
        await say(ch, farmer, lang, with_photo_note(turn.reply_text, turn, lang), case_id=case_id)
        return turn

    if turn.action == "give_advice":
        spoken, summary = advice_speech(turn, lang, vet)
        spoken = with_photo_note(spoken, turn, lang)
        db.update_case(
            case_id, status="advised", urgency=turn.urgency, condition_en=turn.condition_en,
            condition_local=turn.condition_local, first_aid=turn.first_aid[:4], advice_text=spoken,
            reportable_disease=None if turn.reportable_disease == "none" else turn.reportable_disease,
            nearest_vet=vet, followup_due=db.now() + config.FOLLOWUP_DELAY_SECONDS,
        )
        db.clear_conversation(conv["channel_id"])
        await say(ch, farmer, lang, spoken, summary, case_id=case_id)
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
        if outcome == "improved":
            spoken, summary = turn.reply_text, turn.summary_text or turn.reply_text
        else:
            spoken, summary = advice_speech(turn, lang, vet)
            prev = (case or {}).get("urgency") or "green"
            new = turn.urgency if turn.urgency != "none" else "yellow"
            fields["urgency"] = new if URGENCY_RANK[new] > URGENCY_RANK[prev] else prev
            fields["needs_human"] = 1 if outcome == "worse" else (case or {}).get("needs_human", 0)
        db.update_case(case_id, **fields)
        db.clear_conversation(conv["channel_id"])
        await say(ch, farmer, lang, spoken, summary, case_id=case_id)
        return turn
    return turn


def _record_facts(case_id: int, farmer: dict[str, Any], turn: agent.TriageTurn) -> None:
    fields: dict[str, Any] = {}
    if turn.animal not in ("unknown",):
        fields["species"] = turn.animal
        fields["animal_id"] = db.get_or_create_animal(farmer["id"], turn.animal)
    if turn.animals_affected:
        fields["animals_affected"] = turn.animals_affected
    if turn.symptoms_en:
        fields["symptoms_en"] = turn.symptoms_en
    if turn.condition_en:
        fields["condition_en"] = turn.condition_en
    if fields:
        db.update_case(case_id, **fields)


async def _escalate(ch: Channel, farmer: dict[str, Any], conv: dict[str, Any], lang: str,
                    turn: agent.TriageTurn | None) -> None:
    """Unsure after two read-backs, a safety failure, or an agent error: yellow + human handoff."""
    case_id = conv["case_id"]
    case = db.get_case(case_id) or {}
    urgency = turn.urgency if turn and URGENCY_RANK.get(turn.urgency, 0) >= URGENCY_RANK["yellow"] else "yellow"
    if URGENCY_RANK.get(case.get("urgency") or "none", 0) > URGENCY_RANK[urgency]:
        urgency = case["urgency"]
    spoken = languages.phrase("human_handoff", lang)
    vet = geo.nearest_hospital(farmer.get("lat"), farmer.get("lon"))
    if vet:
        spoken += " " + languages.phrase("nearest_vet", lang, name=vet["name"], phone=vet["phone"])
    db.update_case(case_id, status="escalated", urgency=urgency, needs_human=1, nearest_vet=vet,
                   reportable_disease=(turn.reportable_disease if turn and turn.reportable_disease != "none" else None),
                   followup_due=db.now() + config.FOLLOWUP_DELAY_SECONDS)
    db.clear_conversation(conv["channel_id"])
    text = f"{languages.URGENCY_EMOJI[urgency]} {languages.urgency_label(urgency, lang)}\n{spoken}"
    await say(ch, farmer, lang, spoken, text, case_id=case_id)
    if turn and turn.reportable_disease != "none":
        geo.check_outbreak(case_id)


# ---------------------------------------------------------------- two-day check-in

async def send_due_followups(ch: Channel, prefix: str = "tg:") -> int:
    due = db.query(
        "SELECT c.*, f.channel_id FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE c.followup_due <= ?"
        " AND c.followup_sent_at IS NULL AND c.status IN ('advised','escalated')", (db.now(),))
    sent = 0
    for c in due:
        if str(c["channel_id"]).startswith("seed:"):
            db.update_case(c["id"], followup_sent_at=db.now())  # seeded demo farmers have no chat
            continue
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


async def followup_loop(ch: Channel, every: float = 30.0, prefix: str = "tg:") -> None:
    while True:
        try:
            await send_due_followups(ch, prefix)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("follow-up loop error")
        await asyncio.sleep(every)
