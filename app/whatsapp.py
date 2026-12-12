"""WhatsApp (Meta Cloud API): the production version of the chat channel. Same idea as app/telegram.py:
a farmer scans a QR code (wa.me link), sends a voice note, and gets a voice note back.

Off until WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID are set. Meta calls POST /whatsapp/webhook with
each message; GET /whatsapp/webhook answers Meta's one-time verification. Each farmer is "wa:<phone>",
so on WhatsApp the farmer's phone number is known from the first message.

Note on cost: replies within 24 hours of the farmer's message ("service conversations") are free on
the Cloud API; the 2-day check-in is outside that window and needs an approved template message.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from pathlib import Path
from typing import Any

import httpx

from . import config, conversation, db
from .channel import InboundMessage

log = logging.getLogger(__name__)

PREFIX = "wa:"


def verify_signature(body: bytes, header: str | None) -> bool:
    """Meta signs each webhook call with the app secret (X-Hub-Signature-256: sha256=<hex>)."""
    if not config.WHATSAPP_APP_SECRET:
        return True
    want = "sha256=" + hmac.new(config.WHATSAPP_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, header or "")


def parse(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Every farmer message in a webhook call, as {kind, channel_id, ext_id, name, phone, media_id?, text?, lat?, lon?}."""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                frm = m.get("from", "")
                item: dict[str, Any] = {"channel_id": f"{PREFIX}{frm}", "ext_id": f"{PREFIX}{m.get('id')}",
                                        "name": names.get(frm), "phone": f"+{frm}" if frm else None}
                t = m.get("type")
                if t == "audio":
                    item.update(kind="audio", media_id=m["audio"]["id"])
                elif t == "image":
                    item.update(kind="image", media_id=m["image"]["id"], text=m["image"].get("caption"))
                elif t == "text":
                    item.update(kind="text", text=m["text"].get("body", ""))
                elif t == "location":
                    item.update(kind="location", lat=m["location"]["latitude"], lon=m["location"]["longitude"])
                else:
                    item.update(kind="unsupported")
                out.append(item)
    return out


class WhatsAppChannel:
    name = "whatsapp"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(timeout=60)

    @property
    def enabled(self) -> bool:
        return bool(config.WHATSAPP_TOKEN and config.WHATSAPP_PHONE_NUMBER_ID)

    @property
    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"}

    async def _post(self, path: str, **kwargs: Any) -> dict[str, Any]:
        r = await self._client.post(f"{config.WHATSAPP_API}/{path}", headers=self._auth, **kwargs)
        if r.status_code >= 400:
            raise RuntimeError(f"whatsapp {path.split('/')[-1]} failed: {r.status_code} {r.text[:200]}")
        return r.json()

    async def send_text(self, channel_id: str, text: str) -> None:
        await self._post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/messages", json={
            "messaging_product": "whatsapp", "to": channel_id.split(":", 1)[1], "type": "text",
            "text": {"body": text[:4000]}})

    async def send_voice(self, channel_id: str, ogg: Path) -> None:
        with ogg.open("rb") as fh:   # upload first, then send it as a voice note
            up = await self._post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/media",
                                  data={"messaging_product": "whatsapp", "type": "audio/ogg"},
                                  files={"file": (ogg.name, fh, "audio/ogg")})
        await self._post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/messages", json={
            "messaging_product": "whatsapp", "to": channel_id.split(":", 1)[1], "type": "audio",
            "audio": {"id": up["id"]}})

    async def download(self, media_id: str, subdir: str, suffix: str) -> Path:
        r = await self._client.get(f"{config.WHATSAPP_API}/{media_id}", headers=self._auth)
        r.raise_for_status()
        info = r.json()
        f = await self._client.get(info["url"], headers=self._auth)
        f.raise_for_status()
        out = config.MEDIA_DIR / subdir / f"{uuid.uuid4().hex}{suffix}"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(f.content)
        return out

    async def handle_payload(self, payload: dict[str, Any]) -> None:
        for p in parse(payload):
            cid = p["channel_id"]
            try:
                farmer = db.get_or_create_farmer(cid, p["name"])
                if p["phone"] and not farmer.get("phone"):
                    db.update_farmer(farmer["id"], phone=p["phone"])
                if p["kind"] == "unsupported":
                    continue
                media = None
                if p["kind"] in ("audio", "image"):
                    media = await self.download(p["media_id"], "voice" if p["kind"] == "audio" else "photos",
                                                ".ogg" if p["kind"] == "audio" else ".jpg")
                await conversation.handle(InboundMessage(
                    channel_id=cid, ext_id=p["ext_id"], kind=p["kind"], sender_name=p["name"], media_path=media,
                    text=p.get("text"), lat=p.get("lat"), lon=p.get("lon")), self)
            except Exception:
                log.exception("whatsapp message failed for %s", cid)
