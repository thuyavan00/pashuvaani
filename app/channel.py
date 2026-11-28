"""Messaging channel. Telegram Bot API for now; WhatsApp Cloud API can be added as another
implementation of the same small interface (normalize inbound -> InboundMessage, send_text, send_voice).

Telegram notes:
- Farmers are registered from their chat id ("tg:<id>"). Telegram does not reveal phone numbers, so the
  bot shows a one-tap "share my phone number" button (request_contact) and a "share location" button.
- Voice notes arrive as OGG/Opus (message.voice); sendVoice expects OGG/Opus too.
- Works without a public URL in long-polling mode (TELEGRAM_MODE=polling), or via webhook.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from . import config

log = logging.getLogger(__name__)

API = "https://api.telegram.org"


@dataclass
class InboundMessage:
    channel_id: str
    ext_id: str
    kind: str                     # audio|image|text|location|contact|start|unsupported
    sender_name: str | None = None
    media_file_id: str | None = None
    media_path: Path | None = None
    text: str | None = None
    lat: float | None = None
    lon: float | None = None
    phone: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


def _url(method: str) -> str:
    return f"{API}/bot{config.TELEGRAM_BOT_TOKEN}/{method}"


def chat_id_of(channel_id: str) -> str:
    return channel_id.split(":", 1)[1]


def normalize_update(update: dict[str, Any]) -> InboundMessage | None:
    msg = update.get("message") or update.get("edited_message")
    if not msg or "chat" not in msg:
        return None
    if msg["chat"].get("type") != "private":
        return None  # ignore groups; one farmer per chat
    chat = msg["chat"]
    base = dict(
        channel_id=f"tg:{chat['id']}",
        ext_id=f"tg:{chat['id']}:{msg['message_id']}",
        sender_name=" ".join(x for x in [chat.get("first_name"), chat.get("last_name")] if x) or None,
        raw=msg,
    )
    if "voice" in msg or "audio" in msg:
        m = msg.get("voice") or msg["audio"]
        return InboundMessage(kind="audio", media_file_id=m["file_id"], text=msg.get("caption"), **base)
    if "photo" in msg:
        largest = max(msg["photo"], key=lambda p: p.get("file_size", 0) or p.get("width", 0))
        return InboundMessage(kind="image", media_file_id=largest["file_id"], text=msg.get("caption"), **base)
    doc = msg.get("document")
    if doc and str(doc.get("mime_type", "")).startswith("image/"):
        return InboundMessage(kind="image", media_file_id=doc["file_id"], text=msg.get("caption"), **base)
    if "location" in msg:
        loc = msg["location"]
        return InboundMessage(kind="location", lat=loc["latitude"], lon=loc["longitude"], **base)
    if "contact" in msg:
        c = msg["contact"]
        # Only accept the farmer's own number, not a forwarded contact card
        if c.get("user_id") == msg.get("from", {}).get("id"):
            return InboundMessage(kind="contact", phone=c.get("phone_number"), **base)
        return InboundMessage(kind="unsupported", **base)
    if "text" in msg:
        if msg["text"].startswith("/start"):
            return InboundMessage(kind="start", **base)
        return InboundMessage(kind="text", text=msg["text"], **base)
    return InboundMessage(kind="unsupported", **base)


class TelegramChannel:
    name = "telegram"

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=60)

    @property
    def enabled(self) -> bool:
        return bool(config.TELEGRAM_BOT_TOKEN)

    async def _call(self, method: str, **kwargs: Any) -> Any:
        r = await self._client.post(_url(method), **kwargs)
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400 or not body.get("ok"):
            raise RuntimeError(f"telegram {method} failed: {r.status_code} {r.text[:300]}")
        return body["result"]

    async def download(self, file_id: str, subdir: str, suffix: str) -> Path:
        info = await self._call("getFile", json={"file_id": file_id})
        r = await self._client.get(f"{API}/file/bot{config.TELEGRAM_BOT_TOKEN}/{info['file_path']}")
        r.raise_for_status()
        ext = Path(info["file_path"]).suffix or suffix
        out = config.MEDIA_DIR / subdir / f"{uuid.uuid4().hex}{ext}"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.content)
        return out

    def keyboard(self, labels: dict[str, str], need_phone: bool) -> dict[str, Any]:
        row = [{"text": labels["location"], "request_location": True}]
        if need_phone:
            row.insert(0, {"text": labels["phone"], "request_contact": True})
        return {"keyboard": [row], "resize_keyboard": True, "is_persistent": True}

    async def send_text(self, channel_id: str, text: str, reply_markup: dict | None = None) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id_of(channel_id), "text": text[:4000]}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await self._call("sendMessage", json=payload)

    async def send_voice(self, channel_id: str, ogg: Path, reply_markup: dict | None = None) -> None:
        import json
        data: dict[str, Any] = {"chat_id": chat_id_of(channel_id)}
        if reply_markup:
            data["reply_markup"] = json.dumps(reply_markup)
        with ogg.open("rb") as fh:
            await self._call("sendVoice", data=data, files={"voice": (ogg.name, fh, "audio/ogg")})

    async def set_webhook(self) -> None:
        await self._call("setWebhook", json={
            "url": f"{config.PUBLIC_BASE_URL.rstrip('/')}/telegram/webhook",
            "secret_token": config.TELEGRAM_WEBHOOK_SECRET or None,
            "allowed_updates": ["message", "edited_message"],
        })

    async def poll_forever(self, handle: Callable[[dict[str, Any]], Awaitable[None]]) -> None:
        """Long-polling loop for local development (no public URL needed)."""
        try:
            await self._call("deleteWebhook", json={"drop_pending_updates": False})
        except RuntimeError as e:
            log.warning("%s", e)
        offset = 0
        log.info("Telegram long-polling started")
        while True:
            try:
                r = await self._client.post(_url("getUpdates"), json={
                    "offset": offset, "timeout": 30, "allowed_updates": ["message", "edited_message"],
                }, timeout=45)
                for upd in r.json().get("result", []):
                    offset = max(offset, upd["update_id"] + 1)
                    asyncio.create_task(handle(upd))
            except asyncio.CancelledError:
                raise
            except Exception as e:  # network blips must not kill the loop
                log.warning("getUpdates failed: %s", e)
                await asyncio.sleep(3)


class RecordingChannel:
    """Captures outbound messages; used by /dev/simulate and tests."""

    name = "recording"
    enabled = True

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def download(self, file_id: str, subdir: str, suffix: str) -> Path:
        raise RuntimeError("no downloads in recording channel")

    def keyboard(self, labels: dict[str, str], need_phone: bool) -> dict[str, Any]:
        return {}

    async def send_text(self, channel_id: str, text: str, reply_markup: dict | None = None) -> None:
        self.sent.append({"to": channel_id, "type": "text", "text": text})

    async def send_voice(self, channel_id: str, ogg: Path, reply_markup: dict | None = None) -> None:
        self.sent.append({"to": channel_id, "type": "voice", "path": str(ogg)})
