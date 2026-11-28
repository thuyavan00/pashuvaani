"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("PASHUVAANI_DATA_DIR", BASE_DIR / "data"))
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = Path(os.getenv("PASHUVAANI_DB", DATA_DIR / "pashuvaani.db"))

# Telegram Bot API (messaging channel for now; WhatsApp can be added behind app/channel.py)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
# "polling" works locally with no public URL; "webhook" needs PUBLIC_BASE_URL (https)
TELEGRAM_MODE = os.getenv("TELEGRAM_MODE", "polling")
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")

# Speech
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saarika:v2.5")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v2")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "anushka")
# Fallback STT: an OpenAI-compatible Whisper endpoint (hosted, or self-hosted e.g. faster-whisper-server)
WHISPER_URL = os.getenv("WHISPER_URL", "")
WHISPER_API_KEY = os.getenv("WHISPER_API_KEY", "")
# Fallback STT: Bhashini ULCA inference endpoint
BHASHINI_URL = os.getenv("BHASHINI_INFERENCE_URL", "")
BHASHINI_KEY = os.getenv("BHASHINI_API_KEY", "")
BHASHINI_ASR_SERVICE_ID = os.getenv("BHASHINI_ASR_SERVICE_ID", "")

# LLM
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

# Dev: enables /dev/simulate (text-in, no WhatsApp needed)
DEV_MODE = os.getenv("PASHUVAANI_DEV", "1") == "1"

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
