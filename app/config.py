"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

from contextvars import ContextVar

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("PASHUVAANI_DATA_DIR", BASE_DIR / "data"))
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = Path(os.getenv("PASHUVAANI_DB", DATA_DIR / "pashuvaani.db"))

# Speech
_ENV_SARVAM_KEY = os.getenv("SARVAM_API_KEY", "")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")      # detects the language itself
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "shubh")        # a bulbul:v3 voice; see Sarvam's voice list
# Fallback STT: an OpenAI-compatible Whisper endpoint (hosted, or self-hosted e.g. faster-whisper-server)
WHISPER_URL = os.getenv("WHISPER_URL", "")
WHISPER_API_KEY = os.getenv("WHISPER_API_KEY", "")
# Fallback STT: Bhashini ULCA inference endpoint
BHASHINI_URL = os.getenv("BHASHINI_INFERENCE_URL", "")
BHASHINI_KEY = os.getenv("BHASHINI_API_KEY", "")
BHASHINI_ASR_SERVICE_ID = os.getenv("BHASHINI_ASR_SERVICE_ID", "")

# LLM. Gemini (free tier works) is used when GEMINI_API_KEY is set; otherwise Claude.
_ENV_GEMINI_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
# Flash-Lite answers in 1-3 s; full Flash is often overloaded on the free tier (60 s timeouts, 503s), so it is
# only the backup. GEMINI_THINKING: how much the model thinks before answering (minimal/low/medium/high, "" = model default).
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-flash-latest")  # used when the main one is busy
GEMINI_THINKING = os.getenv("GEMINI_THINKING", "low")
GEMINI_TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "20"))   # seconds per model before trying the next one
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.getenv("CLAUDE_EFFORT", "medium")

# Behaviour
FOLLOWUP_DELAY_SECONDS = int(os.getenv("FOLLOWUP_DELAY_SECONDS", str(48 * 3600)))
CONVERSATION_TIMEOUT_SECONDS = int(os.getenv("CONVERSATION_TIMEOUT_SECONDS", str(24 * 3600)))
MIN_AUDIO_SECONDS = float(os.getenv("MIN_AUDIO_SECONDS", "1.2"))
MIN_STT_CONFIDENCE = float(os.getenv("MIN_STT_CONFIDENCE", "0.45"))
MAX_FOLLOWUP_QUESTIONS = 2
MAX_CONFIRM_ATTEMPTS = 2
OUTBREAK_RADIUS_KM = 10.0
OUTBREAK_WINDOW_DAYS = 7
OUTBREAK_MIN_CASES = 3

# Dev: enables /dev/run-followups (send pending 2-day check-ins now)
DEV_MODE = os.getenv("PASHUVAANI_DEV", "1") == "1"
# Load the demo cases across India (app/demo.py) when a fresh database is created (Docker sets this to 1).
DEMO_ON_FIRST_START = os.getenv("PASHUVAANI_DEMO", "0") == "1"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)


# ---- API keys: the server's own (environment), or one a visitor of a public demo typed into the app.
# A visitor's key arrives with each request (X-Gemini-Key / X-Sarvam-Key headers, see main.py), is used only
# for that request and never stored. `config.GEMINI_API_KEY` / `config.SARVAM_API_KEY` resolve to it.
request_gemini_key: ContextVar[str] = ContextVar("request_gemini_key", default="")
request_sarvam_key: ContextVar[str] = ContextVar("request_sarvam_key", default="")


def __getattr__(name: str) -> str:
    if name == "GEMINI_API_KEY":
        return _ENV_GEMINI_KEY or request_gemini_key.get()
    if name == "SARVAM_API_KEY":
        return _ENV_SARVAM_KEY or request_sarvam_key.get()
    raise AttributeError(name)
