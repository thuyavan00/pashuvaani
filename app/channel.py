"""In-app messaging. Farmers talk to PashuVaani directly in the app (no Telegram or WhatsApp).

The conversation code sends replies through a channel object; in the app that channel only records
them, because every reply is also saved in the farmer's message log, which the app shows and plays.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class InboundMessage:
    channel_id: str               # "app:<farmer key>"
    ext_id: str                   # unique id, used to ignore duplicates
    kind: str                     # audio|image|text|location
    sender_name: str | None = None
    media_path: Path | None = None
    text: str | None = None       # typed text, a photo caption, or the browser's own transcript of a voice note
    lat: float | None = None
    lon: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class AppChannel:
    """Collects outbound replies for the request that produced them (the app reads them from the log)."""

    name = "app"
    enabled = True

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_text(self, channel_id: str, text: str) -> None:
        self.sent.append({"to": channel_id, "type": "text", "text": text})

    async def send_voice(self, channel_id: str, ogg: Path) -> None:
        self.sent.append({"to": channel_id, "type": "voice", "path": str(ogg)})


RecordingChannel = AppChannel  # used by the tests
