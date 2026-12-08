"""PashuVaani server: the app (farmers talk to it by voice), the 2-day check-in scheduler, and the API."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import agent, config, conversation, db, seed, speech
from .channel import AppChannel, InboundMessage
from .webapi import _messages, media_router, router as api_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pashuvaani")

WEB_DIR = config.BASE_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    if seed.seed():
        log.info("created the farmers and the doctor")
        if config.DEMO_ON_FIRST_START:
            from . import demo
            demo.load()
    # Check-ins ("how is your animal now?") are saved to the farmer's log; the app shows and plays them.
    task = asyncio.create_task(conversation.followup_loop(AppChannel()))
    yield
    task.cancel()


app = FastAPI(title="PashuVaani", lifespan=lifespan)


@app.middleware("http")
async def visitor_keys(request, call_next):
    """On a public demo, a visitor may bring their own API keys (typed into the app, kept in their browser).
    They are used for this request only: never stored, never logged."""
    g = config.request_gemini_key.set(request.headers.get("x-gemini-key", "").strip()[:200])
    s = config.request_sarvam_key.set(request.headers.get("x-sarvam-key", "").strip()[:200])
    try:
        return await call_next(request)
    finally:
        config.request_gemini_key.reset(g)
        config.request_sarvam_key.reset(s)
app.include_router(api_router)
app.include_router(media_router)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------------------------------------------------------------- farmers talk to the app

async def _save(up: UploadFile, sub: str) -> Path:
    p = config.MEDIA_DIR / sub / f"{uuid.uuid4().hex}{Path(up.filename or '').suffix or '.bin'}"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(await up.read())
    return p


@app.post("/api/farmers/{farmer_id}/talk")
async def farmer_talk(farmer_id: int, text: str = Form(""), transcript: str = Form(""),
                      lat: float | None = Form(None), lon: float | None = Form(None),
                      audio: UploadFile | None = File(None), photo: UploadFile | None = File(None)):
    """A voice note (or typed text, a photo, or the farmer's location) goes through the triage flow:
    follow-up questions, a read-back, then advice. Everything is saved in the farmer's message log.
    `transcript` is what the phone's own speech recognition heard; it is used if server STT is unavailable."""
    farmer = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not farmer:
        raise HTTPException(404)
    cid = farmer["channel_id"]
    ch = AppChannel()
    before = db.one("SELECT COALESCE(MAX(id), 0) AS n FROM messages WHERE farmer_id=?", (farmer_id,))["n"]
    base = dict(channel_id=cid, sender_name=farmer.get("name"))
    new_id = lambda: f"app:{uuid.uuid4().hex}"  # noqa: E731

    msgs: list[InboundMessage] = []
    if lat is not None and lon is not None:
        msgs.append(InboundMessage(ext_id=new_id(), kind="location", lat=lat, lon=lon, **base))
    if photo is not None:
        msgs.append(InboundMessage(ext_id=new_id(), kind="image", media_path=await _save(photo, "photos"),
                                   text=text.strip() or None, **base))
    elif audio is not None:
        msgs.append(InboundMessage(ext_id=new_id(), kind="audio", media_path=await _save(audio, "voice"),
                                   text=transcript.strip() or None, **base))
    elif text.strip():
        msgs.append(InboundMessage(ext_id=new_id(), kind="text", text=text.strip(), **base))
    if not msgs:
        raise HTTPException(400, "send a voice note, text, photo or location")
    for m in msgs:
        await conversation.handle(m, ch)
    return {"new_messages": _messages("farmer_id=? AND id>?", (farmer_id, before)),
            "conversation": db.get_conversation(cid)}


_background: set[asyncio.Task] = set()


async def _voice_doctor_reply(message_id: int, text: str, lang: str) -> None:
    try:
        tts = await speech.synthesize(text, lang)
        if tts:
            db.execute("UPDATE messages SET tts_path=? WHERE id=?", (str(tts), message_id))
    except Exception:   # the farmer still has the words and the doctor's own voice
        log.exception("could not voice the doctor's reply %s", message_id)


@app.post("/api/cases/{case_id}/reply")
async def doctor_reply(case_id: int, text: str = Form(""), audio: UploadFile | None = File(None)):
    """The doctor answers the farmer on a case, by voice note or text. The farmer sees it in their chat
    from "Dr. ...": the doctor's own voice, plus the words in the farmer's language, also spoken."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(404)
    farmer = db.one("SELECT * FROM farmers WHERE id=?", (case["farmer_id"],))
    media_path = None
    said = text.strip()
    if audio is not None:
        media_path = await _save(audio, "doctor")
        if not said:   # the doctor usually checks the words in the box first; only transcribe when no text came
            try:
                tr = await speech.transcribe(media_path)
                said = tr.text.strip()
            except speech.STTError as e:
                log.warning("could not transcribe the doctor's voice note: %s", e)
    if not said and media_path is None:
        raise HTTPException(400, "send a voice note or text")

    farmer_lang = farmer.get("language") or case.get("language") or "hi"
    for_farmer, said_en, tts = said, said, None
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
    if for_farmer:   # the spoken version is made after Send returns, so the doctor is not kept waiting
        task = asyncio.create_task(_voice_doctor_reply(mid, for_farmer, farmer_lang))
        _background.add(task)
        task.add_done_callback(_background.discard)
    db.update_case(case_id, needs_human=0)   # the doctor has been in touch
    # let the farmer answer right away in that conversation, unless they are busy in another one
    conv = db.get_conversation(farmer["channel_id"])
    if conv and conv.get("case_id") == case_id:   # the farmer is mid-conversation on this case: tell PashuVaani
        conv["history"].append({"role": "doctor", "text": said_en or for_farmer or "(voice note)"})
        db.save_conversation(conv)
    elif not conv:
        db.save_conversation({"channel_id": farmer["channel_id"], "case_id": case_id, "stage": "followup",
                              "followups_asked": 0, "confirm_attempts": 0, "photo_paths": [],
                              "history": [{"role": "doctor", "text": said_en or for_farmer or "(voice note)"}]})
    return {"message": _messages("id=?", (mid,))[0]}


@app.post("/api/farmers/{farmer_id}/new-conversation")
def new_conversation(farmer_id: int):
    """The farmer taps "New conversation": the next message starts a fresh case. The unfinished case
    stays visible to the doctor with whatever was said so far."""
    farmer = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not farmer:
        raise HTTPException(404)
    db.clear_conversation(farmer["channel_id"])
    return {"ok": True}


@app.post("/dev/run-followups")
async def run_followups():
    """Dev only: send every pending 2-day check-in now."""
    if not config.DEV_MODE:
        raise HTTPException(404)
    db.execute("UPDATE cases SET followup_due=? WHERE followup_sent_at IS NULL AND followup_due IS NOT NULL",
               (db.now() - 1,))
    return {"sent_count": await conversation.send_due_followups(AppChannel())}


# ---------------------------------------------------------------- web app

app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/")
@app.get("/{spa_path:path}", include_in_schema=False)
def index(spa_path: str = ""):
    return FileResponse(WEB_DIR / "index.html")
