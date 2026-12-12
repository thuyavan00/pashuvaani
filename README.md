# PashuVaani

A voice-first vet helpline app for livestock farmers. The farmer opens the app, taps one big mic and talks
about a sick animal in their own language. PashuVaani asks at most two follow-up questions, reads the key
facts back, and then speaks its advice: the likely problem, how urgent it is (green, yellow or red), up to
four safe first-aid steps, and "call 1962" when it is an emergency. Each conversation becomes a case that
the doctor sees straight away. Two days later PashuVaani checks in. Suspected reportable diseases go onto
the district outbreak map.

Farmers who find an app too technical can skip it: they scan a QR code and just send voice notes in a chat
app. Telegram is used for testing (free); WhatsApp (Meta Cloud API) is the same code path for production.
Both go through exactly the same triage flow, and their cases land in the same doctor dashboard.

### Talk on Telegram (testing)

1. In Telegram, open **@BotFather**, send `/newbot`, pick a name and a username ending in `bot`.
2. Put the token it gives you in `.env`: `TELEGRAM_BOT_TOKEN=...` and restart the server.
3. The welcome page and the farmer page now show a QR code. Scan it, tap **Start**, send a voice note.

Long polling is the default, so this works on a laptop with no public URL. On a server set
`TELEGRAM_MODE=webhook` and `PUBLIC_BASE_URL`. Only one copy of the server may poll the same bot.

### WhatsApp (production)

Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_NUMBER`, `WHATSAPP_VERIFY_TOKEN` and
`WHATSAPP_APP_SECRET`, and point Meta's webhook at `https://<your server>/whatsapp/webhook`.

## The three views

Every time the app opens it asks who is using it:

- **Farmer** (Naveen, Thuyavan). Picks their language once, then talks. Sees the conversation, their full
  message log (every voice note, photo and location they sent, with every reply), their animals (by name,
  or a count for unnamed animals), and their cases.
- **Doctor** (Dr. Sanjeevi). Sees every case the farmers report, most urgent first, with the farmer's own
  voice notes, the English translation, and the first aid already given. Can use voice commands
  ("show red cases this week", "play the last voice note").
- **District official**. A map of cases (where farmers shared a location), outbreak alerts, and the
  busiest areas. No voice.

## Run it

```bash
cp .env.example .env          # add GEMINI_API_KEY (a free key works); SARVAM_API_KEY is optional
uv sync
uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000. The two farmers and Dr. Sanjeevi are created on first start; there are no
made-up cases. Cases, animals and the message log come only from what the farmers say.

- **One free key is enough.** With only `GEMINI_API_KEY`, Gemini is both the brain (understanding, triage,
  herd tracking, doctor voice commands) and the ears (speech-to-text with the language detected
  automatically). Get a key at aistudio.google.com. The free tier allows only a few requests per minute,
  which is fine for a demo. Free-tier prompts may be used by Google to improve its products, so use a paid
  key before real farmers' voices go through it.
- **Speech-to-text order:** Gemini if set, then Sarvam, then Bhashini / Whisper (change it with `STT_ORDER`). If all are off, the
  browser's own transcript (Chrome, Edge) is used. The recording is always saved for the doctor.
- **Voice replies:** Sarvam Bulbul if the key is set, otherwise the browser's built-in voice.
- **Tests:** `uv run pytest` (the conversation is exercised with a scripted fake agent, so no API calls).
- `ffmpeg` on the PATH is used for noise reduction and for encoding voice replies.

### With Docker (easiest)

Needs only Docker Desktop. No Python or ffmpeg on your machine.

```bash
git clone https://github.com/thuyavan00/pashuvaani.git
cd pashuvaani
docker compose up --build     # open http://localhost:8000 (no keys or .env needed to start)

# optional, to turn the AI and voice on:
cp .env.example .env          # paste your GEMINI_API_KEY (and SARVAM_API_KEY), then run the command above again
```

- **Keys:** `.env` is never committed, so each person adds their own keys. Without any key the app still
  opens, but the AI replies and voice are off.
- **First start:** creates Naveen, Thuyavan and Dr. Sanjeevi, and fills the district map with demo cases
  across India (three outbreak alerts, plus one case for Thuyavan's cow Lakshmi). Set `PASHUVAANI_DEMO=0`
  in `.env` before the first start to begin empty.
- **Remove the demo cases:** `docker compose exec pashuvaani python -m app.demo remove`
- **Another port:** change `"8000:8000"` in `docker-compose.yml` to e.g. `"8080:8000"`.
- **Stop:** `docker compose down`. The database, voice notes and photos stay in the `pashuvaani-data`
  volume; `docker compose down -v` wipes them and starts fresh next time.
- Run a single replica: the 2-day check-in scheduler runs inside the app process.

## How a voice note flows

```
mic in the app ─► recording + live words (browser speech recognition)
   │                     │
   ▼                     ▼
server: ffmpeg denoise ─► Gemini STT (→ Sarvam → Bhashini → Whisper) ─► else the browser's transcript
   │                                                     │ unclear → "please speak again"
   ▼                                                     ▼
conversation state (per farmer) ─► Gemini (or Claude) turn (structured JSON, photo + glossary hints, known herd)
   │   gathering ── ≤2 follow-ups ──► confirming (read-back) ── farmer says yes ──► advice
   │                                      └── corrected twice / unsure ──► yellow + doctor follow-up
   ▼
validate (allowed action? drug names/doses? certainty claims?) ─► retry once ─► else hand to the doctor
   ▼
reply + fixed safety lines ─► voice reply ─► saved in the message log ─► the app plays it
   ▼
case sent to the doctor ─► herd updated ─► outbreak check (≥3 same-disease cases, ≤10 km, ≤7 days) ─► check-in after 48 h
```

| File | What it does |
|---|---|
| `app/main.py` | The app server; `POST /api/farmers/{id}/talk` takes a voice note, text, photo or location |
| `app/conversation.py` | The state machine, the action rules, composing the reply, the check-in scheduler |
| `app/agent.py` | The prompts and structured outputs (triage, herd extraction, doctor voice commands) |
| `app/gemini.py` | Gemini over REST: structured JSON answers, and transcription with language detection |
| `app/safety.py` | Deterministic blocklist for drug names, doses and routes, and for certainty claims |
| `app/languages.py` | 9 languages, fixed pre-translated safety, handoff and check-in phrases |
| `app/glossary.py` | Local terms (khurpaka, गलघोंटू, ಕಾಲುಬಾಯಿ…) mapped to standard terms |
| `app/speech.py`, `app/audio.py` | STT/TTS providers with fallbacks, denoising, chunking, OGG/Opus |
| `app/geo.py` | Which doctor gets a case, outbreak clustering |
| `app/seed.py` | The people: Naveen, Thuyavan and Dr. Sanjeevi |
| `app/webapi.py`, `web/` | The API and the single-page app (vanilla JS + Leaflet) |

## Design decisions worth knowing

- **Safety is not left to the prompt alone.** The agent can only take the actions the code allows at each
  stage. Advice is impossible before the farmer confirms the read-back. Every reply passes a
  drug/dose/certainty filter. The sentences that matter most ("please confirm with a vet", the isolation
  instructions, "call 1962") are fixed strings inserted by the code, never generated.
- **Herd tracking.** The agent picks out animals the farmer names ("my cow Gauri") and herd sizes ("I have
  5 goats"); named animals get their own record and the case is linked to the sick animal.
- **Every case reaches Dr. Sanjeevi.** With more doctors, a case goes to the nearest one with a known
  location (`geo.doctor_for`).
- **Model:** Gemini (`gemini-flash-latest`, set `GEMINI_MODEL` to pin one) when `GEMINI_API_KEY` is set;
  otherwise Claude Opus 5.5. Both get the same prompt, the same structured output, and the same safety
  checks in code (`app/gemini.py`, `app/agent.py`).

## Before real farmers use it

- Add Dr. Sanjeevi's phone number (in `vet_hospitals`) so replies can say who to call; until then urgent
  replies say "call 1962".
- Add login (OTP per role) and put `/media` behind it. Right now anyone can open any view.
- Have native speakers review every string in `app/languages.py` and the glossary.
- Have a vet review the triage prompt (`app/agent.py`) and the red/yellow/green criteria.
