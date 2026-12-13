"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

from contextvars import ContextVar

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default=None):
    """An empty value counts as unset (docker-compose passes unset variables through as "")."""
    value = os.getenv(name)
    return default if value is None or value == "" else value


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(_env("PASHUVAANI_DATA_DIR", BASE_DIR / "data"))
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = Path(_env("PASHUVAANI_DB", DATA_DIR / "pashuvaani.db"))
# Postgres, e.g. postgresql://pashuvaani:<password>@127.0.0.1:5432/pashuvaani. Unset: the SQLite file above.
DATABASE_URL = _env("DATABASE_URL", "")
# tests never touch DATABASE_URL: they use this (dropped and made again for every test) or a temporary SQLite file
TEST_DATABASE_URL = _env("TEST_DATABASE_URL", "")

# Speech
_ENV_SARVAM_KEY = _env("SARVAM_API_KEY", "")
SARVAM_STT_MODEL = _env("SARVAM_STT_MODEL", "saaras:v4")      # detects the language itself
SARVAM_TTS_MODEL = _env("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_TTS_SPEAKER = _env("SARVAM_TTS_SPEAKER", "shubh")        # a bulbul:v3 voice; see Sarvam's voice list
# Fallback STT: an OpenAI-compatible Whisper endpoint (hosted, or self-hosted e.g. faster-whisper-server)
WHISPER_URL = _env("WHISPER_URL", "")
WHISPER_API_KEY = _env("WHISPER_API_KEY", "")
# Fallback STT: Bhashini ULCA inference endpoint
BHASHINI_URL = _env("BHASHINI_INFERENCE_URL", "")
BHASHINI_KEY = _env("BHASHINI_API_KEY", "")
BHASHINI_ASR_SERVICE_ID = _env("BHASHINI_ASR_SERVICE_ID", "")
# Speech-to-text: tried in this order, skipping any without a key
# Sarvam first: it answers in about 1 s and is trained on Indian languages; Gemini listening took 6-40 s in tests.
STT_ORDER = [p.strip().lower() for p in _env("STT_ORDER", "sarvam,gemini,bhashini,whisper").split(",") if p.strip()]

# LLM. Gemini (free tier works) is used when GEMINI_API_KEY is set; otherwise Claude.
_ENV_GEMINI_KEY = _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY", "")
# Flash-Lite answers in 1-3 s; full Flash is often overloaded on the free tier (60 s timeouts, 503s), so it is
# only the backup. GEMINI_THINKING: how much the model thinks before answering (minimal/low/medium/high, "" = model default).
GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-flash-lite-latest")
# used in order when the main one is busy (comma-separated). Different model versions run on separate capacity at
# Google, so when one is overloaded ("503 high demand") the next usually answers in about a second.
GEMINI_FALLBACK_MODEL = _env("GEMINI_FALLBACK_MODEL",
                             "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-flash-latest")
GEMINI_THINKING = _env("GEMINI_THINKING", "low")
GEMINI_TIMEOUT = float(_env("GEMINI_TIMEOUT", "12"))   # seconds per model before trying the next one
CLAUDE_MODEL = _env("CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = _env("CLAUDE_EFFORT", "medium")
# Claude as the backup brain when every Gemini model is busy: low effort, so the farmer is not kept waiting
CLAUDE_FALLBACK_EFFORT = _env("CLAUDE_FALLBACK_EFFORT", "low")
CLAUDE_TIMEOUT = float(_env("CLAUDE_TIMEOUT", "25"))

# Behaviour
FOLLOWUP_DELAY_SECONDS = int(_env("FOLLOWUP_DELAY_SECONDS", str(48 * 3600)))
# a finished case is offered to every doctor linked on Telegram; the first to accept takes it
OFFER_TIMEOUT_SECONDS = int(_env("OFFER_TIMEOUT_SECONDS", "300"))
# a case with no message at all for this many days is closed as "no reply" (app/lifecycle.py)
CASE_AUTO_CLOSE_DAYS = int(_env("CASE_AUTO_CLOSE_DAYS", "7"))
# the farmer's message counts as an answer to the doctor when it comes this soon after the last word on the
# case; later, or about another animal, PashuVaani asks "this animal, or a new one?"
REPLY_WINDOW_SECONDS = int(_env("REPLY_WINDOW_SECONDS", str(20 * 60)))
CONVERSATION_TIMEOUT_SECONDS = int(_env("CONVERSATION_TIMEOUT_SECONDS", str(24 * 3600)))
MIN_AUDIO_SECONDS = float(_env("MIN_AUDIO_SECONDS", "0.4"))   # a spoken "yes" is about 0.5-1 s
MIN_STT_CONFIDENCE = float(_env("MIN_STT_CONFIDENCE", "0.45"))
MAX_FOLLOWUP_QUESTIONS = 2
ASK_FOR_PHOTO = _env("ASK_FOR_PHOTO", "1") == "1"   # ask once for a photo before reading the facts back
MAX_CONFIRM_ATTEMPTS = 2
OUTBREAK_RADIUS_KM = 10.0
OUTBREAK_WINDOW_DAYS = 7
OUTBREAK_MIN_CASES = 3

# Chat apps: a farmer who finds the app too technical scans a QR code and just talks in a chat app.
# Telegram is free and used for testing; WhatsApp (Meta Cloud API) is the production channel.
TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN", "")              # from @BotFather
TELEGRAM_MODE = _env("TELEGRAM_MODE", "polling")                  # polling (no public URL needed) | webhook
TELEGRAM_WEBHOOK_SECRET = _env("TELEGRAM_WEBHOOK_SECRET", "")
PUBLIC_BASE_URL = _env("PUBLIC_BASE_URL", "")                     # e.g. https://pashuvaani.example.org (webhooks)
WHATSAPP_TOKEN = _env("WHATSAPP_TOKEN", "")                       # Meta Cloud API access token
WHATSAPP_PHONE_NUMBER_ID = _env("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_NUMBER = _env("WHATSAPP_NUMBER", "")                     # the number farmers write to, e.g. 919876543210
WHATSAPP_VERIFY_TOKEN = _env("WHATSAPP_VERIFY_TOKEN", "")         # chosen by you, typed into Meta's webhook setup
WHATSAPP_APP_SECRET = _env("WHATSAPP_APP_SECRET", "")             # checks that webhook calls really come from Meta
WHATSAPP_API = _env("WHATSAPP_API", "https://graph.facebook.com/v21.0")

# Dev: enables /dev/run-followups (send pending 2-day check-ins now)
DEV_MODE = _env("PASHUVAANI_DEV", "1") == "1"
# Load the demo cases across India (app/demo.py) when a fresh database is created (Docker sets this to 1).
DEMO_ON_FIRST_START = _env("PASHUVAANI_DEMO", "0") == "1"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)


# ---- API keys: the server's own (environment), or one a visitor of a public demo typed into the app.
# A visitor's key arrives with each request (X-Gemini-Key / X-Sarvam-Key headers, see main.py), is used only
# for that request and never stored. `config.GEMINI_API_KEY` / `config.SARVAM_API_KEY` resolve to it.
request_gemini_key: ContextVar[str] = ContextVar("request_gemini_key", default="")
request_sarvam_key: ContextVar[str] = ContextVar("request_sarvam_key", default="")


# Backup keys: when a key hits its limit or stops working, the next one is used (GEMINI_API_KEY_2, _3, ...).
_ENV_GEMINI_BACKUPS = [k for k in (_env("GEMINI_API_KEY_2", ""), _env("GEMINI_API_KEY_3", "")) if k]
_ENV_SARVAM_BACKUPS = [k for k in (_env("SARVAM_API_KEY_2", ""), _env("SARVAM_API_KEY_3", "")) if k]


def _unique(keys: list[str]) -> list[str]:
    out: list[str] = []
    for k in keys:
        if k and k not in out:
            out.append(k)
    return out


def gemini_keys() -> list[str]:
    """Every Gemini key to try, in order: the server's own, its backups, then a visitor's."""
    return _unique([_ENV_GEMINI_KEY, *_ENV_GEMINI_BACKUPS, request_gemini_key.get()])


def sarvam_keys() -> list[str]:
    return _unique([_ENV_SARVAM_KEY, *_ENV_SARVAM_BACKUPS, request_sarvam_key.get()])


def __getattr__(name: str) -> str:
    if name == "GEMINI_API_KEY":
        return (gemini_keys() or [""])[0]
    if name == "SARVAM_API_KEY":
        return (sarvam_keys() or [""])[0]
    raise AttributeError(name)
