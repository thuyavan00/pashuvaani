"""Telegram: a farmer scans a QR code, taps Start, and talks to PashuVaani by voice notes in the chat.

Used for testing because it is free; WhatsApp (app/whatsapp.py) is the same thing for production.
Each Telegram chat is one farmer ("tg:<chat id>"). Their voice notes, photos and location go through the
very same triage flow as the app (conversation.handle), and they show up in the doctor's dashboard.

- Voice notes arrive as OGG/Opus and the replies go back as OGG/Opus voice notes, plus the words as text.
- Long polling (the default) needs no public URL, so it works on a laptop; set TELEGRAM_MODE=webhook
  and PUBLIC_BASE_URL on a server.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from pathlib import Path
from typing import Any

import httpx

from . import config, conversation, db, doctors, languages, officials
from .channel import InboundMessage

log = logging.getLogger(__name__)

API = "https://api.telegram.org"
PREFIX = "tg:"
ALLOWED_UPDATES = ["message", "edited_message", "callback_query"]
# Telegram's language code of the phone -> the language PashuVaani greets in before the farmer has spoken
_LANG_HINT = {"hi": "hi", "mr": "mr", "kn": "kn", "ta": "ta", "te": "te", "bn": "bn", "or": "or", "en": "en"}


def chat_id_of(channel_id: str) -> str:
    """The Telegram chat for a farmer: their own "tg:" id, or the chat linked to their app profile."""
    if not channel_id.startswith(PREFIX):
        row = db.one("SELECT chat_channel FROM chat_links WHERE farmer_channel=? ORDER BY created_at DESC LIMIT 1",
                     (channel_id,))
        if not row:
            raise RuntimeError(f"{channel_id} has no Telegram chat")
        channel_id = row["chat_channel"]
    return channel_id.split(":", 1)[1]


def farmer_channel(chat_channel: str) -> str:
    """The profile this chat belongs to (a chat opened from a farmer's own QR code), else the chat itself."""
    row = db.one("SELECT farmer_channel FROM chat_links WHERE chat_channel=?", (chat_channel,))
    return row["farmer_channel"] if row else chat_channel


def link_code(farmer_id: int) -> str:
    """The secret in a farmer's own QR code (t.me/<bot>?start=p<code>): scanning it links that Telegram chat
    to their profile, so the app and Telegram are one conversation."""
    f = db.one("SELECT link_code FROM farmers WHERE id=?", (farmer_id,))
    if f and f.get("link_code"):
        return f["link_code"]
    code = uuid.uuid4().hex[:12]
    db.execute("UPDATE farmers SET link_code=? WHERE id=?", (code, farmer_id))
    return code


LANG_CHOICES = [("ta", "தமிழ்"), ("hi", "हिन्दी")]


# buttons on a doctor's or an official's cards: accept, pass, read the chat, hear the farmer, "I am calling"
STAFF_BUTTONS = ("acc:", "pass:", "chat:", "hear:", "call:", "close:", "sw:", "fu:", "fuat:")


def parse(update: dict[str, Any]) -> dict[str, Any] | None:
    """Turn a Telegram update into {kind, channel_id, ext_id, name, file_id?, text?, lat?, lon?, phone?, lang?}.
    Only one-to-one chats count: one chat is one farmer."""
    cb = update.get("callback_query")
    if cb:   # the farmer tapped a button: a language, or "Show as text" under a voice reply
        chat = (cb.get("message") or {}).get("chat") or {}
        data = str(cb.get("data", ""))
        kind = ("set_lang" if data.startswith("lang:") else
                "which_case" if data.startswith("which:") else   # the farmer: "same animal" or "new animal"
                "past_case" if data.startswith("past:") else     # the farmer: "<animal>'s last case" or "new problem"
                "doctor_cb" if data.startswith(STAFF_BUTTONS) else "show_text")
        return {"kind": kind, "channel_id": f"{PREFIX}{chat.get('id')}", "callback_id": cb.get("id"),
                "data": cb.get("data", ""), "reply_to": (cb.get("message") or {}).get("message_id"),
                "ext_id": f"{PREFIX}cb:{cb.get('id')}", "name": None, "lang": None, "text": None}
    msg = update.get("message") or update.get("edited_message")
    if not msg or msg.get("chat", {}).get("type") != "private":
        return None
    chat, frm = msg["chat"], msg.get("from") or {}
    out: dict[str, Any] = {
        "channel_id": f"{PREFIX}{chat['id']}",
        "ext_id": f"{PREFIX}{chat['id']}:{msg['message_id']}",
        "name": " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x) or None,
        "lang": _LANG_HINT.get(str(frm.get("language_code", ""))[:2]),
        "text": msg.get("caption"),
    }
    # a doctor answering with Telegram's Reply: the case number in the message they replied to picks the case
    replied = msg.get("reply_to_message") or {}
    m = re.search(r"#(\d+)", replied.get("text") or replied.get("caption") or "")
    if m:
        out["reply_case"] = int(m.group(1))
    if "voice" in msg or "audio" in msg:
        out.update(kind="audio", file_id=(msg.get("voice") or msg["audio"])["file_id"])
    elif "photo" in msg:
        out.update(kind="image", file_id=max(msg["photo"], key=lambda p: p.get("width", 0))["file_id"])
    elif str((msg.get("document") or {}).get("mime_type", "")).startswith("image/"):
        out.update(kind="image", file_id=msg["document"]["file_id"])
    elif "location" in msg:
        out.update(kind="location", lat=msg["location"]["latitude"], lon=msg["location"]["longitude"])
    elif "contact" in msg:
        # only the farmer's own number (the share-my-number button), never a forwarded contact card
        own = msg["contact"].get("user_id") == frm.get("id")
        out.update(kind="contact" if own else "unsupported", phone=msg["contact"].get("phone_number"))
    elif "text" in msg:
        cmd = msg["text"].strip().lower()
        if cmd.startswith("/start"):
            # /start p<code> from a farmer's own QR code, /start d<code> from a doctor's
            arg = msg["text"].strip().split(maxsplit=1)[1:]
            out.update(kind="start", text=None,
                       start_code=arg[0][1:] if arg and arg[0].startswith("p") else None,
                       doctor_code=arg[0][1:] if arg and arg[0].startswith("d") else None,
                       official_code=arg[0][1:] if arg and arg[0].startswith("o") else None)
        elif cmd.startswith("/text"):
            out.update(kind="last_text", text=None)   # "send me the last answer in writing"
        else:
            out.update(kind="text", text=msg["text"])
    else:
        out.update(kind="unsupported")   # stickers, video, etc.
    return out


class TelegramChannel:
    name = "telegram"

    def __init__(self, token: str | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.token = token if token is not None else config.TELEGRAM_BOT_TOKEN
        self._client = client or httpx.AsyncClient(timeout=60)
        self._me: dict[str, Any] | None = None
        self._last_voice: dict[str, int] = {}   # chat -> the voice reply just sent, waiting for its words
        self._no_button: set[str] = set()

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    def _url(self, method: str) -> str:
        return f"{API}/bot{self.token}/{method}"

    async def _call(self, method: str, **kwargs: Any) -> Any:
        r = await self._client.post(self._url(method), **kwargs)
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400 or not body.get("ok"):
            # never log the URL: it holds the bot token
            raise RuntimeError(f"telegram {method} failed: {r.status_code} {str(body.get('description', ''))[:200]}")
        return body["result"]

    async def me(self) -> dict[str, Any]:
        """The bot's own profile (its @username makes the t.me link and the QR code)."""
        if self._me is None:
            self._me = await self._call("getMe")
        return self._me

    def keyboard(self, lang: str, need_phone: bool) -> dict[str, Any]:
        labels = languages.button_labels(lang)
        row = [{"text": labels["location"], "request_location": True}]
        if need_phone:
            row.insert(0, {"text": labels["phone"], "request_contact": True})
        return {"keyboard": [row], "resize_keyboard": True, "is_persistent": True}

    async def send_text(self, channel_id: str, text: str, reply_markup: dict | None = None) -> None:
        """Farmers get PashuVaani's answers by voice. When a voice reply was just sent, its words are not
        sent as a second message: they are kept, and a "Show as text" button goes under the voice note (for
        showing the advice at the vet clinic, or reading it later). With no voice (no TTS), the text is sent."""
        voice_id = self._last_voice.pop(channel_id, None)
        if voice_id is not None and reply_markup is None and channel_id not in self._no_button:
            key = uuid.uuid4().hex[:16]
            db.execute("INSERT INTO chat_texts(key, channel_id, text, created_at) VALUES(?,?,?,?)",
                       (key, channel_id, text, db.now()))
            lang = (db.one("SELECT language FROM farmers WHERE channel_id=?", (channel_id,)) or {}).get("language") or "hi"
            try:
                await self._call("editMessageReplyMarkup", json={
                    "chat_id": chat_id_of(channel_id), "message_id": voice_id,
                    "reply_markup": {"inline_keyboard": [[{"text": languages.button_labels(lang)["as_text"],
                                                           "callback_data": f"t:{key}"}]]}})
                return
            except Exception as e:   # the button could not be added: send the words instead
                log.warning("%s", e)
        payload: dict[str, Any] = {"chat_id": chat_id_of(channel_id), "text": text[:4000]}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await self._call("sendMessage", json=payload)

    async def send_voice(self, channel_id: str, ogg: Path, caption: str | None = None,
                         reply_markup: dict | None = None) -> None:
        import json
        data = {"chat_id": chat_id_of(channel_id)}
        if caption:
            data["caption"] = caption[:1000]
        if reply_markup:
            data["reply_markup"] = json.dumps(reply_markup)
        with ogg.open("rb") as fh:
            sent = await self._call("sendVoice", data=data,
                                    files={"voice": (ogg.name, fh, "audio/ogg")})
        if isinstance(sent, dict) and sent.get("message_id"):
            self._last_voice[channel_id] = sent["message_id"]

    async def show_text(self, p: dict[str, Any]) -> None:
        """The farmer tapped "Show as text" (or sent /text): send the words of that voice reply."""
        if p["kind"] == "show_text":
            try:
                await self._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
            except Exception:
                pass
            row = db.one("SELECT text FROM chat_texts WHERE key=? AND channel_id IN (?, ?)",
                         (p["data"].removeprefix("t:"), p["channel_id"], farmer_channel(p["channel_id"])))
        else:
            row = db.one("SELECT text FROM chat_texts WHERE channel_id IN (?, ?) ORDER BY created_at DESC LIMIT 1",
                         (p["channel_id"], farmer_channel(p["channel_id"])))
        if not row:
            return
        payload: dict[str, Any] = {"chat_id": chat_id_of(p["channel_id"]), "text": row["text"][:4000]}
        if p.get("reply_to"):
            payload["reply_parameters"] = {"message_id": p["reply_to"], "allow_sending_without_reply": True}
        await self._call("sendMessage", json=payload)

    async def typing(self, channel_id: str, action: str = "record_voice") -> None:
        """Shows "recording a voice message..." while PashuVaani thinks: the farmer knows it is coming."""
        try:
            await self._call("sendChatAction", json={"chat_id": chat_id_of(channel_id), "action": action})
        except Exception:   # only a nicety
            pass

    async def download(self, file_id: str, subdir: str, suffix: str) -> Path:
        info = await self._call("getFile", json={"file_id": file_id})
        r = await self._client.get(f"{API}/file/bot{self.token}/{info['file_path']}")
        r.raise_for_status()
        ext = Path(info["file_path"]).suffix.lower()
        ext = ".ogg" if ext in (".oga", ".opus", "") and subdir == "voice" else (ext or suffix)
        out = config.MEDIA_DIR / subdir / f"{uuid.uuid4().hex}{ext}"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.content)
        return out

    # ------------------------------------------------------------ one update from Telegram

    async def handle_update(self, update: dict[str, Any]) -> None:
        p = parse(update)
        if not p:
            return
        cid = p["channel_id"]
        # a doctor's chat (linked by the QR code in their Doctor tab) never becomes a farmer
        try:
            if p["kind"] == "start" and p.get("doctor_code"):
                vet = doctors.link(cid, p["doctor_code"])
                if vet:
                    await doctors.handle(vet, p)
                    return
            if p["kind"] == "start" and p.get("official_code"):
                off = officials.link(cid, p["official_code"])
                if off:
                    await officials.handle(off, p)
                    return
            if p["kind"] == "start" and p.get("start_code"):
                doctors.unlink_chat(cid)   # this phone scanned a farmer's QR code: it is a farmer now
            off = officials.official_for_chat(cid)
            if off:
                await officials.handle(off, p)
                return
            vet = doctors.doctor_for_chat(cid)
            if vet:
                await doctors.handle(vet, p)
                return
        except Exception:
            log.exception("doctor update failed for %s", cid)
            return
        if p["kind"] == "doctor_cb":   # an old offer button in a chat that is no longer a doctor's
            return
        if p["kind"] in ("show_text", "last_text"):
            try:
                await self.show_text(p)
            except Exception:
                log.exception("could not show the text for %s", cid)
            return
        try:
            if p["kind"] == "start" and p.get("start_code"):   # scanned the QR code inside a farmer's profile
                owner = db.one("SELECT channel_id FROM farmers WHERE link_code=?", (p["start_code"],))
                if owner:
                    db.execute("DELETE FROM chat_links WHERE chat_channel=? OR farmer_channel=?",
                               (cid, owner["channel_id"]))
                    db.execute("INSERT INTO chat_links(chat_channel, farmer_channel, created_at) VALUES(?,?,?)",
                               (cid, owner["channel_id"], db.now()))
            fcid = farmer_channel(cid)            # the farmer's profile ("app:naveen"), or this chat
            farmer = db.get_or_create_farmer(fcid, p["name"])
            lang = farmer.get("language") or p["lang"] or "hi"

            if p["kind"] in ("start", "unsupported"):
                if db.message_seen(p["ext_id"]):
                    return
                db.add_message(farmer_id=farmer["id"], direction="in", kind="text", ext_message_id=p["ext_id"],
                               transcript="/start" if p["kind"] == "start" else "(unsupported message)")
                # first: which language? (two buttons), then a spoken welcome in it
                await self.send_text(fcid, " / ".join(languages.phrase("choose_language", c) for c, _ in LANG_CHOICES),
                                     reply_markup={"inline_keyboard": [[{"text": name, "callback_data": f"lang:{code}"}
                                                                        for code, name in LANG_CHOICES]]})
                return
            if p["kind"] == "past_case":
                try:
                    await self._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
                    await self._call("editMessageReplyMarkup", json={"chat_id": chat_id_of(cid),
                                                                     "message_id": p["reply_to"]})
                except Exception:
                    pass
                await conversation.choose_past(fcid, p["data"].split(":", 1)[1], self)
                return
            if p["kind"] == "which_case":   # "same animal" / "new animal" under "this animal, or a new one?"
                try:
                    await self._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
                    await self._call("editMessageReplyMarkup", json={"chat_id": chat_id_of(cid),
                                                                     "message_id": p["reply_to"]})
                except Exception:
                    pass
                await conversation.choose_case(fcid, "new" if p["data"] == "which:new" else "case", self)
                return
            if p["kind"] == "set_lang":
                code = p["data"].split(":", 1)[1]
                try:
                    await self._call("answerCallbackQuery", json={"callback_query_id": p["callback_id"]})
                    await self._call("editMessageReplyMarkup", json={"chat_id": chat_id_of(cid),
                                                                     "message_id": p["reply_to"]})
                except Exception:
                    pass
                db.update_farmer(farmer["id"], language=code)
                await self.welcome(fcid, code, need_phone=not farmer.get("phone"))
                return
            if p["kind"] == "contact":
                db.update_farmer(farmer["id"], phone=p["phone"])
                await self.send_text(fcid, "✅", reply_markup=self.keyboard(lang, need_phone=False))
                return
            cid = fcid

            media = None
            if p["kind"] in ("audio", "image"):
                await self.typing(cid, "record_voice" if p["kind"] == "audio" else "typing")
                media = await self.download(p["file_id"], "voice" if p["kind"] == "audio" else "photos",
                                            ".ogg" if p["kind"] == "audio" else ".jpg")
            elif p["kind"] == "text":
                await self.typing(cid)
            msg = InboundMessage(channel_id=cid, ext_id=p["ext_id"], kind=p["kind"], sender_name=p["name"],
                                 media_path=media, text=p.get("text"), lat=p.get("lat"), lon=p.get("lon"))
            await conversation.handle(msg, self)
        except Exception:
            log.exception("telegram update failed for %s", cid)

    async def welcome(self, channel_id: str, lang: str, need_phone: bool) -> None:
        """A spoken welcome in the farmer's language, with the share-location button under it."""
        from . import speech
        words = languages.phrase("welcome_voice", lang)
        markup = self.keyboard(lang, need_phone=need_phone)
        ogg = None
        try:
            await self.typing(channel_id)
            ogg = await speech.synthesize(words, lang)
        except Exception as e:
            log.warning("welcome voice: %s", e)
        if ogg:
            await self.send_voice(channel_id, ogg, reply_markup=markup)
            self._last_voice.pop(channel_id, None)
        else:
            await self.send_text(channel_id, words, reply_markup=markup)

    # ------------------------------------------------------------ receiving

    async def set_webhook(self) -> None:
        await self._call("setWebhook", json={
            "url": f"{config.PUBLIC_BASE_URL.rstrip('/')}/telegram/webhook",
            "secret_token": config.TELEGRAM_WEBHOOK_SECRET or None, "allowed_updates": ALLOWED_UPDATES})

    async def poll_forever(self) -> None:
        """Long polling: asks Telegram for new messages every 30 s (answers arrive at once). No public URL needed."""
        try:
            await self._call("deleteWebhook", json={"drop_pending_updates": False})
            me = await self.me()
            log.info("Telegram bot @%s is listening (long polling)", me.get("username"))
        except Exception as e:
            log.warning("Telegram start: %s", e)
        offset, running = 0, set()
        while True:
            try:
                r = await self._client.post(self._url("getUpdates"), timeout=45, json={
                    "offset": offset, "timeout": 30, "allowed_updates": ALLOWED_UPDATES})
                body = r.json()
                if not body.get("ok"):
                    log.warning("Telegram getUpdates: %s", str(body.get("description", ""))[:200])
                    await asyncio.sleep(5)
                    continue
                for upd in body.get("result", []):
                    offset = max(offset, upd["update_id"] + 1)
                    t = asyncio.create_task(self.handle_update(upd))
                    running.add(t)
                    t.add_done_callback(running.discard)
            except asyncio.CancelledError:
                raise
            except Exception as e:   # network blips must not stop the bot
                log.warning("Telegram getUpdates failed: %s", type(e).__name__)
                await asyncio.sleep(3)
