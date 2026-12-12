# PashuVaani: judging prep

How we will be judged, what they will ask, how we answer, and what to fix before the demo.
About 500 teams enter and 15 reach round 2. This guide is written to get us there and then win.

---

## 1. The scorecard at a glance

| Round | Who judges | Criterion | Weight | Our strongest proof |
|---|---|---|---|---|
| 1 | Mentors (everybody) | **Build depth** | **50%** | Code-enforced triage flow, safety filter, 4-way speech fallback, emergency words without AI, outbreak clustering |
| 1 | Mentors | **Live reliability** | 20% | 50 automated tests, AI-down fallbacks, one-scan Telegram demo |
| 1 | Mentors | **Voice-first flow** | 15% | The whole farmer journey is voice in, voice out, in 9 languages, in the app *or* in Telegram |
| 1 | Mentors | **User fit for voice** | 15% | Farmers who cannot type in their script, hands busy with animals, a time-critical problem |
| 2 | Jury (top 15) | Problem and market | 25% | Livestock is a large, under-served part of rural India, with too few vets |
| 2 | Jury | Competitive edge and adoption | 25% | Voice-native triage plus a vet loop; government 1962 and vet clinics as channels |
| 2 | Jury | Technical depth and relevance | 25% | The product does the job end to end, with safety built in code, not just prompts |
| 2 | Jury | Risks and challenges | 25% | We name the medical, AI, cost and adoption risks, and show what already handles each |

**The single most important fact:** half of round 1 is *build depth*, which means *"the logic, data and
fallbacks you built beyond the APIs"*. Every answer in round 1 should steer back to what **we** built around
Gemini and Sarvam, not to what the APIs do.

---

## 2. The 60-second story (say this first, every time)

> A small farmer's buffalo stops eating. The nearest vet is far, she cannot type in her own script, and a
> wrong guess can kill an animal worth months of income. With PashuVaani she **just talks**: in the app, or
> by sending a voice note to our chat number after scanning one QR code. PashuVaani asks at most two
> questions, **reads the facts back to her**, and then speaks its advice: how urgent it is (green, yellow or
> red), up to four safe first-aid steps, and "call 1962" when it is an emergency. The case lands on the
> vet's dashboard at once, with her own voice and an English translation. The vet can answer by voice in
> English, and she hears it in Tamil. Two days later PashuVaani checks in. If three farmers within 10 km report
> the same notifiable disease in a week, the district official sees an outbreak zone on the map.

---

## 3. Round 1: mentors

### 3.1 Build depth (50%): "What did you build beyond the APIs?"

**What to show, in this order** (each is real code; file names in brackets if they ask to see it):

1. **A conversation state machine the AI cannot skip** (`app/conversation.py`).
   Gathering → read-back → advice → 2-day check-in. The code decides which actions are *allowed* at each
   step; the AI only picks among them. At most 2 follow-up questions; advice is only possible after the
   farmer confirms the read-back.
2. **Every AI answer is checked before the farmer hears it** (`validate()` and `app/safety.py`).
   No drug names or doses (word lists in 7 scripts), no "definitely" diagnoses, a suspected reportable
   disease can never be green, at most 4 first-aid steps. A rejected answer is sent back to the AI with the
   reason; after two failures the case goes to a human.
3. **The safety lines are fixed text, not AI text** (`app/languages.py`).
   "Call 1962", "isolate the animal", "confirm with a vet" are written once per language and added by code
   according to the urgency. The AI cannot drop or reword them.
4. **Emergency signs without any AI** (`app/redflags.py`, new).
   If the AI is down, the farmer's words are checked against emergency word lists (English, Hindi, Tamil,
   plus the local-word glossary): cannot stand, bloat, bleeding, difficult birth, poisoning, snake bite... The case
   becomes red, the farmer is told to call 1962, the vet sees it first.
5. **A local-word glossary** (`app/glossary.py`).
   "khurpaka", "afara", "வயிறு உப்புசம்" are mapped to the standard terms and fed to the AI as hints, so
   dialect words are not guessed at. Pashu Sakhis can extend it.
6. **Speech built for farms** (`app/audio.py`, `app/speech.py`).
   Noise cleaning before speech-to-text (rumble, hiss, quiet speakers). Four speech-to-text providers in a
   configurable order (Gemini, Sarvam, Bhashini, Whisper), plus the phone's own transcript as a last
   resort. A confidence check: if we did not hear well, we ask again instead of guessing.
7. **Outbreak detection** (`app/geo.py`).
   3+ cases of the same reportable disease within 10 km in 7 days opens an alert zone. Nearest vet by
   distance. All our own code.
8. **Data the vet and district can act on.** Per-animal history and summaries, herd counts, notes for
   the doctor, the doctor's voice reply translated and spoken in the farmer's language, the 3D district
   view with farms, doctors and outbreak zones.
9. **Channels** (`app/telegram.py`, `app/whatsapp.py`, `app/messaging.py`, new).
   The same triage runs in the app, in Telegram (testing) and WhatsApp (production). The doctor's reply
   and the 2-day check-in reach the farmer in whichever chat app they use.
10. **Engineering basics.** Duplicate messages are ignored, one farmer's messages are handled in order,
    50 automated tests, Docker image.

**Likely questions and answers**

| They ask | We answer |
|---|---|
| "Isn't this just a Gemini wrapper?" | "Gemini is one step of ten. The flow, the safety checks, the fixed safety lines, the emergency fallback, the glossary, the noise cleaning, the outbreak clustering and the vet loop are ours. Switch Gemini off and the farmer still gets a red flag and a vet." Then **demo it** (see 3.2). |
| "What happens when the AI gives dangerous advice?" | "It never reaches the farmer. Every reply goes through a code check for drug names, doses and certainty words, in seven scripts. A failed reply is sent back to the AI to redo; twice failed goes to a vet." |
| "How do you stop hallucinated diagnoses?" | "The AI can only say *likely*; certainty words are blocked. It must read the facts back and get a yes before advising. Reportable diseases are always at least yellow and always go to the vet." |
| "What data do you have?" | "The glossary of local words, the safety word lists, the fixed safety lines in 9 languages, and every case: symptoms, urgency, location, outcome at day 2. That outcome data is what will let us measure and improve advice quality." |
| "Why two follow-up questions only?" | "Farmers drop off with long interviews, so we cap it at two questions plus a read-back, and hand over to a vet when that is not enough. The pilot will measure whether two is right." (It is a design choice, not a study result.) |
| "What if the farmer speaks a dialect?" | "Glossary hints, then speech-to-text that detects the language itself, then a read-back in her words. If we are unsure, we ask again or hand over to a human." |

### 3.2 Live reliability (20%): "Mentors use it themselves, off-script"

They will grab the phone and try to break it. Prepare for that.

**Before the demo (checklist)**
- [ ] Use a **paid or fresh Gemini key** and check **Sarvam credits**. The free Gemini tier gets "busy";
      that is our biggest live risk. Keep a second key ready.
- [ ] Create the Telegram bot (@BotFather), put the token in `.env`, restart, scan the QR from a second phone.
- [ ] Run `uv run pytest` the morning of the demo (50 tests should pass).
- [ ] Test in a noisy room and with a quiet speaker.
- [ ] Have the 3D district view already loaded (it takes a few seconds).
- [ ] Only one server may run the Telegram bot at a time (two servers would split the messages).
- [ ] Charge both phones, use a mobile hotspot as a backup network.

**What mentors will try, and what happens**

| They try | What PashuVaani does |
|---|---|
| Talk in a language we did not plan for | Speech-to-text detects it; replies in that language if supported (9 today), else Hindi/English |
| Mumble or say nothing | "I did not hear you well, please say it again" (confidence check), no guessing |
| Ask for a medicine name and dose | Blocked by the safety filter; told to ask the vet |
| Say something that is not about an animal | Handled as a plain reply, no case is opened |
| Send a photo without speaking | Waits for the voice note, or asks a question about the photo |
| Describe an emergency (bloat, cannot stand) | Red, "call 1962", vet sees it first; this works **even with the AI switched off** |
| Send the same message twice | Handled once |
| Pull the network / AI key | If the AI is only busy: "please try again in a minute". If it fails: the farmer is told a vet will call, and the case goes to the vet dashboard (red if emergency words were said) |

**Show-stopper move:** in front of them, remove the Gemini key from `.env` (or disconnect it), restart,
and say "my cow is bloated and cannot stand". It still comes back red with "call 1962", and the case is at
the top of the vet's list. This one demo answers both *build depth* and *reliability*.

### 3.3 Voice-first flow (15%): "How much of the core task runs on voice?"

- The farmer's **whole** task is voice: report, answer follow-ups, confirm the read-back, hear the advice,
  answer the day-2 check-in. Typing is optional, never needed.
- **No app needed:** scan a QR code, send a voice note on Telegram (WhatsApp in production), get a voice
  note back. This is the strongest answer for farmers who find apps too technical.
- The vet answers by **voice** in English; the farmer **hears** it in her language.
- The vet dashboard has **voice commands** ("show red cases this week", "play the last voice note").
- Only the district view is visual, on purpose: officials look at maps.

**Likely question:** "Why not a phone call (IVR)?" Answer: "Voice notes work on bad networks, can be
replayed, carry photos, and cost nothing to the farmer. A missed-call/IVR line is on our roadmap for
feature phones (see section 6)."

### 3.4 User fit for voice (15%): "A clear user, a real pain, and why voice wins"

- **User:** a small dairy farmer with 1 to 5 cows or buffaloes, goats or poultry, in a village far from a vet
  clinic. Often a woman, since women do much of the daily animal care. (Say "often", not a statistic.)
- **Pain:** a sick animal is lost income now and possibly a dead animal later. The vet is far, phones are
  busy, advice from neighbours can be wrong, and notifiable diseases spread before anyone in the district knows.
- **Why voice wins:**
  1. Many farmers cannot comfortably type in their own script; everyone can describe a sick animal aloud.
  2. Hands are busy and dirty with the animal; speaking is faster.
  3. Symptoms are described in local words ("afara", "khurpaka"); voice keeps them, a form loses them.
  4. Urgency: speaking takes seconds, a form takes minutes.
  5. Trust: hearing a human-sounding voice in your own language feels like asking a person.

---

## 4. Round 2: the jury

The jury are investors and founders (Nexus, PeakXV, Together Fund, Microsoft, Cars24, Scaler, The Product
Folks). They think in **market, moat, go-to-market and risk**. Keep the demo to 90 seconds and spend the
rest on the business.

### 4.1 Problem and market opportunity (25%)

**Numbers to use (check each one before the pitch, the sources are named):**
- India has about **536 million livestock** (20th Livestock Census, 2019, Department of Animal Husbandry
  and Dairying). *Verify the exact figure.*
- India is the **world's largest milk producer** (DAHD Basic Animal Husbandry Statistics). *Verify the
  latest year's tonnage before quoting it.*
- Tens of millions of rural households keep livestock; dairy is a main source of cash income for small farmers.
  *Find one official figure (DAHD or NDDB) and quote only that.*
- The government already runs **1962**, a toll-free number for **Mobile Veterinary Units**, which shows the
  need is recognised. *Verify how many units and states are live.*
- Vets are few for the number of animals, especially in villages. *Find a sourced vets-to-animals ratio
  (Veterinary Council of India or a parliamentary answer) before stating any number.*

> Rule: **say no number we cannot source on the spot.** Investors forgive "we are validating this" but not
> a wrong statistic.

**Questions and answers**

| They ask | We answer |
|---|---|
| "Who exactly pays?" | Three options, test in the pilot: (1) **state animal husbandry departments / 1962 operators**, who need triage and outbreak data; (2) **dairy cooperatives and milk companies**, who lose milk when animals fall sick; (3) **livestock insurers**, who want early reporting and fewer claims. Farmers use it free. |
| "How big is the market?" | Start with the bottom-up number: villages per district × farmers per village × price per farmer per year paid by the cooperative or state. Work this out once with a real cooperative's figures before the final. |
| "Why now?" | Indian-language speech AI became good and cheap in the last two years (Sarvam, Bhashini, Gemini); smartphones and chat apps reached villages; the government is building livestock data systems (1962, animal ID). |

### 4.2 Competitive edge and adoption potential (25%)

**Who else is there (check their current status before the pitch):**
- **1962 Mobile Veterinary Unit call centres:** human operators; we can be their front door (triage and
  route), not their competitor.
- **Government apps** (for example NDDB's e-GOPALA and the animal-ID / health-record systems): mostly
  records and breeding services, text and forms.
- **Agri advisory and marketplace apps** (for example DeHaat, AgroStar, Animall): crops or trading first,
  with vet advice as a side service, mostly text or call-back.
- **Private tele-vet services:** a paid call with a vet, limited by vet time.

**Our edge (the moat)**
1. **Voice-native and app-optional:** the farmer just talks, in an app or a chat app she already has.
2. **Triage, not just chat:** the farmer gets the facts read back, an urgency level and safe first aid,
   and the vet gets a ready case. That saves vet time.
3. **A vet in the loop:** the AI never replaces the vet, so vets and governments can adopt it.
4. **Data network effect:** every case adds local words, symptoms and outcomes by district. Over time this
   gives better triage and early outbreak signals that no one else has at village level.
5. **Low cost per case:** cheap AI calls, no app install, and chat-app delivery.

**Questions and answers**

| They ask | We answer |
|---|---|
| "What stops Google/Sarvam from doing this?" | "They sell the voice models; we own the farmer–vet workflow, the safety layer, the local data and the relationships with cooperatives and departments." |
| "How do you get the first 1,000 farmers?" | "Through one vet clinic or cooperative: the vet tells farmers to scan the QR on the clinic wall and the milk collection centre. Pashu Sakhis (village animal-health workers) show farmers how." |
| "Why would vets use it?" | "It saves them calls: they get the case with symptoms, location, the farmer's voice and urgency, and can answer by voice in seconds." |
| "Why WhatsApp?" | "That is where farmers already are. We tested on Telegram because the WhatsApp API is paid; the same code runs on WhatsApp Business." |

### 4.3 Technical depth and relevance (25%)

Answer with section 3.1 (build depth). Add:
- **It works end to end today:** farmer app, Telegram bot, vet dashboard, district 3D view, check-ins.
- **Safety by design:** code decides what the AI may do; fixed safety lines; no drugs or doses; a vet in
  the loop; emergencies found even without AI.
- **Built for India's conditions:** 9 languages, noisy audio, low-end phones (voice notes), chat-app
  delivery, works without the app.
- **Ready to swap providers:** speech-to-text has four providers; the AI can be Gemini or Claude; WhatsApp
  and Telegram share one channel layer.

### 4.4 Risks and challenges (25%)

Name the risks before they do, and show what already handles each one.

| Risk | What could go wrong | How we handle it (built / planned) |
|---|---|---|
| **Wrong medical advice** | A farmer acts on bad advice and the animal dies | **Built:** no drugs or doses, "likely" only, read-back before advice, fixed safety lines, vet sees every case, red cases go first. **Planned:** advice reviewed by vets in the pilot; a vet-approved first-aid library. |
| **AI or speech service fails** | No answer in a village emergency | **Built:** fallback models, 4 speech providers, emergency words without AI, case always reaches the vet. |
| **Misheard speech / dialects** | Wrong symptoms recorded | **Built:** noise cleaning, confidence check, read-back, glossary. **Planned:** grow the glossary with Pashu Sakhis per district. |
| **Adoption** | Farmers do not trust a bot | Through vets and cooperatives they already trust; a human voice in their language; no install (scan and talk). |
| **Cost at scale** | AI and voice costs per case | Cheap "lite" models, short replies (< 40 s of audio), chat apps instead of calls. Measure cost per case in the pilot. |
| **WhatsApp cost / rules** | Business messages outside 24 h are paid and need templates | Replies within 24 h of the farmer's message are free service conversations; the 2-day check-in needs an approved template. *Check Meta's current pricing for India before quoting.* |
| **Privacy and data** | Farmers' voices, locations and phone numbers | **Planned before any real pilot:** login and roles, consent at first message, data kept in India, paid AI keys whose data is not used for training. Be honest: **today there is no login.** |
| **Regulation** | Advice could be seen as practising veterinary medicine | It triages and gives first aid only, and always sends the farmer to a registered vet; we will work with a state department. |
| **Outbreak false alarms** | Panic or ignored alerts | The zone is a signal for the district official to check, not a public announcement; thresholds can be tuned. |

---

## 5. Answers we must not give

- Do **not** say "every service has a backup, so it never fails". Say "the case always reaches a vet, even
  when the AI fails".
- Do **not** say the AI "switches to Claude automatically" if Gemini fails. It does not: Claude is used only
  when no Gemini key is set. (The current pitch deck says this; fix slide 5.)
- Do **not** say "call 1962 is always added". It is added for red cases, and for yellow cases when the vet
  has no phone number saved.
- Do **not** claim pilots, partners, users or vet approval we do not have. Say "next step".
- Do **not** quote market numbers that you cannot source in the room.
- WhatsApp: say "built for WhatsApp, tested live on Telegram". The WhatsApp code is written and unit-tested
  but has not been run against Meta's servers.

---

## 6. How to improve the product for these scores

Ordered by **points gained per hour of work**. ✅ = done in this round of work.

### Round 1 (mentors)

| # | Improvement | Helps | Effort | Status |
|---|---|---|---|---|
| 1 | Telegram chat channel with a QR code (WhatsApp code ready) | Voice-first, user fit, adoption | Medium | ✅ |
| 2 | Emergency words found without AI (red + 1962) | Build depth, reliability | Small | ✅ |
| 3 | Paid / fresh AI keys and Sarvam credits for the demo | Reliability | Tiny | To do (you) |
| 4 | A **"Why this advice" panel** for the vet: which rules fired, which glossary words were found, which safety checks passed | Build depth (makes the hidden logic visible) | Small | Suggested next |
| 5 | **Offline first-aid cards**: vet-written first-aid text for the 10 most common problems, used when the AI is down instead of only "a vet will call" | Build depth, reliability | Medium | Suggested |
| 6 | A **reliability page** in the app: last 50 cases, AI time per reply, fallbacks used, red cases and vet response time | Build depth, reliability | Small | Suggested |
| 7 | Show "via Telegram / WhatsApp" on the vet's case, and a QR poster to print for clinics | Voice-first, adoption | Small | Suggested |
| 8 | Grow the glossary to Tamil/Telugu/Kannada dialect words with a Pashu Sakhi | Build depth, user fit | Medium | Suggested |

### Round 2 (jury)

| # | Improvement | Helps | Effort |
|---|---|---|---|
| 1 | Talk to **one real vet and one dairy cooperative** this week; get one quote and one letter of interest | Market, adoption, risks | Small, highest value |
| 2 | Source every number in section 4.1 and put the sources on the slide | Market | Small |
| 3 | A **cost per case** figure from real runs (AI + speech + chat) | Market, risks | Small |
| 4 | A one-slide **competition table** (section 4.2), checked against each competitor's current site | Edge | Small |
| 5 | A one-slide **risk table** (section 4.4) | Risks | Small |
| 6 | Fix the pitch deck claims listed in section 5, and add a team slide | All | Small |
| 7 | A short **pilot plan**: one district, one vet clinic, 3 months, what we measure (cases, red cases caught, vet time saved, day-2 outcomes) | Adoption | Small |
| 8 | Login, consent and data-in-India plan before any real farmer data | Risks | Medium |

---

## 7. The demo script (3 minutes)

1. **(20 s) The problem**, one sentence, then the 60-second story's first two lines.
2. **(40 s) The farmer, no app:** scan the QR on screen with a phone, send a Tamil voice note
   "my cow is not eating and has blisters in the mouth". Show the follow-up question arriving as a voice note.
   Answer it, get the read-back, say "yes", get the advice (yellow, FMD likely, isolate, see a vet).
3. **(30 s) The vet:** the case is on the dashboard with the voice note and English translation. Reply
   by voice in English; the phone receives it in Tamil.
4. **(30 s) The fallback:** AI off, "my cow is bloated and cannot stand" → red, call 1962, top of the vet list.
5. **(30 s) The district:** 3D view, fly to the outbreak zone (3 FMD cases within 10 km).
6. **(30 s) The ask:** pilot with one district / cooperative; what we need.

---

## 8. Quick reference: what is true today

- 9 languages for the farmer (Hindi, Bhojpuri, Marathi, Kannada, Tamil, Telugu, Bengali, Odia, English).
- Channels: PashuVaani app; Telegram (needs a bot token in `.env`); WhatsApp code ready (needs Meta setup).
- AI: Gemini Flash-Lite, Gemini Flash as backup model; Claude only if no Gemini key.
- Speech: Sarvam (speech-to-text and voices), Gemini, Bhashini, Whisper; phone transcript as last resort.
- Safety: drug and dose word lists, certainty words, fixed safety lines, max 2 follow-ups, read-back
  required, emergency words without AI.
- Outbreak alert: 3+ cases, same reportable disease, within 10 km, within 7 days.
- Check-in: 2 days after advice.
- Tests: 50 automated tests.
- **Not done yet:** login, consent screen, vet review of the advice, real users, sourced market numbers,
  WhatsApp run against Meta's servers.
