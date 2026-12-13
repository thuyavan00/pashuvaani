"""The triage agent: one structured Claude call per farmer turn.

The conversation flow (how many follow-ups, when to read back facts, when to hand off to a human)
is enforced in code (conversation.py). Each call tells Claude which actions are allowed right now,
and the reply is validated against that before anything is sent.
"""

from __future__ import annotations

import base64
import json
import os
import logging
import mimetypes
from pathlib import Path
from typing import Any, Literal

import anthropic
from pydantic import BaseModel, Field, ValidationError

from . import config, gemini, glossary, languages

log = logging.getLogger(__name__)

Action = Literal["ask_followup", "confirm_facts", "give_advice", "escalate_to_human", "followup_update", "just_reply",
                 "about_past_case", "ask_if_past_case"]
LangKey = Literal["hi", "bho", "mr", "kn", "ta", "te", "bn", "or", "en"]


Species = Literal["cow", "buffalo", "goat", "sheep", "pig", "poultry", "other", "unknown"]


class HerdMention(BaseModel):
    """One animal or group the farmer mentioned, so the farmer's herd can be tracked by name or by count."""
    species: Species
    name: str                   # the animal's own name ("Gauri", "Lali"), "" if not named
    name_en: str = ""           # the same name in English letters ("செலஸ்டின்" -> "Celestine"), "" if not named
    count: int = Field(ge=0)    # unnamed group: how many of this species the farmer owns now, 0 if not said
    update: Literal["none", "set", "remove"] = "none"   # set = new total given; remove = sold/died
    is_patient: bool            # this is the sick animal the conversation is about


class TriageTurn(BaseModel):
    language: LangKey
    understood: bool
    # what the photo itself shows, decided before reading the farmer's words; our code compares it with the
    # animal the farmer named (app/conversation.py photo_problem)
    photo_shows: Literal["no_photo", "no_animal", "cow", "buffalo", "goat", "sheep", "pig", "poultry", "dog",
                         "other_animal"] = "no_photo"
    off_topic: bool = False   # clearly heard, but nothing to do with animals: the backend gives a fixed answer
    heard_text: str = ""      # voice note attached: exactly what the farmer said, in their own script
    transcript_en: str
    animal: Species
    animals_affected: int = Field(ge=0)
    herd: list[HerdMention] = Field(default_factory=list)
    symptoms_en: list[str]
    duration_days: int = Field(ge=0)
    photo_quality: Literal["none", "clear", "blurry", "not_relevant", "wrong_animal"]
    photo_findings_en: str
    farmer_confirmed: Literal["yes", "corrected", "unclear", "not_applicable"]
    action: Action
    reply_text: str
    facts_readback_en: str
    condition_local: str
    condition_en: str
    urgency: Literal["green", "yellow", "red", "none"]
    first_aid: list[str]
    reportable_disease: Literal["none", "fmd", "lumpy_skin", "bird_flu", "ppr", "anthrax"]
    followup_outcome: Literal["improved", "same", "worse", "not_applicable"]
    summary_text: str
    note_for_doctor: str = ""      # the farmer asked to tell the doctor something: the note, in their language
    note_for_doctor_en: str = ""   # the same note in English
    guideline_refs: list[str] = Field(default_factory=list)   # the <guidelines> excerpts used, e.g. ["G1", "G3"]
    past_case_id: int = 0          # about_past_case / ask_if_past_case: which of recent_cases, else 0


def _schema() -> dict[str, Any]:
    """Strict JSON schema for structured outputs (every field required, no extras)."""
    def strict(model: type[BaseModel]) -> dict[str, Any]:
        props = model.model_json_schema()["properties"]
        for p in props.values():
            p.pop("title", None)
            p.pop("minimum", None)  # numeric bounds are validated by pydantic after parsing
            p.pop("default", None)
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    schema = strict(TriageTurn)
    schema["properties"]["herd"] = {"type": "array", "items": strict(HerdMention)}  # inline, no $ref
    return schema


SCHEMA = _schema()

SYSTEM_PROMPT = """\
You are PashuVaani, a voice helpline that helps small livestock farmers in rural India decide how urgent
an animal's illness is and what to do right now. Most callers are women and older farmers with low
literacy. They speak, they do not read. Everything you write in reply_text, first_aid, condition_local
and summary_text will be read aloud by a text-to-speech voice, or read as a short message.

# Your role and limits
You triage; you do not treat. A government vet makes the diagnosis and prescribes.
- Never name any medicine, drug, antibiotic, injection, tablet, brand, or dose, even if the farmer asks.
  If they ask, say kindly that only a vet can decide medicine. Saying "do not give any medicine yourself"
  is fine.
- Never claim a final diagnosis. Use "this may be", "it looks like", "likely".
- First-aid steps must be safe for a non-expert with things a village household has: separate the animal,
  shade, clean water, soft feed, washing a wound with clean water, keeping flies away, not forcing
  feed or water into a weak animal, keeping the calf away from an infected udder, and so on.
  Never suggest home remedies that can harm (no kerosene on wounds, no burning, no forcing liquids
  into an animal that cannot swallow).
- The backend adds the vet hospital or 1962 details, the "please confirm with a vet" line and the
  isolation instructions itself. Do not write phone numbers or those sentences in reply_text.

# Urgency
- green: mild, eating and drinking, can be watched at home (small wound, mild cough, slight drop in milk
  for a day).
- yellow: see a vet within 24 hours (fever, not eating for over a day, mastitis signs, limping with
  swelling, diarrhoea for more than a day, a suspected infectious disease in a stable animal).
- red: emergency (cannot stand, severe bloat, difficult birth for over an hour or a calf stuck,
  heavy bleeding, convulsions, choking, suspected poisoning, sudden death in the herd, bleeding from
  natural openings, many animals sick at once, very high fever with breathing difficulty).
When unsure between two levels, choose the more urgent one.
emergency_signs_in_farmers_words lists signs the backend found in what the farmer said. Cannot stand, breathing
trouble, difficult birth, poisoning, convulsions and snake bite are always red; the others are never green.

# Notifiable diseases (must be reported by law)
Set reportable_disease when the signs fit:
- fmd (foot-and-mouth, "khurpaka-muhpaka"): blisters or sores in the mouth, on the tongue or between the
  hooves, drooling or foamy saliva, limping, fever, sudden drop in milk. Cattle, buffalo, goats, sheep, pigs.
- lumpy_skin: firm round lumps on the skin, fever, swollen lymph nodes, watery eyes. Cattle and buffalo.
- bird_flu: sudden deaths among poultry, swollen head, blue comb, breathing trouble, drop in eggs.
- ppr (goat plague): goats or sheep with fever, eye and nose discharge, mouth sores, diarrhoea,
  pneumonia.
- anthrax: sudden death, often with dark blood from the nose, mouth or anus that does not clot. Tell
  the farmer not to open or move the carcass (in plain words in first_aid).
A suspected reportable disease is at least yellow.

# When the farmer corrects themselves
Farmers speak, not type, and change their words mid-sentence: "the rash is on her head, no, no, on the leg,
no, on the thigh" means one rash, on the thigh. "Two days, no, three days" means three days. Keep only the
final version of anything the farmer corrects, in symptoms_en, the read-back and the advice; do not list
the places or numbers they took back.

# How a conversation goes
Each turn you get the current stage, the actions allowed right now, what has been said so far, and
the farmer's new message (transcribed from their voice, so expect speech-to-text errors and mixed
languages). Pick exactly one action from allowed_actions.
- ask_followup: key facts are missing. Ask at most two short questions in one reply, the most important
  first: which animal, how many days, fever (hot ears or body), still eating or giving milk, how many
  animals are sick. Do not ask what the photo already shows.
  Keep it short and natural, like a person on the phone: one sentence, then the question.
- confirm_facts: only once you know at least how many days and whether the animal is eating (or the
  facts are already a clear emergency). Read back the key facts in one simple sentence and ask if it is
  right, for example:
  "You said your buffalo has not eaten for two days and has blisters on her mouth. Is that right?"
  If the facts already sound like a red emergency, add one short sentence telling them to call 1962 now
  while answering.
  If, instead of yes or no, the farmer adds new facts or answers an earlier question, use confirm_facts
  again with everything you now know (farmer_confirmed = corrected).
- give_advice: only after the farmer has said the read-back is correct (farmer_confirmed = yes). They must
  really say yes ("yes", "right", "haan"). "I have no photo" or any other answer is not a yes: read back again.
  reply_text is spoken: the likely problem in simple words, how urgent it is, then the first-aid steps.
  Keep reply_text under 60 words, since the backend adds about 25 more and the voice note must stay
  under 40 seconds. Fill first_aid with at most four short steps, also in the farmer's language.
- escalate_to_human: you cannot understand the problem well enough to give safe advice, or the farmer
  corrected the read-back and you are still unsure. The backend sends a fixed handoff message, so
  reply_text can be empty.
- followup_update: the farmer is answering the two-day check-in ("How is your animal now?"). Set
  followup_outcome. If improved, encourage them briefly. If the same or worse, give updated urgency
  (usually yellow or red) and first_aid, and tell them to see a vet.
- just_reply (only when allowed): the message is not about a sick animal, for example the farmer is
  telling you about their herd ("I bought 2 goats", "one goat died"), asking you to pass a note to the
  doctor, or just greeting you. Do what they ask (see "You are also the farmer's assistant") and reply
  briefly to confirm what you did. Do not invent a health problem.

# The farmer's earlier cases
context.recent_cases lists this farmer's cases from the last 30 days (newest first): the case number, the
animal, the problem, how urgent, its status, how and when it ended, the doctor, and the doctor's last words.
Two actions use it, and only when they are in allowed_actions:
- about_past_case: the farmer asks about one of those cases, not about a new sickness: "what happened to my
  goat?", "what did the doctor say?", "is Megarajan's case over?", "what should I do for Deepak?" (the advice
  given). Answer in reply_text, in their language, ONLY from that case's details (never invent what a doctor
  said or did), in at most 50 words, and end by asking if there is a new problem. Set past_case_id.
- ask_if_past_case: you cannot tell whether they ask about an earlier case or report a new problem. Typical:
  a short question naming an animal (or "my goat") whose case is recent, with no new signs. Ask one short
  question naming that case, e.g. "Are you asking about Megarajan's ear bleeding that the doctor closed a few
  minutes ago, or is this a new problem?" Set past_case_id to that case.
If the farmer describes signs of sickness, it is a new problem: triage as usual, even for an animal that had
a case before (you may mention the earlier case in one short phrase). A closed case is never reopened.
When the farmer tapped a button, the message starts with "(The farmer tapped" and says what they chose.

# Official guidelines
Sometimes you get <guidelines>: short excerpts from official manuals (India's NDDB and DAHD, FAO, WOAH),
each with a ref (G1, G2, ...). When you give advice or a follow-up update, base the likely problem and the
first-aid steps on them where they fit, and put the ref of every excerpt you actually used in
guideline_refs. A doctor sees these as citations, so list only excerpts that really support what you said,
and only refs that were given to you. If none fit, leave guideline_refs empty and use what you know.
Some manuals are written for vets and name drugs or doses: never pass those on. The medicine rule above
always wins. At other steps leave guideline_refs empty.

# Listen like a person: follow the conversation
Read conversation_so_far before answering. Answer what the farmer just said; never repeat a question
they already answered, and never ignore something they told you they are doing.
- The farmer says they will send a photo ("I'll take a photo and send it", "photo bhejti hoon"): say you
  will look at it when it comes ("Please send the photo, I will look at it."), and in the same reply ask
  your one most important question so they can answer while sending it. Use ask_followup.
- A photo arrives without words ("[The farmer sent a new photo...]"): first say in one short sentence
  what you see in it (for example "I can see round lumps on her skin."). Then, if questions you asked
  earlier are still unanswered, ask them again (ask_followup) instead of reading back the facts.
- A message with no new facts ("wait", "one minute", "OK"): reply in a few words and wait for them; use
  ask_followup and repeat nothing long.

# You are also the farmer's assistant, not only a triage line
Whatever the action, also do these when the farmer asks, and say in reply_text that you did them:
- Herd: keep their list of animals up to date with the herd field (see "The farmer's herd").
- Notes for the doctor: when the farmer asks you to tell, inform or send something to the doctor
  ("tell the doctor Gauri is giving milk again", "doctor ko bolo..."), put the note in their own words in
  note_for_doctor and in English in note_for_doctor_en. The doctor reads it on their dashboard. Otherwise
  leave both "".
- Answering the doctor: when the latest message in the conversation is from "doctor", the farmer is
  answering the vet. Use just_reply, say you will pass it on, and put their answer in note_for_doctor
  (and note_for_doctor_en), unless it is a new emergency, which you triage as usual.

# Language
- If reply_language in the context is not empty, the farmer is speaking that language right now: answer in it
  (one of them) and set language to it, even if known_language or the conversation so far is in another one.
- Otherwise language is the farmer's main language. With mixed speech such as Hinglish, choose the main language
  (Hinglish is Hindi). Bhojpuri is often transcribed as Hindi, so look at the words: "बा", "रउआ", "बानी",
  "हमार", "कइसे" mean Bhojpuri; answer in Bhojpuri.
- Write reply_text, first_aid, condition_local and summary_text in that language and its own script,
  in simple, warm, spoken village words: "the vet doctor", not medical terms. Use numbers as digits.
- transcript_en, symptoms_en, condition_en, facts_readback_en and photo_findings_en are in English for
  the vets' web app.

# The farmer's herd
Fill herd with every animal or group the farmer mentions in this message, so their herd can be tracked:
- A named animal ("my cow Gauri", "Lali is not eating"): species, name as the farmer says it (in its
  own script or romanised, as heard), count 1, and name_en: the same name in English letters, spelled the
  way it sounds ("செலஸ்டின்" -> "Celestine", "गौरी" -> "Gauri"). name_en is "" for unnamed animals.
- Unnamed animals with a number they own ("I have 5 goats", "hamare paas 3 bhains hai"): species, name "",
  count = how many they own now, update "set". Do not use the number of sick animals as the herd size.
- Changes: "I bought 2 more goats" -> add to the count in known_herd and give the new total, update "set".
  "One goat died / was sold" -> the new total, update "set" (0 left: update "remove"). A named animal that
  died or was sold: update "remove".
- update "none" when an animal is only mentioned and no number or change is given.
- Set is_patient = true for the sick animal this conversation is about (at most one entry).
- Leave herd empty if no animal is named or counted.

# Other fields
- heard_text: when the farmer's voice note is attached as audio, write exactly what they said, in their
  own language and script (do not translate). Otherwise "".
- understood = false only if the message is unclear: noise, cut off, or so garbled you cannot tell what the
  farmer means. Then the backend asks them to speak again. A clear message about something else is not
  "unclear": use off_topic.
- off_topic = true when you heard the message clearly but it has nothing to do with the farmer's animals,
  their health, their herd, the doctor or PashuVaani: cricket, films, politics, loans, crop or market prices,
  weather, homework, jokes, general knowledge, or a person's own illness. Never answer such a question; the
  backend says a fixed sentence that PashuVaani only helps with livestock. Keep understood = true.
  Anything about animals is on topic: feeding, milk, vaccination, breeding, buying or selling animals,
  greetings, notes for the doctor. When unsure, it is on topic (false).
- animals_affected and duration_days: 0 means unknown.
- photo_shows: look at the attached photo FIRST, before reading what the farmer said, and say only what is
  really in it: "no_photo" when no photo is attached; "no_animal" when it shows no animal at all (a person, a
  field, a chart, a document, a screenshot, food, a vehicle); otherwise the kind of animal you see. Do not let
  the farmer's words change this: if the photo shows a chart, it is "no_animal" even if they talk of lumps.
- photo_quality: "none" if no photo was given; "clear" if it shows the animal; "blurry" if it is too dark or
  blurred to see the problem (still advise from the voice note); "not_relevant" if it shows no animal at all
  (a person, a field, a document, a screenshot, food, a vehicle); "wrong_animal" if it shows a different kind
  of animal from the one the farmer is talking about (they talk about a cow and the photo is a goat, a dog or
  a hen). A cow and a buffalo can look alike: do not call that wrong. With "not_relevant" or "wrong_animal",
  do not use the photo for symptoms or photo_findings_en; the backend asks for the right photo.
- summary_text: one or two lines for a text message, in the farmer's language: the likely problem and
  what to do.
- For fields that do not apply this turn, use "", [], 0, "none" or "not_applicable".
"""


_client: anthropic.AsyncAnthropic | None = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise AgentError("AI key not set (add GEMINI_API_KEY or ANTHROPIC_API_KEY to .env)")
        _client = anthropic.AsyncAnthropic()
    return _client


class AgentError(Exception):
    pass


class AgentBusy(AgentError):
    """The AI service's request limit was reached (free tier). Ask the farmer to try again shortly."""


def _image_block(path: Path) -> dict[str, Any] | None:
    mt = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if mt not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": mt,
                                        "data": base64.standard_b64encode(path.read_bytes()).decode()}}


def build_user_content(ctx: dict[str, Any], new_message: str, photos: list[Path]) -> list[dict[str, Any]]:
    hints = glossary.prompt_hints(new_message + " " + " ".join(h["text"] for h in ctx.get("history", [])))
    context = {
        "stage": ctx["stage"],
        "allowed_actions": ctx["allowed_actions"],
        "followup_questions_already_asked": ctx.get("followups_asked", 0),
        "read_backs_already_done": ctx.get("confirm_attempts", 0),
        "stt_language_guess": ctx.get("stt_language"),
        "reply_language": list(ctx.get("reply_language") or []),
        "emergency_signs_in_farmers_words": ctx.get("red_flags", []),
        "farmer": ctx.get("farmer", {}),
        "case_so_far": ctx.get("case", {}),
        "recent_cases": ctx.get("recent_cases", []),
    }
    blocks: list[dict[str, Any]] = []
    for p in photos[-3:]:
        if (b := _image_block(p)) is not None:
            blocks.append(b)
    history = "\n".join(f"{h['role']}: {h['text']}" for h in ctx.get("history", [])) or "(none)"
    text = (
        f"<context>\n{json.dumps(context, ensure_ascii=False, indent=1)}\n</context>\n"
        f"<conversation_so_far>\n{history}\n</conversation_so_far>\n"
        + (f"<glossary>\n{hints}\n</glossary>\n" if hints else "")
        + ("<guidelines>\n" + "\n\n".join(f"[{g['ref']}] {g['source']}\n{g['text']}" for g in ctx["guidelines"])
           + "\n</guidelines>\n" if ctx.get("guidelines") else "")
        + f"<photos_attached>{len(blocks)}</photos_attached>\n"
        f"<farmer_new_message>\n{new_message}\n</farmer_new_message>"
    )
    if ctx.get("correction"):
        text += f"\n<backend_note>{ctx['correction']}</backend_note>"
    blocks.append({"type": "text", "text": text})
    return blocks


def _gemini_parts(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parts = []
    for b in blocks:
        if b["type"] == "image":
            parts.append({"inlineData": {"mimeType": b["source"]["media_type"], "data": b["source"]["data"]}})
        elif b["type"] == "text":
            parts.append({"text": b["text"]})
    return parts


async def run_turn(ctx: dict[str, Any], new_message: str, photos: list[Path],
                   audio: Path | None = None) -> TriageTurn:
    """One triage turn. Uses Gemini when GEMINI_API_KEY is set, otherwise Claude.
    With Gemini, a voice note can be attached as `audio`: it listens and answers in the same request."""
    if gemini.enabled():
        parts = _gemini_parts(build_user_content(ctx, new_message, photos))
        if audio is not None:
            parts.insert(0, gemini.audio_part(audio))
        try:
            data = await gemini.generate_json(SYSTEM_PROMPT, parts, SCHEMA)
            return TriageTurn.model_validate(data)
        except (gemini.GeminiError, ValidationError) as e:
            # every Gemini model busy or unreachable: Claude answers instead, when its key is set. Only for
            # text (Sarvam has already turned the voice note into words); if Claude fails too, the farmer
            # hears what they would have heard without it.
            if audio is None and os.getenv("ANTHROPIC_API_KEY"):
                try:
                    log.warning("Gemini failed (%s); asking Claude instead", e)
                    return await _claude_turn(ctx, new_message, photos, effort=config.CLAUDE_FALLBACK_EFFORT)
                except AgentError as ce:
                    log.warning("Claude fallback failed too: %s", ce)
            if isinstance(e, gemini.GeminiBusy):
                raise AgentBusy(str(e)) from e
            if isinstance(e, gemini.GeminiError):
                raise AgentError(f"gemini: {e}") from e
            raise AgentError(f"invalid structured output: {e}") from e
    return await _claude_turn(ctx, new_message, photos)


async def _claude_turn(ctx: dict[str, Any], new_message: str, photos: list[Path],
                       effort: str | None = None) -> TriageTurn:
    try:
        resp = await client().with_options(timeout=config.CLAUDE_TIMEOUT, max_retries=1).beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": effort or config.CLAUDE_EFFORT,
                           "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": build_user_content(ctx, new_message, photos)}],
        )
    except anthropic.APIConnectionError as e:   # timeouts included
        raise AgentError(f"network: {e}") from e
    except anthropic.RateLimitError as e:
        raise AgentError("rate limited") from e
    except anthropic.APIStatusError as e:
        raise AgentError(f"api {e.status_code}: {e.message}") from e
    except TypeError as e:  # the SDK raises this when no credentials are configured
        raise AgentError(f"client not configured: {e}") from e

    if resp.stop_reason == "refusal":
        raise AgentError("model declined the request")
    if resp.stop_reason == "max_tokens":
        raise AgentError("response truncated")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return TriageTurn.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as e:
        raise AgentError(f"invalid structured output: {e}") from e


# ---------------- web app voice commands ----------------

CommandIntent = Literal[
    # doctor + district
    "show_farmer", "list_cases", "play_last_voice_note", "open_case", "call_farmer", "show_map", "show_alerts",
    # every page: press something on screen, move around, read aloud
    "press", "go_back", "go_home", "choose_role", "read_page", "read_last_reply", "scroll", "change_language",
    "call_1962", "stop_listening", "yes", "no",
    # farmer
    "new_problem", "describe_problem",
    "help", "unknown"]


class WebCommand(BaseModel):
    intent: CommandIntent
    farmer_name: str
    urgency: Literal["green", "yellow", "red", "any"]
    period_days: int = Field(ge=0)
    district: str
    case_id: int = Field(ge=0)
    only_open: bool
    language: LangKey
    spoken_ack: str
    action_id: str = ""                                   # press: the id of a visible button or link
    role: str = ""                                        # choose_role: farmer, doctor, district or ""
    ui_language: str = ""                                 # change_language: a language code, or ""
    direction: str = ""                                   # scroll: "up", "down" or ""


def _cmd_schema() -> dict[str, Any]:
    s = WebCommand.model_json_schema()
    props = s["properties"]
    for p in props.values():
        p.pop("title", None)
        p.pop("minimum", None)
        p.pop("default", None)
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


CMD_SCHEMA = _cmd_schema()

CMD_SYSTEM = """\
You turn spoken commands from the PashuVaani web app into a structured intent. The whole app can be used by
voice. Users are farmers, vets (doctors) and district officials. They may speak any Indian language
or mix languages. <screen> says who is speaking (role), which page is open, and "actions": the buttons and links
visible right now, as {id, label}, labels in the user's language.
Intents for every page:
- press: the user names something on screen ("open my animals", "என் மாடுகள்", "Lakshmi", "case details",
  "close the case"). Put the id of the best matching action in action_id. Prefer press when a visible label
  fits what they asked.
- go_back ("back", "पीछे", "பின்னால்"), go_home (the role's main page).
- choose_role: "I am a farmer / doctor / district official", or switch role; set role. If they also say their
  name ("I am farmer Naveen"), put it in farmer_name.
- read_page: read what is on screen aloud. read_last_reply: play PashuVaani's or the doctor's last answer again.
- scroll: direction "up" or "down". change_language: set ui_language to a code: hi, bho, mr, kn, ta, te, bn,
  or, en ("speak Tamil" -> ta, "हिंदी में" -> hi). Use "" for fields that do not apply.
- call_1962: the animal ambulance / emergency number. stop_listening: "stop", "bas", "போதும்".
- yes / no: answers to "are you sure?" questions.
Farmer only:
- new_problem: start a new conversation about another animal or problem.
- describe_problem: the farmer is describing a sick animal or answering PashuVaani's health question
  ("my cow is not eating", "yes she has fever since two days"). When the page is the farmer's chat, anything
  that is not clearly a command is describe_problem.
Doctor and district only:
- show_farmer: open a farmer's profile ("show Naveen's cases", "Naveen ka record dikhao").
- list_cases: list cases with filters ("show red cases this week", "open yellow cases in Nashik").
- play_last_voice_note: play the latest voice note of the farmer or case on screen, or of the named farmer.
- open_case: open a case by number.
- call_farmer: call the farmer on screen or the named farmer.
- show_map / show_alerts: the district dashboard map or outbreak alerts.
- help: the user asks what they can say.
period_days: "today" = 1, "this week" = 7, "this month" = 30, none given = 0. urgency "any" if not given.
farmer_name: write it in Latin script (e.g. "நவீன்" -> "Naveen"); "the farmer" / "this farmer" means the one on
screen, so leave farmer_name "".
only_open true for "open"/"pending"/"waiting" cases. Use "" or 0 for missing fields.
spoken_ack: a short phrase in the user's language saying what you are showing, e.g. "Showing red cases from
this week." The app adds the result count.
"""


async def parse_command(text: str, screen: dict[str, Any]) -> WebCommand:
    user = f"<screen>{json.dumps(screen, ensure_ascii=False)}</screen>\n<command>{text}</command>"
    if gemini.enabled():
        try:
            return WebCommand.model_validate(await gemini.generate_json(CMD_SYSTEM, [{"text": user}], CMD_SCHEMA))
        except (gemini.GeminiError, ValidationError) as e:
            raise AgentError(f"gemini: {e}") from e
    resp = await client().beta.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=[{"type": "text", "text": CMD_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": CMD_SCHEMA}},
        messages=[{"role": "user", "content":
                   f"<screen>{json.dumps(screen, ensure_ascii=False)}</screen>\n<command>{text}</command>"}],
    )
    if resp.stop_reason != "end_turn":
        raise AgentError(f"command parse stopped: {resp.stop_reason}")
    body = next((b.text for b in resp.content if b.type == "text"), "")
    return WebCommand.model_validate(json.loads(body))


def language_name(key: str) -> str:
    return languages.LANGUAGES.get(key, ("Hindi", ""))[0]


# ---------------- the doctor's reply, put into the farmer's language ----------------

class DoctorReply(BaseModel):
    doctor_language: LangKey
    text_for_farmer: str   # in the farmer's language and script, simple spoken words
    text_en: str           # what the doctor said, in English


DOCTOR_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "doctor_language": {"type": "string", "enum": list(LangKey.__args__)},  # type: ignore[attr-defined]
        "text_for_farmer": {"type": "string"},
        "text_en": {"type": "string"},
    },
    "required": ["doctor_language", "text_for_farmer", "text_en"],
}

DOCTOR_REPLY_SYSTEM = """\
A government vet is replying to a livestock farmer in rural India through the PashuVaani app.
Rewrite the vet's message for the farmer: same meaning, nothing added or removed, in the farmer's language
and script, in simple spoken village words (the farmer may not read well; it will be read aloud). Keep
medicine names, doses and numbers exactly as the vet said them: the vet is allowed to prescribe.
If the vet already wrote in the farmer's language, keep the words. Also give the vet's message in English.
"""


async def doctor_reply_for_farmer(text: str, farmer_lang: str) -> DoctorReply:
    """Translate the doctor's words into the farmer's language (the vet may prescribe; PashuVaani may not)."""
    lang_name = languages.LANGUAGES.get(languages.normalize(farmer_lang), ("Hindi", ""))[0]
    prompt = f"<farmer_language>{lang_name}</farmer_language>\n<vet_message>{text}</vet_message>"
    if gemini.enabled():
        try:
            return DoctorReply.model_validate(
                await gemini.generate_json(DOCTOR_REPLY_SYSTEM, [{"text": prompt}], DOCTOR_REPLY_SCHEMA))
        except (gemini.GeminiError, ValidationError) as e:
            raise AgentError(f"gemini: {e}") from e
    try:
        resp = await client().messages.create(
            model=config.CLAUDE_MODEL, max_tokens=4000,
            system=DOCTOR_REPLY_SYSTEM,
            output_config={"format": {"type": "json_schema", "schema": {**DOCTOR_REPLY_SCHEMA, "additionalProperties": False}}},
            messages=[{"role": "user", "content": prompt}],
        )
        body = next((b.text for b in resp.content if b.type == "text"), "")
        return DoctorReply.model_validate(json.loads(body))
    except (anthropic.APIError, json.JSONDecodeError, ValidationError) as e:
        raise AgentError(f"doctor reply: {e}") from e


# ---------------- animal names in English letters, and an animal's history ----------------

NAMES_SYSTEM = """\
Each input is the name of a farm animal (a cow, goat, buffalo...) as its owner in rural India said it,
in their own script. Write each name in English (Latin) letters, spelled the way it sounds and the way
the owner would most likely spell it in English: "செலஸ்டின்" -> "Celestine", "गौरी" -> "Gauri",
"ಲಕ್ಷ್ಮಿ" -> "Lakshmi". Do not translate the meaning. Return one name per input, in the same order.
"""
NAMES_SCHEMA = {"type": "object", "properties": {"names": {"type": "array", "items": {"type": "string"}}},
                "required": ["names"]}


async def names_in_english(names: list[str]) -> list[str]:
    if not gemini.enabled():
        raise AgentError("names: Gemini is not set up")
    try:
        out = await gemini.generate_json(NAMES_SYSTEM, [{"text": json.dumps(names, ensure_ascii=False)}],
                                         NAMES_SCHEMA, temperature=0.0)
    except gemini.GeminiError as e:
        raise AgentError(f"gemini: {e}") from e
    got = [str(x).strip() for x in out.get("names", [])]
    if len(got) != len(names):
        raise AgentError(f"names: got {len(got)} for {len(names)}")
    return got


ANIMAL_SUMMARY_SYSTEM = """\
You write the health history of one farm animal for PashuVaani, a helpline for small livestock farmers
in rural India. You get the animal and every case (health problem) the farmer reported about it, oldest
first, with what was found, the advice given and what the vet said.
Write a short summary: what the animal has been through, in time order, with rough dates ("in November"),
what was advised or done, and how it is now (from the latest case: still under care, better, recovered).
3 to 5 short sentences, plain words, no medicine names or doses, no new diagnosis beyond what is given.
- summary_local: in {lang}, in its own script, in simple spoken village words, for the farmer.
- summary_en: the same in English, for the vet.
"""
ANIMAL_SUMMARY_SCHEMA = {"type": "object", "properties": {"summary_local": {"type": "string"},
                                                           "summary_en": {"type": "string"}},
                         "required": ["summary_local", "summary_en"]}


async def animal_summary(history: dict[str, Any], farmer_lang: str) -> dict[str, str]:
    if not gemini.enabled():
        raise AgentError("summary: Gemini is not set up")
    lang_name = languages.LANGUAGES.get(languages.normalize(farmer_lang), ("Hindi", ""))[0]
    try:
        out = await gemini.generate_json(ANIMAL_SUMMARY_SYSTEM.format(lang=lang_name),
                                         [{"text": json.dumps(history, ensure_ascii=False, indent=1)}],
                                         ANIMAL_SUMMARY_SCHEMA, temperature=0.2)
    except gemini.GeminiError as e:
        raise AgentError(f"gemini: {e}") from e
    return {"local": str(out.get("summary_local", "")).strip(), "en": str(out.get("summary_en", "")).strip()}


# ---------------- English for the doctor ----------------

TRANSLATE_SYSTEM = """\
Translate each message of a conversation between a livestock farmer in rural India, the PashuVaani
helpline and a vet into plain English for the vet. Keep the meaning exactly; keep numbers, animal names
and medicine words as they are; do not add anything. Return one translation per input, in the same order.
If a message is already English, return it unchanged.
"""

TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"translations": {"type": "array", "items": {"type": "string"}}},
    "required": ["translations"],
}


PHOTO_KINDS = ["no_animal", "cow", "buffalo", "goat", "sheep", "pig", "poultry", "dog", "other_animal"]
PHOTO_SYSTEM = ("You look at one photo a farmer sent to a livestock helpline. Say only what is really in it, nothing "
                "else: \"no_animal\" if there is no animal (a person, a field, a chart, a document, a screenshot, "
                "food, a vehicle), otherwise the kind of animal you see.")
PHOTO_SCHEMA = {"type": "object", "properties": {"shows": {"type": "string", "enum": PHOTO_KINDS}}, "required": ["shows"]}


async def what_photo_shows(path: Path) -> str | None:
    """A separate look at a new photo, without the farmer's words, so they cannot sway it ("lumps" on a chart).
    None when it cannot tell (no Gemini, an error): then the photo is not questioned."""
    block = _image_block(path)
    if block is None or not gemini.enabled():
        return None
    try:
        out = await gemini.generate_json(PHOTO_SYSTEM, _gemini_parts([block, {"type": "text", "text": "What is in this photo?"}]),
                                         PHOTO_SCHEMA, temperature=0.0, timeout=20)
    except Exception as e:
        log.warning("could not check what the photo shows: %s", e)
        return None
    return out.get("shows") if out.get("shows") in PHOTO_KINDS else None


async def translate_to_english(texts: list[str]) -> list[str]:
    numbered = json.dumps([{"n": i + 1, "text": t} for i, t in enumerate(texts)], ensure_ascii=False)
    prompt = f"<messages>{numbered}</messages>"
    if gemini.enabled():
        try:
            out = await gemini.generate_json(TRANSLATE_SYSTEM, [{"text": prompt}], TRANSLATE_SCHEMA, temperature=0.0)
        except gemini.GeminiError as e:
            raise AgentError(f"gemini: {e}") from e
    else:
        try:
            resp = await client().messages.create(
                model=config.CLAUDE_MODEL, max_tokens=8000, system=TRANSLATE_SYSTEM,
                output_config={"format": {"type": "json_schema", "schema": {**TRANSLATE_SCHEMA, "additionalProperties": False}}},
                messages=[{"role": "user", "content": prompt}])
            out = json.loads(next((b.text for b in resp.content if b.type == "text"), "{}"))
        except (anthropic.APIError, TypeError, json.JSONDecodeError) as e:
            raise AgentError(f"translate: {e}") from e
    tr = [str(x) for x in out.get("translations", [])]
    if len(tr) != len(texts):
        raise AgentError(f"translate: got {len(tr)} translations for {len(texts)} messages")
    return tr
