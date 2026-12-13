"""PashuVaani server: the app (farmers talk to it by voice), the Telegram / WhatsApp chat channels,
the 2-day check-in scheduler, and the API."""

from __future__ import annotations

import asyncio
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config, conversation, db, doctors, guidelines, messaging, officials, qr, seed, speech
from .channel import AppChannel, InboundMessage
from .webapi import _messages, media_router, router as api_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pashuvaani")
# httpx logs each request URL at INFO; Telegram URLs carry the bot token, so keep those lines out of the log
logging.getLogger("httpx").setLevel(logging.WARNING)

WEB_DIR = config.BASE_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    guidelines.warm_up()   # build or load the guideline search index in the background
    if seed.seed():
        log.info("created the farmers and the doctor")
        if config.DEMO_ON_FIRST_START:
            from . import demo
            demo.load()
    # Check-ins ("how is your animal now?") are saved to the farmer's log; the app shows and plays them.
    # check-ins go to the farmer's own chat app (an app farmer linked to Telegram gets them there)
    tasks = [asyncio.create_task(conversation.followup_loop(messaging.router))]
    # Farmers who find the app too technical just talk in a chat app (scan the QR code on the welcome page)
    tg = messaging.telegram
    if tg.enabled:
        if config.TELEGRAM_MODE == "webhook" and config.PUBLIC_BASE_URL:
            try:
                await tg.set_webhook()
                log.info("Telegram webhook set to %s/telegram/webhook", config.PUBLIC_BASE_URL)
            except Exception as e:
                log.warning("could not set the Telegram webhook: %s", e)
        else:
            tasks.append(asyncio.create_task(tg.poll_forever()))
        tasks.append(asyncio.create_task(conversation.followup_loop(messaging.router, prefix="tg:")))
        # cases offered to doctors on Telegram: after 5 minutes with no "Accept", the farmer is told what to do
        tasks.append(asyncio.create_task(doctors.offer_loop()))
    else:
        log.info("Telegram is off (set TELEGRAM_BOT_TOKEN to let farmers talk to the bot)")
    if messaging.whatsapp.enabled:
        tasks.append(asyncio.create_task(conversation.followup_loop(messaging.router, prefix="wa:")))
    yield
    for t in tasks:
        t.cancel()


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
    return {"ok": True, "telegram": messaging.telegram.enabled, "whatsapp": messaging.whatsapp.enabled}


# ---------------------------------------------------------------- chat apps: Telegram (testing), WhatsApp (production)

async def _chat_links() -> dict:
    out = {"telegram": None, "whatsapp": None}
    if messaging.telegram.enabled:
        try:
            me = await messaging.telegram.me()
            out["telegram"] = {"name": me.get("first_name"), "username": me.get("username"),
                               "link": f"https://t.me/{me.get('username')}"}
        except Exception as e:
            log.warning("could not read the Telegram bot profile: %s", e)
    if messaging.whatsapp.enabled and config.WHATSAPP_NUMBER:
        num = "".join(ch for ch in config.WHATSAPP_NUMBER if ch.isdigit())
        out["whatsapp"] = {"number": f"+{num}", "link": f"https://wa.me/{num}?text=Namaste"}
    return out


@app.get("/api/farmers/{farmer_id}/telegram")
async def farmer_telegram(farmer_id: int):
    """The farmer's own Telegram link (opens the bot already linked to this profile) and whether it is linked."""
    from . import telegram
    farmer = db.one("SELECT * FROM farmers WHERE id=?", (farmer_id,))
    if not farmer:
        raise HTTPException(404)
    if not messaging.telegram.enabled:
        return {"enabled": False}
    try:
        me = await messaging.telegram.me()
    except Exception as e:
        log.warning("could not read the Telegram bot profile: %s", e)
        return {"enabled": False}
    linked = db.one("SELECT created_at FROM chat_links WHERE farmer_channel=?", (farmer["channel_id"],))
    return {"enabled": True, "username": me.get("username"),
            "link": f"https://t.me/{me.get('username')}?start=p{telegram.link_code(farmer_id)}",
            "linked": bool(linked), "linked_at": linked["created_at"] if linked else None}


@app.get("/api/farmers/{farmer_id}/telegram/qr.svg")
async def farmer_telegram_qr(farmer_id: int):
    info = await farmer_telegram(farmer_id)
    if not info.get("enabled"):
        raise HTTPException(404, "Telegram is not set up")
    return Response(qr.svg(info["link"]), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.get("/api/doctors/{vet_id}/telegram")
async def doctor_telegram(vet_id: int):
    """The doctor's own Telegram link: scanning it makes that chat the doctor's, where new cases arrive."""
    vet = db.one("SELECT * FROM vet_hospitals WHERE id=?", (vet_id,))
    if not vet:
        raise HTTPException(404)
    if not messaging.telegram.enabled:
        return {"enabled": False}
    try:
        me = await messaging.telegram.me()
    except Exception as e:
        log.warning("could not read the Telegram bot profile: %s", e)
        return {"enabled": False}
    return {"enabled": True, "username": me.get("username"),
            "link": f"https://t.me/{me.get('username')}?start=d{doctors.link_code(vet_id)}",
            "linked": bool(vet.get("tg_chat")), "offer_minutes": max(1, config.OFFER_TIMEOUT_SECONDS // 60),
            "linked_doctors": [doctors.doctor_name(d) for d in doctors.linked_doctors()]}


@app.get("/api/doctors/{vet_id}/telegram/qr.svg")
async def doctor_telegram_qr(vet_id: int):
    info = await doctor_telegram(vet_id)
    if not info.get("enabled"):
        raise HTTPException(404, "Telegram is not set up")
    return Response(qr.svg(info["link"]), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.get("/api/officials/telegram")
async def official_telegram():
    """The district officer's Telegram link: scanning it makes that chat get every emergency at once."""
    o = officials.default_official()
    if not messaging.telegram.enabled:
        return {"enabled": False, "name": o["name"]}
    try:
        me = await messaging.telegram.me()
    except Exception as e:
        log.warning("could not read the Telegram bot profile: %s", e)
        return {"enabled": False, "name": o["name"]}
    return {"enabled": True, "username": me.get("username"), "name": o["name"],
            "link": f"https://t.me/{me.get('username')}?start=o{officials.link_code(o['id'])}",
            "linked": bool(o.get("tg_chat")), "linked_officials": [x["name"] for x in officials.linked()]}


@app.get("/api/officials/telegram/qr.svg")
async def official_telegram_qr():
    info = await official_telegram()
    if not info.get("enabled"):
        raise HTTPException(404, "Telegram is not set up")
    return Response(qr.svg(info["link"]), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.get("/api/chat-apps")
async def chat_apps():
    """The chat apps a farmer can use instead of the app, with the link their QR code opens."""
    return await _chat_links()


@app.get("/api/chat-apps/{which}/qr.svg")
async def chat_app_qr(which: str):
    link = (await _chat_links()).get(which)
    if not link:
        raise HTTPException(404, f"{which} is not set up")
    return Response(qr.svg(link["link"]), media_type="image/svg+xml", headers={"Cache-Control": "max-age=300"})


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if not messaging.telegram.enabled:
        raise HTTPException(404)
    if config.TELEGRAM_WEBHOOK_SECRET and not hmac.compare_digest(
            x_telegram_bot_api_secret_token or "", config.TELEGRAM_WEBHOOK_SECRET):
        raise HTTPException(403)
    update = await request.json()
    task = asyncio.create_task(messaging.telegram.handle_update(update))   # answer Telegram at once
    _background.add(task)
    task.add_done_callback(_background.discard)
    return {"ok": True}


@app.get("/whatsapp/webhook")
def whatsapp_verify(request: Request):
    """Meta's one-time check when the webhook is set up: echo the challenge if the verify token matches."""
    q = request.query_params
    if (config.WHATSAPP_VERIFY_TOKEN and q.get("hub.mode") == "subscribe"
            and hmac.compare_digest(q.get("hub.verify_token", ""), config.WHATSAPP_VERIFY_TOKEN)):
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@app.post("/whatsapp/webhook")
async def whatsapp_webhook(request: Request, x_hub_signature_256: str | None = Header(default=None)):
    from . import whatsapp
    if not messaging.whatsapp.enabled:
        raise HTTPException(404)
    body = await request.body()
    if not whatsapp.verify_signature(body, x_hub_signature_256):
        raise HTTPException(403)
    import json
    task = asyncio.create_task(messaging.whatsapp.handle_payload(json.loads(body or b"{}")))
    _background.add(task)
    task.add_done_callback(_background.discard)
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


@app.post("/api/cases/{case_id}/reply")
async def doctor_reply(case_id: int, text: str = Form(""), audio: UploadFile | None = File(None)):
    """The doctor answers the farmer on a case, by voice note or text. The farmer sees it in their chat
    from "Dr. ...": the doctor's own voice, plus the words in the farmer's language, also spoken."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(404)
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
    # the spoken version is made after Send returns, so the doctor is not kept waiting
    out = await doctors.send_reply(case_id, said, media_path, wait_for_voice=False)
    return {"message": _messages("id=?", (out["message_id"],))[0]}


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
# the official guideline PDFs, so a doctor can open a cited page (/guidelines/<file>.pdf#page=34)
app.mount("/guidelines", StaticFiles(directory=config.BASE_DIR / "guidelines"), name="guidelines")


@app.get("/")
@app.get("/{spa_path:path}", include_in_schema=False)
def index(spa_path: str = ""):
    return FileResponse(WEB_DIR / "index.html")
