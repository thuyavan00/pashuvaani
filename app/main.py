"""PashuVaani server: Telegram bot (polling or webhook), follow-up scheduler, web app and API."""

from __future__ import annotations

import asyncio
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, conversation, db, seed
from .channel import InboundMessage, RecordingChannel, TelegramChannel, normalize_update
from .webapi import media_router, router as api_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pashuvaani")

telegram = TelegramChannel()
WEB_DIR = config.BASE_DIR / "web"


async def handle_update(update: dict) -> None:
    msg = normalize_update(update)
    if msg:
        await conversation.handle(msg, telegram)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    if seed.seed():
        log.info("seeded demo data")
    tasks = []
    if telegram.enabled:
        if config.TELEGRAM_MODE == "webhook":
            if not config.PUBLIC_BASE_URL:
                raise RuntimeError("TELEGRAM_MODE=webhook needs PUBLIC_BASE_URL")
            await telegram.set_webhook()
            log.info("Telegram webhook set to %s/telegram/webhook", config.PUBLIC_BASE_URL)
        else:
            tasks.append(asyncio.create_task(telegram.poll_forever(handle_update)))
        tasks.append(asyncio.create_task(conversation.followup_loop(telegram)))
    else:
        log.warning("TELEGRAM_BOT_TOKEN not set: bot disabled (web app and /dev/simulate still work)")
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="PashuVaani", lifespan=lifespan)
app.include_router(api_router)
app.include_router(media_router)


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request,
                           x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if config.TELEGRAM_WEBHOOK_SECRET and not hmac.compare_digest(
            x_telegram_bot_api_secret_token or "", config.TELEGRAM_WEBHOOK_SECRET):
        raise HTTPException(403)
    update = await request.json()
    # Reply 200 immediately; STT + LLM + TTS take several seconds and Telegram would retry.
    asyncio.create_task(handle_update(update))
    return {"ok": True}


@app.get("/healthz")
def healthz():
    return {"ok": True, "telegram": telegram.enabled, "mode": config.TELEGRAM_MODE}


# ---------------------------------------------------------------- dev simulator

sim_channel = RecordingChannel()


@app.post("/dev/simulate")
async def simulate(chat: str = Form("demo"), text: str = Form(""), name: str = Form("Demo Farmer"),
                   lat: float | None = Form(None), lon: float | None = Form(None),
                   audio: UploadFile | None = File(None), photo: UploadFile | None = File(None)):
    """Talk to the agent without Telegram: send text (as if transcribed), a voice file, a photo or a location.
    Returns what PashuVaani would have sent back."""
    if not config.DEV_MODE:
        raise HTTPException(404)
    cid = f"sim:{chat}"
    sim_channel.sent.clear()

    async def save(up: UploadFile, sub: str) -> Path:
        p = config.MEDIA_DIR / sub / f"{uuid.uuid4().hex}{Path(up.filename or '').suffix or '.bin'}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(await up.read())
        return p

    base = dict(channel_id=cid, sender_name=name)
    msgs: list[InboundMessage] = []
    if lat is not None and lon is not None:
        msgs.append(InboundMessage(ext_id=f"{cid}:{uuid.uuid4().hex}", kind="location", lat=lat, lon=lon, **base))
    if photo is not None:
        msgs.append(InboundMessage(ext_id=f"{cid}:{uuid.uuid4().hex}", kind="image",
                                   media_path=await save(photo, "photos"), **base))
    if audio is not None:
        msgs.append(InboundMessage(ext_id=f"{cid}:{uuid.uuid4().hex}", kind="audio",
                                   media_path=await save(audio, "voice"), **base))
    elif text:
        msgs.append(InboundMessage(ext_id=f"{cid}:{uuid.uuid4().hex}", kind="text", text=text, **base))
    for m in msgs:
        await conversation.handle(m, sim_channel)
    conv = db.get_conversation(cid)
    return {"sent": list(sim_channel.sent), "conversation": conv}


@app.post("/dev/run-followups")
async def run_followups():
    if not config.DEV_MODE:
        raise HTTPException(404)
    sim_channel.sent.clear()
    db.execute("UPDATE cases SET followup_due=? WHERE followup_sent_at IS NULL AND followup_due IS NOT NULL"
               " AND farmer_id IN (SELECT id FROM farmers WHERE channel_id LIKE 'sim:%')", (db.now() - 1,))
    n = await conversation.send_due_followups(sim_channel, prefix="sim:")
    return {"sent_count": n, "sent": list(sim_channel.sent)}


# ---------------------------------------------------------------- web app

app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/")
@app.get("/{spa_path:path}", include_in_schema=False)
def index(spa_path: str = ""):
    return FileResponse(WEB_DIR / "index.html")
