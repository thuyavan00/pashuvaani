# PashuVaani

A voice-first vet helpline for livestock farmers. The farmer sends a voice note, and optionally a photo and
their location, in their own language. PashuVaani asks at most two follow-up questions, reads the key facts
back, and replies with a voice note and a text summary. The reply covers the likely problem, the urgency
(green, yellow or red), up to four safe first-aid steps, and the nearest government vet hospital or "call 1962".
Two days later it checks in by voice. Suspected reportable diseases go onto an outbreak map.

A companion web app, controlled by voice through a big mic button, lets vets, Pashu Sakhis and district
officials see cases, farmer profiles and the district map.

> **Channel:** Telegram for now. The messaging layer (`app/channel.py`) has one small interface, so a
> WhatsApp Cloud API implementation can be added later without touching the agent.

## Run it

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN, SARVAM_API_KEY
uv sync
uv run uvicorn app.main:app --port 8000
```

- Web app: http://localhost:8000. The 15 demo cases (Belagavi, Nashik, Gaya, including a foot-and-mouth cluster near Niphad) are seeded on first start.
- Telegram: message your bot and send a voice note. `TELEGRAM_MODE=polling` needs no public URL.
- Without Telegram: `POST /dev/simulate` with `text=` (as if transcribed) or `audio=@note.ogg`, `photo=@cow.jpg`, `lat=`/`lon=`:
  ```bash
  curl -F chat=me -F lat=20.07 -F lon=74.10 -F text="bhains do din se chara nahi kha rahi, munh me chhale" localhost:8000/dev/simulate
  curl -F chat=me -F text="haan sahi hai" localhost:8000/dev/simulate
  curl -X POST localhost:8000/dev/run-followups      # fire the 2-day check-in now
  ```
- Tests: `uv run pytest` (the state machine is exercised with a scripted fake agent, so no API calls are made).

Needs `ffmpeg` on the PATH for noise reduction and voice-note encoding.

### With Docker

```bash
cp .env.example .env            # add your keys
docker compose up -d --build    # http://localhost:8000
docker compose logs -f
```

- The image includes ffmpeg and runs as a non-root user. The database, voice notes and photos live in the `pashuvaani-data` volume (`/data`).
- `/dev/*` endpoints are off by default in the container. Use `PASHUVAANI_DEV=1 docker compose up` to enable them locally.
- Run a single replica: the Telegram poller and the follow-up scheduler run inside the app process. For webhook mode, set `TELEGRAM_MODE=webhook` and `PUBLIC_BASE_URL` and put an HTTPS reverse proxy in front.

## How a message flows

```
Telegram voice note ─► download ─► ffmpeg denoise ─► Sarvam STT (→ Bhashini → Whisper fallback)
   │                                                     │ too short / low confidence → "please speak again"
   ▼                                                     ▼
conversation state (per chat) ─► Claude turn (structured JSON, photo + glossary hints)
   │   gathering ── ≤2 follow-ups ──► confirming (read-back) ── farmer says yes ──► advice
   │                                      └── corrected twice / unsure ──► yellow + human handoff
   ▼
validate (allowed action? drug names/doses? certainty claims?) ─► retry once ─► else hand off
   ▼
compose reply + fixed safety lines ─► Sarvam Bulbul TTS ─► voice note + text summary
   ▼
case saved ─► outbreak check (≥3 same-disease cases, ≤10 km, ≤7 days) ─► check-in after 48 h
```

| File | What it does |
|---|---|
| `app/channel.py` | Telegram Bot API: normalizes updates, downloads media, sends voice/text, polling and webhook |
| `app/conversation.py` | The state machine, the action rules, composing the reply, follow-up scheduler |
| `app/agent.py` | Claude prompts and structured-output schemas for triage and web voice commands |
| `app/safety.py` | Deterministic blocklist for drug names, doses and routes, and for certainty claims |
| `app/languages.py` | 9 languages, fixed pre-translated safety, handoff and check-in phrases |
| `app/glossary.py` | Local terms (khurpaka, गलघोंटू, ಕಾಲುಬಾಯಿ…) mapped to standard terms |
| `app/speech.py`, `app/audio.py` | STT/TTS providers with fallbacks, denoising, chunking, OGG/Opus |
| `app/geo.py` | Nearest vet hospital, outbreak clustering |
| `app/webapi.py`, `web/` | Web app API and the voice-controlled single-page app (vanilla JS + Leaflet) |

## Design decisions worth knowing

- **Safety is not left to the prompt alone.** The agent can only take the actions the code allows at each stage. Advice is impossible before the farmer confirms the read-back. Every reply passes a drug/dose/certainty filter. The sentences that matter most ("please confirm with a vet", the isolation instructions, "call 1962", the vet hospital and its phone number) are fixed strings inserted by the code, never generated.
- **Telegram has no phone numbers.** Farmers are registered from their chat id. A persistent one-tap button lets them share their phone number (so vets can tap to call) and their location (for the nearest vet and the outbreak map).
- **Bhojpuri** is understood and answered in Bhojpuri text, but transcribed and voiced with the Hindi Sarvam models, since no Bhojpuri voice exists yet.
- **Outbreak alerts** group cases by disease (three foot-and-mouth cases, not one FMD + one PPR + one anthrax), within 10 km and 7 days.
- **Model:** Claude Opus 5.5 at `medium` effort, with server-side refusal fallbacks enabled (`fallbacks: "default"`). Each turn is one structured-output call. The system prompt is cached.

## Before real farmers use it

- Have native speakers review every string in `app/languages.py` and the glossary. These are the safety-critical lines.
- Replace the **demo** vet hospital names and phone numbers in `app/seed.py` with the state animal husbandry directory.
- Add login to the web app (OTP per role), and put `/media` behind it. Right now the role picker is a demo convenience and the media URLs are open.
- Have a vet review the triage prompt (`app/agent.py`) and the red/yellow/green criteria. Then build an eval set of real, consented voice notes per language.
- Notify district officials when an outbreak alert fires (SMS or email). For now it only appears on the dashboard and in the logs.
