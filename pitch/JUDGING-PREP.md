# PashuVaani: judging prep

How we will be judged, what they will ask, how we answer, and what to do before the demo.
About 500 teams enter and 15 reach round 2. **The pitch itself is 2 minutes** (script in section 7); everything
else here is for the questions afterwards, where we can go as deep as they want.

Updated 2026-12-13 for: Telegram language choice and spoken welcome, voice-only replies, the photo request,
backup API keys, Sarvam-first speech, the farmer's own QR code, voice control of the whole app, the
official guideline library, the hard challenges (buyers, busy vets, silent doctors, districts) in 4.5, and
**doctors on Telegram**: cases offered to every doctor, first to accept takes it, a 5-minute time limit (13).

---

## 1. The scorecard at a glance

| Round | Who judges | Criterion | Weight | Our strongest proof |
|---|---|---|---|---|
| 1 | Mentors | **Build depth** | **50%** | Code-enforced triage flow, safety filter, emergency words without AI, backup keys, voice control parser, outbreak clustering |
| 1 | Mentors | **Live reliability** | 20% | 232 automated tests, AI-down fallbacks, backup keys, one-scan Telegram demo |
| 1 | Mentors | **Voice-first flow** | 15% | Voice in, voice out in Telegram and the app, and now the **whole app can be driven by voice** |
| 1 | Mentors | **User fit for voice** | 15% | Farmers who cannot type in their script, hands busy with animals, a time-critical problem |
| 2 | Jury (top 15) | Problem and market | 25% | 535.78 million livestock, India the largest milk producer, too few vets in villages |
| 2 | Jury | Competitive edge and adoption | 25% | Voice-native triage in a chat app plus a vet loop; vet clinics and cooperatives as channels |
| 2 | Jury | Technical depth and relevance | 25% | End to end today, with safety built in code, not just prompts |
| 2 | Jury | Risks and challenges | 25% | We name the medical, AI, cost, privacy and adoption risks, and show what handles each |

**The single most important fact:** half of round 1 is *build depth*, meaning *"the logic, data and fallbacks
you built beyond the APIs"*. Every answer in round 1 should steer back to what **we** built around Gemini and
Sarvam, not to what the APIs do.

---

## 2. The 30-second story (say this when anyone asks "what is it?")

> A small farmer's cow stops eating. The vet is far, and she cannot type in her own script. She scans one
> QR code, picks Tamil, and **just talks**. PashuVaani asks at most two questions, asks for a photo, reads the
> facts back, and answers **by voice**: how urgent it is, up to four safe first-aid steps, and "call 1962" in
> an emergency. The vet sees the case at once in English, answers by voice, and she hears it in Tamil. If
> three farmers near each other report the same disease in a week, the district sees an outbreak zone.

---

## 3. Round 1: mentors

### 3.1 Build depth (50%): "What did you build beyond the APIs?"

**What to show, in this order** (each is real code; file names in brackets if they ask to see it):

1. **A conversation state machine the AI cannot skip** (`app/conversation.py`).
   Gathering → photo request → read-back → advice → 2-day check-in. The code decides which actions are
   *allowed* at each step; the AI only picks among them. At most 2 follow-up questions; advice only after
   the farmer confirms the read-back.
2. **Every AI answer is checked before the farmer hears it** (`validate()` and `app/safety.py`).
   No drug names or doses (word lists in 7 scripts), no "definitely" diagnoses, a suspected reportable
   disease can never be green, at most 4 first-aid steps. A rejected answer is sent back to the AI with the
   reason; after two failures the case goes to a human.
3. **The safety lines are fixed text, not AI text** (`app/languages.py`).
   "Call 1962", "isolate the animal", "confirm with a vet" are written once per language and added by code
   according to the urgency. The AI cannot drop or reword them.
4. **Emergency signs without any AI** (`app/redflags.py`).
   If the AI is down, the farmer's words are checked against emergency word lists (English, Hindi, Tamil,
   plus the local-word glossary): cannot stand, bloat, bleeding, difficult birth, poisoning, snake bite. The
   case becomes red, the farmer is told to call 1962, the vet sees it first.
5. **A photo before the summary** (`app/conversation.py`). Before reading the facts back, PashuVaani asks
   once for a photo of the sick part. It never asks in an emergency, so nothing delays "call 1962".
6. **A local-word glossary** (`app/glossary.py`). "khurpaka", "afara", "வயிறு உப்புசம்" are mapped to standard
   terms and given to the AI as hints, so dialect words are not guessed at.
7. **Speech built for farms** (`app/audio.py`, `app/speech.py`). Noise cleaning before speech-to-text.
   Four providers in order: **Sarvam first** (trained on Indian languages), then Gemini, Bhashini, Whisper,
   and the phone's own transcript as a last resort. A confidence check: if we did not hear well, we ask again.
8. **Backup keys** (`app/config.py`, `app/gemini.py`, `app/speech.py`). Up to three Gemini and three Sarvam
   keys. When one is refused, out of credit or rate-limited, the next is used in the same request.
9. **Voice control of the whole app** (`app/webapi.py`, `web/app.js`, new). One tap, then talk. Short
   commands ("back", "பின்னால்", "बस") and the names of buttons on screen are matched **on our server without
   the AI**, so they are fast and still work when Gemini is busy. Anything else goes to Gemini, which picks
   from the buttons actually on screen. Buttons that cannot be undone (close a case) wait for a spoken "yes".
   A farmer can never open another farmer's records by voice.
10. **Outbreak detection** (`app/geo.py`). 3+ cases of the same reportable disease within 10 km in 7 days
    opens an alert zone. Nearest vet by distance. All our own code.
11. **Channels** (`app/telegram.py`, `app/whatsapp.py`, `app/messaging.py`). The same triage runs in the
    app, in Telegram (testing) and WhatsApp (production). Each farmer's own QR code links their Telegram to
    their profile, so the doctor sees one farmer, whatever they use.
12. **Engineering basics.** Duplicate messages are ignored, one farmer's messages are handled in order,
    232 automated tests, Docker image.
13. **Doctors on Telegram, like a delivery app** (`app/doctors.py`, new). A doctor scans the QR code in their
    Doctor tab. Each finished case goes to every linked doctor as a short card with Accept / Pass and a
    5-minute timer. Only the first accept wins (one database update that succeeds once); the other cards
    change to "Taken by Dr X", and a doctor who tries later is told so. No accept in time: a red case tells the
    farmer by voice to call 1962 now; a yellow case tells them the doctors are busy. After accepting, the
    doctor gets the full case and simply talks: a voice note in English becomes a Tamil voice note for the
    farmer, and the farmer's answers come back in English.

**Likely questions and answers**

| They ask | We answer |
|---|---|
| "Isn't this just a Gemini wrapper?" | "Gemini is one step of twelve. The flow, the safety checks, the fixed safety lines, the emergency fallback, the glossary, the noise cleaning, the backup keys, the voice-command matching, the outbreak clustering and the vet loop are ours. Switch Gemini off and the farmer still gets a red flag and a vet." Then **demo it** (3.2). |
| "What happens when the AI gives dangerous advice?" | "It never reaches the farmer. Every reply goes through a code check for drug names, doses and certainty words, in seven scripts. A failed reply is sent back to redo; twice failed goes to a vet." |
| "How do you stop hallucinated diagnoses?" | "The AI can only say *likely*; certainty words are blocked. It must read the facts back and get a yes before advising. Reportable diseases are always at least yellow and always go to the vet." |
| "Where does the advice come from?" | "Today: the AI's answer, held inside our safety rules. Next: we have collected 12 official guides (NDDB's farmer handbook and home-remedy brochure, FAO's dairy and first-aid manuals, the national foot-and-mouth programme). The advice will be pulled from those, and the vet will see which guide it came from." **Only say "it already uses them" once the retrieval is built and tested.** |
| "Why ask for a photo?" | "Mouth blisters, skin lumps and wounds are easier to judge from a picture, and the vet gets it too. We ask once, never in an emergency." |
| "What data do you have?" | "The glossary, the safety word lists, the fixed safety lines in 9 languages, and every case: symptoms, urgency, location, outcome at day 2. That outcome data lets us measure advice quality." |
| "Why two follow-up questions only?" | "Farmers drop off in long interviews, so two questions, a photo and a read-back, then a vet. The pilot will measure whether two is right." (A design choice, not a study result.) |
| "What if the farmer speaks a dialect?" | "Glossary hints, Indian-language speech-to-text that detects the language, then a read-back in her words. If unsure, we ask again or hand over to a human." |

### 3.2 Live reliability (20%): "Mentors use it themselves, off-script"

**Before the demo (checklist)**
- [ ] Put **backup keys** in `.env` (`GEMINI_API_KEY_2`, `_3`, `SARVAM_API_KEY_2`, `_3`) and check Sarvam credits.
- [ ] Restart the server after any `.env` change.
- [ ] Run `uv run pytest` the morning of the demo (232 tests should pass).
- [ ] **Telegram:** scan the farmer's QR from a second phone, tap Start, choose Tamil, hear the welcome, send a
      voice note, check the reply time. Only one server may run the bot at a time.
- [ ] **Voice control with a real microphone:** tap "Voice control", say "my animals", "read this", "back",
      "stop". (So far it was tested by typing commands; the microphone loop has not been tried live.)
- [ ] **Doctor on Telegram (needs three Telegram accounts):** the farmer's phone, doctor A, doctor B. A scans
  the QR in `#/doctor/1/telegram`, B in `#/doctor/2/telegram`. Farmer reports a case → both get the card → A
  accepts → B's card says "Taken" and B's "accept" is told who has it → A sends an English voice note → the
  farmer hears it in Tamil. For the timer, set `OFFER_TIMEOUT_SECONDS=60` in `.env` and restart.
- [ ] Test in a noisy room and with a quiet speaker.
- [ ] Have the 3D district view already loaded (it takes a few seconds).
- [ ] Charge both phones; mobile hotspot as a backup network.

**What mentors will try, and what happens**

| They try | What PashuVaani does |
|---|---|
| Talk in a language we did not plan for | Speech-to-text detects it; replies in that language if supported (9 in the app; Tamil and Hindi on Telegram's first screen), else Hindi/English |
| Mumble or say nothing | "I did not hear you well, please say it again", no guessing |
| Ask for a medicine name and dose | Blocked by the safety filter; told to ask the vet |
| Describe an emergency (bloat, cannot stand) | Red, "call 1962", vet sees it first, no photo request; works **even with the AI off** |
| Send the same message twice | Handled once |
| Pull the AI key | Backup key takes over. With no key left: emergency words still make it red, and the case still reaches the vet |
| Ask for the answer in writing on Telegram | "📝 Show as text" under the voice note, or `/text` |
| Drive the app by voice: "open my cases", "back", "read this" | Done in their language; "close the case" asks "are you sure?" first |

**Show-stopper move:** remove the Gemini keys, restart, and say "my cow is bloated and cannot stand". It
still comes back red with "call 1962", and the case is at the top of the vet's list.

### 3.3 Voice-first flow (15%): "How much of the core task runs on voice?"

- The farmer's **whole** task is voice: choose a language, report, answer follow-ups, confirm the read-back,
  hear the advice, answer the day-2 check-in. Typing is never needed.
- **No app needed:** scan a QR, send a voice note on Telegram (WhatsApp in production), get a voice note back.
  Text only when the farmer asks for it, for example to show the vet clinic.
- The vet answers by **voice** in English; the farmer **hears** it in her language.
- **The whole app is voice-controllable**, for all three roles: one tap, then talk; it listens again after
  each answer until you say "stop". Short commands work in English, Hindi and Tamil without the AI.

**Likely questions**

| They ask | We answer |
|---|---|
| "Why not a phone call (IVR)?" | "Voice notes work on bad networks, can be replayed, carry photos and cost the farmer nothing. A missed-call line for feature phones is on the roadmap." |
| "Is it always listening?" | "No wake word, on purpose: it listens only after you tap, stops by itself when you stop talking, and turns off after two silences or when you say stop. That keeps private talk private." |
| "What if it mishears a command?" | "It shows and says what it heard. Anything that cannot be undone asks 'are you sure?' first. On the farmer's chat, a sentence that sounds like a command is never sent to the vet as a symptom." |

### 3.4 User fit for voice (15%)

- **User:** a small dairy farmer with 1 to 5 cows or buffaloes, goats or poultry, far from a vet clinic. Often a
  woman, since women do much of the daily animal care. (Say "often", not a statistic.)
- **Pain:** a sick animal is lost income now and possibly a dead animal later; the vet is far; neighbours'
  advice can be wrong; notifiable diseases spread before the district knows.
- **Why voice wins:** many cannot comfortably type in their own script; hands are busy with the animal;
  local symptom words survive in voice and get lost in forms; speaking takes seconds; hearing your own
  language feels like asking a person.

---

## 4. Round 2: the jury

The jury are investors and founders. They think in **market, moat, go-to-market and risk**. The 2-minute pitch
covers each in one slide; use the questions below to go deeper.

### 4.1 Problem and market opportunity (25%)

**Numbers we can source in the room** (from ICAR's "Animal Husbandry" note, which cites the original data):
- **535.78 million livestock** in India (20th Livestock Census, 2019, DAHD), of which **192.49 million cattle**
  and **109.85 million buffaloes**.
- India is the **largest milk producer, about 24% of world milk** (FAOSTAT, 2021-22), **221 million tonnes**
  in 2021-22.
- The government already runs **1962**, a toll-free number for Mobile Veterinary Units: the need is recognised.
  *Check how many units and states are live before quoting a number.*

> Rule: **say no number we cannot source on the spot.** Never quote a vets-to-animals ratio unless you have the
> source with you.

| They ask | We answer |
|---|---|
| "Who exactly pays?" | Free for farmers. Test three payers in the pilot: (1) **state animal husbandry departments and 1962 operators**, for triage and outbreak data; (2) **dairy cooperatives and milk companies**, who lose milk when animals fall sick; (3) **livestock insurers**, who want early reporting. |
| "How big is the market?" | Bottom-up: farmers per district × price per farmer per year paid by the cooperative or state. Work it out with one real cooperative's figures before the final. |
| "Why now?" | Indian-language speech AI became good and cheap in the last two years (Sarvam, Bhashini, Gemini); smartphones and chat apps reached villages; the government is building livestock systems (1962, animal ID). |

### 4.2 Competitive edge and adoption potential (25%)

**Who else is there (check their current sites before the pitch):**
- **1962 call centres:** human operators. We can be their front door (triage and routing), not their rival.
- **Government apps** (for example NDDB's e-GOPALA): mostly records and breeding services, text and forms.
- **Agri advisory and marketplace apps** (for example DeHaat, AgroStar, Animall): crops or trading first, vet
  advice on the side, mostly text or call-back.
- **Private tele-vet services:** a paid call with a vet, limited by vet time.

**Our edge:** voice-native and app-optional; triage with a ready case for the vet, not just chat; a vet in
the loop, so vets and governments can adopt it; a data network effect (local words, symptoms and outcomes by
district); low cost per case.

| They ask | We answer |
|---|---|
| "What stops Google or Sarvam from doing this?" | "They sell voice models; we own the farmer–vet workflow, the safety layer, the local data and the relationships with clinics and cooperatives." |
| "How do you get the first 1,000 farmers?" | "Through one vet clinic and its milk collection centres: a QR poster on the wall. Each farmer's QR links their chat to their profile, so the vet sees the whole history." |
| "Why would vets use it?" | "It saves calls: the case arrives with symptoms, photo, location, the farmer's voice and urgency, and they can answer by voice in seconds." |
| "Why WhatsApp, and why Telegram now?" | "Farmers are on WhatsApp. Its API is paid, so we test on Telegram; the same code has a WhatsApp channel ready." |

### 4.3 Technical depth and relevance (25%)

Answer with section 3.1. Add: it works end to end today (app, Telegram bot, vet dashboard, district 3D view,
check-ins, voice control); safety by design; built for India's conditions (9 languages built in, Tamil and English tested live, noisy audio, voice
notes on low-end phones); ready to swap providers (four speech providers, backup keys, one channel layer for
Telegram and WhatsApp).

### 4.4 Risks and challenges (25%)

| Risk | What could go wrong | How we handle it (built / planned) |
|---|---|---|
| **Wrong medical advice** | A farmer acts on bad advice | **Built:** no drugs or doses, "likely" only, read-back before advice, fixed safety lines, vet sees every case. **Planned:** advice from official guides with sources shown, reviewed by vets in the pilot. |
| **AI or speech service fails** | No answer in an emergency | **Built:** backup keys, fallback model, four speech providers, emergency words without AI, the case always reaches the vet. |
| **Misheard speech or dialects** | Wrong symptoms | **Built:** noise cleaning, Indian-language speech-to-text first, confidence check, read-back, glossary. |
| **Voice command misheard** | The app does the wrong thing | **Built:** says what it heard; "are you sure?" before anything that cannot be undone; a farmer can only open their own records. |
| **Adoption** | Farmers do not trust a bot | Through vets and cooperatives they trust; a human voice in their language; no install. |
| **Cost at scale** | AI and voice cost per case | "Lite" models, short replies, chat apps instead of calls. Measure cost per case in the pilot. |
| **WhatsApp cost and rules** | Messages after 24 h are paid and need templates | Replies within 24 h are free service conversations; the 2-day check-in needs an approved template. *Check Meta's current India pricing before quoting.* |
| **Privacy** | Farmers' voices, locations, phone numbers | **Planned before any real pilot:** login and roles, consent at first message, data kept in India, paid AI keys whose data is not used for training. Be honest: **today there is no login.** |
| **Regulation** | Advice seen as practising veterinary medicine | Triage and first aid only, always pointing to a registered vet; work with a state department. |
| **Outbreak false alarms** | Panic or ignored alerts | A signal for the district official to check, not a public announcement; thresholds can be tuned. |

### 4.5 The hard challenges: buyers, busy vets, silent doctors, districts

Expect these from investors. The strongest one is **"the vet is already busy, why would he sit on his
phone?"** The honest answer: in our design he mostly does not have to, and in the pilot he should not be the
first reader at all.

#### Who could pay, apart from government

| Buyer | What they get | Why they would pay | The catch |
|---|---|---|---|
| **Dairy cooperatives and private dairies** | Healthier herds, steadier milk at their collection centres, early warning of disease in their area | A sick or dry cow is milk they do not collect; many already employ field vets and pay for visits | **Strongest buyer.** They also give us distribution: the farmer visits the milk centre every day, so the QR poster goes there |
| **Livestock insurers** | Early, timestamped reports with photo, voice and location; fewer surprise claims | Claims need proof; early care means fewer deaths | Slow to buy; they may want us to verify deaths, which is not our job |
| **NGOs and CSR programmes** (for example groups running Pashu Sakhi programmes) | A tool for their village animal-health workers, plus impact data | They already fund livestock-livelihood projects | Grant money: good for a pilot, not a business |
| **Feed and mineral companies** | Reach to farmers, anonymous data on what problems occur where | Marketing budget | **Conflict of interest.** Rule: sponsors never influence advice, and no farmer data is sold |
| **Animal medicine companies** | Same | Same | **Avoid at the start.** We block medicine names on purpose; their money breaks that promise |
| **Banks and microfinance doing cattle loans** | A healthier, tracked animal behind the loan | Loan risk | A later idea, not a pilot buyer |
| **Private vets and vet clinics** | Paid visits: ready cases nearby | More patients, less phone time per case | They may want the farmer's number; fine only if the farmer agrees |

**One line:** "Free for farmers. First payer: dairy cooperatives, because a sick cow is lost milk for them and
their milk centre is our distribution. Then insurers and CSR programmes. We will not take money from medicine
sellers: neutral advice is the product."

> Check each company's current programmes before naming one on stage. "A dairy cooperative like the one in
> your district" is safer than a name.

#### "The vet is busy. Why would he sit on his phone?"

1. **The vet is not in the critical path.** The farmer gets first aid and an urgency level from PashuVaani at
   once, without the vet. Green (home care) cases need nothing from him.
2. **It replaces calls he already gets.** Today farmers phone him at any hour with "my cow is not well" and no
   details. With PashuVaani he sees a list sorted by urgency, with symptoms, photo, location and the farmer's
   voice, and replies by voice in seconds. Less phone time, not more.
3. **He chooses, from his phone.** New cases arrive on Telegram as a short card, like a delivery app: he
   taps Accept only when he can take it, and answers with a voice note. If he can't, another doctor takes it.
4. **The first reader should not be the vet.** In the pilot the queue goes to a **paravet, livestock
   inspector, Pashu Sakhi or 1962 operator**, who handles routine cases and passes only red and doubtful
   yellow cases to the vet. That is how the field already works; we make it faster. *(Today the app sends cases
   straight to one doctor: routing through a paravet first is the pilot plan, not built yet.)*
5. **What is in it for him.** Government vet: the case record is written for him, and red cases reach him
   before they become deaths he is blamed for. Cooperative or private vet: cases become paid visits.

**Trade-off to admit:** if no vet engages, PashuVaani is "safe first aid plus call 1962". That still helps,
but it is half the product. So the pilot starts with **one vet who wants it**, not a top-down order.

#### "What if the doctor does not respond?"

**This is built now** (`app/doctors.py`):
- The farmer already has the first-aid advice before any doctor is involved.
- The case goes to **every doctor linked on Telegram** at once, not one. The first to tap Accept takes it;
  the others see "Taken by Dr X", and a doctor who tries later is told "Dr X is already working on it".
- **5-minute time limit.** Nobody accepts: a **red** case tells the farmer by voice, in their language, to call
  1962 (animal ambulance) now, with the nearest vet's number if we have it. A **yellow** case tells them
  honestly that the doctors are busy, the case is on their list, and to call 1962 if it gets worse.
- The case stays open after the time limit, so a doctor can still accept it later; the farmer is then told
  which doctor is on it.
- After 2 days PashuVaani checks in by itself; "worse" sends the case to the doctors again.

**Still to do:** a different time limit per urgency (today one limit for all), a reminder before it runs out,
routing to the 1962 operator's own phone, and a response-time dashboard for the district office.

**One line:** "The farmer never waits on a doctor for first aid. The case goes to every doctor at once; the first
to accept takes it. If nobody accepts in 5 minutes, an urgent case is told to call 1962 straight away."

#### The district official

| Challenge | Answer |
|---|---|
| **False alarms**: three farmers saying "blisters" is not confirmed foot-and-mouth disease | The zone is a signal to send someone to take samples, not a declaration. The value is days of warning, not a diagnosis |
| **Only app users are counted**: quiet areas may just be areas without users | True. The map shows "reports from PashuVaani users", not how common the disease is. Coverage grows with users |
| **Officials may not want outbreaks on record** | Real risk. Show the signal to the disease-control team whose job is to act, and frame it as "caught early" |
| **Will they open a dashboard?** | Probably not every day. Send the alert to them (SMS or WhatsApp) instead of waiting for them to look |

#### Where it works, and where it will not

**Works best:** dairy clusters with a cooperative milk centre (a daily meeting point, a payer, field vets);
farmers with a basic smartphone who speak Tamil or Hindi; common, recognisable problems (bloat, foot-and-mouth,
lumpy skin, mastitis, calving trouble, wounds, poisoning); places with some vet or paravet network.

**Will not work well, and we say so:**
- **Feature phones or no smartphone**, often the oldest and poorest farmers. A missed-call phone line is on the
  roadmap; until then they are not covered.
- **No mobile data.** Voice notes need some network; nothing works fully offline.
- **No vet in reach at all.** Then it is first aid only.
- **Problems that need a hands-on exam** (lameness, internal or fertility problems): a voice note and a photo
  are not enough, so these go to the vet.
- **Farmers who want a medicine name.** We refuse, they go to the drug shop, and we may lose them. This is the
  biggest product trade-off.
- **Large commercial farms**: they have their own vets.
- **Telegram**: farmers do not really use it. It is our test channel; real use needs WhatsApp, which costs money.

#### The core trade-offs

| We chose | We give up | Why it is right for now |
|---|---|---|
| No medicine names or doses | The farmer's first wish | Safety and the law: a vet must prescribe |
| At most 2 questions | Diagnostic detail | Farmers drop off; the vet gets the rest |
| A vet in the loop | Scale (vets are few) | Trust and adoption; paravets take the routine cases |
| Free for farmers | Direct revenue | Adoption; payers are dairies, insurers and programmes |
| WhatsApp in production | Cost per message | That is where farmers are |
| AI triage | Some wrong urgency calls | Safety checks, read-back, the vet sees every case, the day-2 check-in catches misses |
| Collecting voice, photo and location | Privacy risk | Needed for care; consent, data kept in India, no selling (not built yet: no login today) |

#### Five hard questions, short answers

| They ask | We answer |
|---|---|
| "Isn't this replacing vets?" | "No. It triages so vets see the right animal first. Every case goes to a vet." |
| "Who is liable if a cow dies?" | "We give first aid only, never a prescription, and always point to a registered vet. In the pilot, vets review the advice rules." |
| "Why would a busy vet use this?" | "He gets a short card on his phone, like a delivery app, and accepts only when he can. He answers with a voice note; the farmer hears it in Tamil." |
| "What if nobody answers the farmer?" | "First aid is instant. The case goes to every doctor at once; if nobody accepts in 5 minutes, an urgent case is told to call 1962 right away. That is built." |
| "What if two doctors accept?" | "Only the first one gets it: the other is told who has it. It is one database update that can only succeed once." |
| "Who pays?" | "Dairy cooperatives first: a sick cow is lost milk for them, and their milk centre is our distribution." |

### 4.6 The life of a case

**One case = one animal, one problem.** Every case has its own number (#23), shown with the animal's name ("#23 · Lakshmi, cow") to the farmer, the doctor, the officer and the dashboard.

```
NEW ─► ASKING ─► CONFIRMING ─► ADVISED ─► WITH DOCTOR ─► CLOSED
        (questions)  ("is this right?")  (offered to all    (one doctor,
                                          doctors, 5 min)    two-way chat)

 └─ emergency words ─► EMERGENCY ─► WITH DOCTOR / OFFICER ─► CLOSED
                       (no read-back: officer + doctors alerted at once)
```

| Stage | Who is in charge | What happens |
|---|---|---|
| Asking | PashuVaani | Up to 2 questions, then asks once for a photo |
| Confirming | PashuVaani | Reads the facts back; advice only after a real "yes" |
| Emergency | Officer + doctors | Skips the read-back; farmer told to call 1962 and that help is coming |
| Advised | PashuVaani → doctors | First aid given; the case card goes to every doctor; first to accept takes it |
| With doctor | One doctor | Doctor and farmer talk by voice, each in their own language |
| Closed | Nobody | Never reopened; the same animal sick again is a new, linked case |

**A case ends when:** the doctor closes it (recovered / referred / died), or the farmer says "better" at the 48-hour check-in, or 7 days pass with no message.

**Several cases at once.** A farmer can have Ashwini with a doctor and Lakshmi just starting. If a message names a different animal, PashuVaani asks "Ashwini, or a new animal?" with two buttons. A doctor with two cases sees every message labelled with its case number, and answers a specific case with Telegram's Reply.

> **Status:** all of this is built and covered by tests: the stages, the 5-minute offer, first-accept-wins, the emergency path, closing with a reason, the 7-day auto-close, the "which animal?" question, and answering a case with Reply. One limit: if the server restarts between the "which animal?" question and the farmer's tap, the farmer has to send the message again.

### 4.7 How it knows it is an emergency

PashuVaani does not trust the AI alone. Our own word lists, in all 9 languages (romanised Hindi too, like "khadi nahi ho rahi"; tested live in Tamil and English, the rest by automated tests), check what the farmer said **before** the AI answers. If the AI is down, these still work.

| Always an emergency (red) | Examples |
|---|---|
| Cannot stand | "collapsed", "fell down", "खड़ी नहीं हो रही", "எழுந்து நிற்க முடியவில்லை" |
| Breathing trouble | "gasping", "breathing hard", "सांस नहीं ले पा रही" |
| Bleeding from nose or mouth | "blood from her nose", "नाक से खून", "மூக்கில் இரத்தம்" |
| Difficult birth | "calf is stuck", "बच्चा फंस गया", "கன்று சிக்கி" |
| Poisoning | "pesticide", "ate urea", "जहर", "விஷம்" |
| Convulsions | "having fits", "दौरे", "வலிப்பு" |
| Snake bite | "सांप ने काटा", "பாம்பு கடித்தது" |

| At least "see a doctor" (yellow) | Why not always red |
|---|---|
| Bloat, other bleeding, sudden deaths | Can be mild (a scratch, slight bloat); red if the AI agrees or the AI is down |

- **The AI cannot overrule it:** if the farmer's words are red, an AI answer of "green" is rejected and asked again.
- **"No" is understood:** "there is no bleeding" or "not bloated" does not count.
- **Reportable diseases** (foot-and-mouth, lumpy skin, bird flu, PPR, anthrax) are spotted separately: "keep the animal apart", and they feed the outbreak alerts.
- **Honest limit:** the lists were written by us, not yet reviewed by a vet or native speakers of every language. That review is part of the pilot.

---

## 5. Answers we must not give

- Do **not** say "every service has a backup, so it never fails". Say "the case always reaches a vet, even when
  the AI fails".
- Do **not** say the app "switches to Claude automatically". Claude is used only when no Gemini key is set.
  (The new deck no longer says this.)
- Do **not** say "call 1962 is always added". It is added for red cases, and for yellow cases when the vet has no
  phone number saved.
- Do **not** say the advice "comes from government guidelines" or "uses RAG" until that retrieval is built and
  tested. Today say "we have collected the guides; the advice will be pulled from them next".
- Do **not** call it a wake word or "always listening". It is "tap once, then talk".
- Do **not** quote a reply time we have not measured. The fix should bring a Telegram voice reply to about 6–8
  seconds; time it on the real phone and quote that.
- Do **not** claim pilots, partners, users or vet approval we do not have. Say "next step".
- WhatsApp: "built for WhatsApp, tested live on Telegram". The WhatsApp code is unit-tested, not run against Meta.
- Translations were made by AI and checked by script, not by native speakers.

---

## 6. What to improve next

### Round 1 (mentors)

| # | Improvement | Helps | Effort | Status |
|---|---|---|---|---|
| 1 | Telegram channel with a per-farmer QR code, language choice, spoken welcome | Voice-first, user fit | Medium | ✅ |
| 2 | Emergency words found without AI | Build depth, reliability | Small | ✅ |
| 3 | Backup API keys with automatic switching | Reliability | Small | ✅ code; **fill in the keys** |
| 4 | Voice control of the whole app | Voice-first, build depth | Medium | ✅ (test with a real mic) |
| 5 | Photo before the summary | Build depth, user fit | Small | ✅ |
| 6 | Advice pulled from the 12 official guides, with the source shown to the vet | Build depth, risks | Medium | In progress (guides downloaded) |
| 7 | A "why this advice" panel for the vet: rules fired, glossary words found, checks passed | Build depth | Small | Suggested |
| 8 | A reliability page: AI time per reply, fallbacks used, keys switched | Reliability | Small | Suggested |
| 9 | **Doctors on Telegram**: case offered to every doctor, first to accept takes it, 5-minute limit, 1962 for red cases, voice replies translated for the farmer | Risks, adoption, voice-first | Medium | ✅ (test on two real phones) |
| 10 | **Paravet queue**: a paravet or 1962 operator reads cases first, the vet gets only red and doubtful ones | Adoption | Medium | Suggested |
| 11 | **Outbreak alert sent** to the district official (SMS / WhatsApp), not only shown on the map | Adoption | Small | Suggested |

### Round 2 (jury)

| # | Improvement | Helps | Effort |
|---|---|---|---|
| 1 | Talk to **one real vet and one dairy cooperative**; get one quote and one letter of interest | Market, adoption | Small, highest value |
| 2 | A **cost per case** figure from real runs | Market, risks | Small |
| 3 | Check each competitor's current site | Edge | Small |
| 4 | A team slide, if the format allows | All | Small |
| 5 | Login, consent and data-in-India plan | Risks | Medium |

---

## 7. The 2-minute pitch script

Six slides, about 20 seconds each. Rehearse with a timer; cut words, not slides.

| Time | Slide | Say |
|---|---|---|
| 0:00–0:10 | 1 · Title | "PashuVaani is a vet helpline you just talk to. A farmer speaks about a sick animal in their own language; we ask, advise by voice, and hand the case to a government vet." |
| 0:10–0:30 | 2 · Problem | "India has 536 million livestock and makes a quarter of the world's milk. But when a small farmer's cow falls sick, the vet is far, she can't type in her script, and a wrong guess costs months of income." |
| 0:30–1:00 | 3 · Solution | "She scans one QR code and picks Tamil. She sends a voice note. PashuVaani asks two questions, asks for a photo, reads the facts back, and answers by voice: how urgent, safe first aid, call 1962 if it's an emergency. The vet sees it in English, replies by voice, and she hears it in Tamil. And the whole app can be driven by voice." *(If allowed: play a 10-second clip of the Telegram voice reply here.)* |
| 1:00–1:25 | 4 · Built beyond the AI | "The AI is one step. Our code decides each step, blocks medicine names and doses, and catches emergencies even with the AI switched off. Backup keys and four speech providers keep it up. 232 automated tests." |
| 1:25–1:45 | 5 · Edge and spread | "Others offer forms or a paid call. We give voice triage in a chat app farmers already use, with the vet in the loop. Free for farmers; paid by state departments and dairy cooperatives; spread by a QR poster in the vet clinic." |
| 1:45–2:00 | 6 · Ask | "We want to pilot in Kanchipuram with one vet hospital, with advice grounded in official guidelines and reviewed by vets. We need a district or cooperative partner. Thank you." |

**If the format allows a live demo instead of slide 3:** scan → Tamil → voice note "my cow is not eating
and has blisters in the mouth" → follow-up arrives as voice → vet dashboard shows it in English. Keep the
Telegram chat already open; do not rely on the room's Wi-Fi. Add the doctor's phone: the case card arrives, tap
Accept, send a short English voice note, and play the Tamil voice note on the farmer's phone.

---

## 7b. "On what basis is a case green, yellow or red?"

Short answer: **"Fixed rules, taken from the vet guidelines. The AI applies them, our code checks it, and when in
doubt it goes one level up. A vet always sees the case."**

| Level | Means | Signs (examples) |
|---|---|---|
| 🟢 Green | Watch at home, PashuVaani checks in after 2 days | Eating and drinking normally; a small wound, mild cough, slightly less milk for a day |
| 🟡 Yellow | See a vet within 24 hours | Fever (hot ears or body), not eating for over a day, udder swelling or bad milk, limping with swelling, diarrhoea over a day, a suspected infectious or reportable disease in an animal that is still stable |
| 🔴 Red | Emergency now, call 1962, doctors alerted | Cannot stand, severe bloat, difficult birth over an hour, heavy bleeding, bleeding from nose or mouth, fits, choking, poisoning, snake bite, sudden death in the herd, many animals sick at once |

What decides between green and yellow is mostly three questions PashuVaani asks: **is the animal eating, how many
days, is there fever.** Eating, one day, no fever: green. Not eating for over a day, or fever: yellow.

What the code enforces (`app/conversation.py` `validate`, `app/redflags.py`), whatever the AI says:
- Emergency words in the farmer's own words set the lowest level: 7 signs are always red; bloat, other bleeding
  and sudden deaths can never be green.
- A suspected reportable disease (foot-and-mouth, lumpy skin, PPR, bird flu, anthrax) can never be green.
- An AI answer that breaks these is rejected and asked again; if it still fails, the case goes to a vet as yellow.
- The AI is told: between two levels, choose the more urgent one.
- If it cannot tell, it does not guess: "I am not fully sure, I am connecting you to a vet", at least yellow.

If asked "did a vet set these rules?": "They come from the official guidelines we collected (DAHD, ICAR, FAO,
WOAH). A vet reviewing them is our next step."

## 8. Quick reference: what is true today

- 9 languages built into the app (Hindi, Bhojpuri, Marathi, Kannada, Tamil, Telugu, Bengali, Odia, English);
  Telegram's first screen offers Tamil and Hindi. **Tested live end-to-end in Tamil and English only** (our team's
  languages); the other 7 have the emergency words and fixed safety lines written in, and are checked by automated
  tests. Say exactly this if asked: "Tested end-to-end in Tamil and English. Hindi and 6 more are built in, with
  the emergency words and safety lines in each, and checked by automated tests."
- Channels: the app; Telegram (@pashuvaani_whatsapp_bot, long polling); WhatsApp code ready (needs Meta setup).
- AI: Gemini Flash-Lite, Gemini Flash as backup model, up to 3 Gemini keys; Claude only if no Gemini key.
- Speech: Sarvam first (up to 3 keys), then Gemini, Bhashini, Whisper; phone transcript as last resort.
- Safety: drug and dose word lists, certainty words, fixed safety lines, max 2 follow-ups, photo request (not
  in emergencies), read-back required, emergency words without AI.
- Voice control: one tap, listens again after each answer, stops on "stop" or two silences; quick commands in
  English, Hindi and Tamil without the AI; "are you sure?" before closing a case.
- Outbreak alert: 3+ cases, same reportable disease, within 10 km, within 7 days. Check-in: 2 days after advice.
- Official guides collected (in `guidelines/`): NDDB handbook, home-remedy brochure and cow comfort manual;
  the national foot-and-mouth and brucellosis guidelines; FAO small-scale dairy manual (vols 3–5) and lumpy skin
  manual; WOAH lumpy skin poster; ICRISAT dairy practices; CBSE/NDRI dairy animal management.
- Tests: 232 automated tests.
- **Not done yet:** login, consent screen, vet review of the advice, advice retrieval from the guides, real
  users, a live microphone test of voice control, WhatsApp against Meta's servers, a test of the doctor flow on
  real phones, a time limit per urgency, a paravet queue, outbreak alerts sent to the district.
- Doctors on Telegram: QR code in the Doctor tab; every linked doctor gets each case; first accept wins;
  5-minute limit (`OFFER_TIMEOUT_SECONDS`, set 60 for a demo); red case + no accept = "call 1962" to the farmer.
