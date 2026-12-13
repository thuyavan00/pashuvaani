# PashuVaani architecture: how to explain it

![PashuVaani architecture](PashuVaani-architecture.png)

**One line:** "Gemini is one step. Everything around it is our code: the order of the conversation, the safety
checks, the emergency path, the vet loop and the records."

Follow the purple line from left to right.

| Box | What to say | Where it is in the code |
|---|---|---|
| **Farmer** | Sends a voice note, a photo, a location or text, in their own language. No app to install. | |
| **Chat apps** | Telegram today (live), WhatsApp code ready, and our web app. One channel layer for all of them. | `app/telegram.py`, `app/whatsapp.py`, `app/channel.py` |
| **Speech to text** | Sarvam first (built for Indian languages), then Gemini, Bhashini, Whisper if one fails. | `app/speech.py` |
| **Emergency check** | Our own word lists in 9 languages: "can't stand", "bleeding from the nose", "bloat"… If found, the case **skips the queue and the AI**: "call 1962" now, every vet and the district officer alerted. Works with the AI switched off. | `app/redflags.py` |
| **Queue** | Normal cases wait their turn, one message at a time per farmer, so replies never cross. Other farmers never wait behind each other. | `app/conversation.py` (per-farmer lock) |
| **Conversation engine** | Our code decides each step: ask (at most 2 questions + a photo) → read the facts back → advice only after a real "yes" → vet → check-in after 2 days. The AI only fills in the step it is given. | `app/conversation.py` |
| **Gemini** | Understands the farmer, picks green / yellow / red with our written rules, writes the reply in their language. Flash-Lite, with a backup model and backup keys. | `app/agent.py`, `app/gemini.py` |
| **RAG (orange box)** | 2,164 passages from 12 official manuals (DAHD, ICAR, FAO, WOAH, NDDB), searched on our server, no extra AI cost. The matching pages go into Gemini's advice, and the vet sees which PDF and page. | `app/guidelines.py` |
| **Safety check** | Every AI answer is checked before anyone hears it: no medicine names or doses, no "definitely", urgency never lower than the emergency words allow, a suspected notifiable disease never green. A bad answer is rejected and asked again; if it fails again, a vet takes it. | `app/safety.py`, `validate()` in `app/conversation.py` |
| **Doctor** | The case card goes to every vet's Telegram; the first to tap Accept takes it (5-minute window). The vet answers by voice in English. | `app/doctors.py` |
| **Voice reply** | Advice and the vet's words become a voice note in the farmer's language (Sarvam text-to-speech). Safety lines like "call 1962" are fixed text, never AI text. | `app/speech.py`, `app/languages.py` |
| **Records (grey box)** | Postgres: every case, message, photo and outcome. Drives the 2-day check-in, outbreak alerts (3 cases of one disease within 10 km in 7 days) and the dashboards. | `app/db.py`, `app/geo.py` (outbreak zones) |

## Questions they may ask

**"What happens if the AI fails?"**
The emergency check still works (no AI). Any other case still reaches a vet, marked "call the farmer". There are backup keys and a fallback model.

**"What happens if speech-to-text fails?"**
Four providers in order. If none works, the farmer is asked to say it again or type, and the vet still sees the voice note.

**"What did you build yourselves, beyond the APIs?"**
Everything except the three boxes with a provider label (Sarvam, Gemini): the conversation engine, the emergency word lists, the safety check, the guideline search, the vet loop on Telegram, the case lifecycle, the records and the dashboards.

**"How is urgency decided?"**
Fixed rules from the vet guidelines. The AI applies them, our code checks them (emergency words set a floor it cannot go below), and when unsure it goes one level up. A vet sees every case.

**"Do emergencies wait in the queue?"**
No. The emergency check sits before the queue, so an emergency never waits for other farmers or for the AI. (Honest detail: a farmer's own messages are handled one at a time, so it can wait a few seconds for that same farmer's previous message.)
