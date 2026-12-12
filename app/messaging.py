"""Which chat app a farmer uses: the PashuVaani app ("app:"), Telegram ("tg:") or WhatsApp ("wa:").

Anything sent to a farmer outside a conversation turn (the doctor's reply, the 2-day check-in) goes through
here, so a Telegram or WhatsApp farmer gets it in their chat, and an app farmer sees it in the app.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .channel import AppChannel
from .telegram import TelegramChannel
from .whatsapp import WhatsAppChannel

log = logging.getLogger(__name__)

telegram = TelegramChannel()
whatsapp = WhatsAppChannel()


def _linked_to_telegram(channel_id: str) -> bool:
    from . import db
    return db.one("SELECT 1 AS x FROM chat_links WHERE farmer_channel=?", (channel_id,)) is not None


def channel_for(channel_id: str):
    if channel_id.startswith("tg:"):
        return telegram if telegram.enabled else None
    if channel_id.startswith("wa:"):
        return whatsapp if whatsapp.enabled else None
    if telegram.enabled and _linked_to_telegram(channel_id):
        return telegram   # an app farmer who scanned the QR code in their profile
    return AppChannel()   # app farmers read everything from their message log


def is_chat_app(channel_id: str) -> bool:
    return channel_id.startswith(("tg:", "wa:")) or (telegram.enabled and _linked_to_telegram(channel_id))


class Router:
    """Sends to whichever chat app each farmer uses (for the 2-day check-ins)."""
    name = "router"

    async def send_text(self, channel_id: str, text: str) -> None:
        ch = channel_for(channel_id)
        if ch is not None:
            await ch.send_text(channel_id, text)

    async def send_voice(self, channel_id: str, ogg: Path) -> None:
        ch = channel_for(channel_id)
        if ch is not None:
            await ch.send_voice(channel_id, ogg)


router = Router()


async def deliver(farmer: dict[str, Any], text: str, voice: Path | None = None, header: str | None = None) -> bool:
    """Send a message the farmer did not ask for right now (a doctor's reply). True when it went out."""
    cid = farmer["channel_id"]
    if not is_chat_app(cid):
        return True
    ch = channel_for(cid)
    if ch is None:
        log.warning("cannot reach farmer %s: their chat app is not configured", farmer["id"])
        return False
    try:
        if voice and isinstance(ch, TelegramChannel):
            await ch.send_voice(cid, voice, caption=header)     # "Dr. Meera:" on the voice note itself
        elif voice:
            if header:
                await ch.send_text(cid, header)
            await ch.send_voice(cid, voice)
        await ch.send_text(cid, f"{header}\n{text}" if header else text)
        return True
    except Exception:
        log.exception("could not deliver a message to farmer %s", farmer["id"])
        return False
