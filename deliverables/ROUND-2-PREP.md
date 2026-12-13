# Round 2 prep: 5 minutes on stage, jury of 7 investors and founders

## What changes from round 1

| | Round 1 | Round 2 |
|---|---|---|
| Who | One mentor | 7 investors, founders, industry leaders |
| Time | 4 min (demo + Q&A) | **5 min, assume Q&A included** |
| What they judge | Is it well built? | Is the problem real, **can you win the market**, does it work, **do you know your risks** |
| Format | Demo | **PPT + live demo** (a recorded video does not count) |

Mentors already scored the build. **Spend less time on architecture, more on who pays, why you win, and risks.**
Each juror gives 0–10 on four equal criteria. "Answer straight" is literally part of the Risks score.

## Running order (finish talking by 3:15, leave about 1:45 for questions)

The exact words for each slide are in the speaker notes of PashuVaani-jury.pptx (Presenter View shows them).

| Time | Slide | What |
|---|---|---|
| 0:00–0:10 | 1 | Name and one line |
| 0:10–0:35 | 2 | User and pain: 535 M livestock, ~82,000 vets, a Tamil-speaking dairy farmer |
| 0:35–0:55 | 3 | Who pays; honest evidence |
| 0:55–2:05 | 4 | **Live demo, one case (lumpy skin), ~70 s.** Point at the slide for 5 s, then the laptop and phone. No emergency, no check-in |
| 2:05–2:25 | 5 | Why they switch, why it's hard to copy |
| 2:25–2:40 | 6 | Pilot target: 100 farmers, 30% twice |
| 2:40–3:00 | 7 | Biggest risk and its fallback; AI down |
| 3:00–3:15 | 8 | Unknowns, the ask, closing line. Stop. |

Use **PashuVaani-jury.pptx**: slides 1–8 are the talk; slides 10–12 (after the Appendix divider) are how it works and the architecture, for questions.

## Fix before you go on stage

Appendix slide 10 and the architecture image say emergencies **"skip the queue and the AI"**. That overclaims: the word lists catch the emergency, but the AI is still asked for up to 12 s before the alert goes out. Say instead:
> "Emergencies are caught by our own word lists in 9 languages, not left to the AI. The farmer is told to call 1962 and every vet and the district officer is alerted, even if the AI is switched off."

## Likely jury questions, with straight answers

**"Have real farmers used it?"**
"Not yet. We tested every flow end to end on real phones, in Tamil and English, with team members as farmer and vet. The pilot with one vet hospital is our next step, and repeat use is the number we'll measure." *(Don't soften this; they reward honesty here.)*

**"Who pays, and how much?"**
"Farmers never pay. Our first payer to test is a dairy cooperative: a sick or dry cow is milk they don't collect, and their milk centre is our distribution. We don't have a price yet; we'll set it with the first cooperative."

**"Why would a vet take these cases? What's in it for them?"**
"Government vets already answer farmer calls, but with no details. We hand them the case with a summary, photo and the guideline page, and they reply by voice in a few seconds. Whether vets keep doing it at volume is something the pilot has to prove."

**"Why not just call 1962?"**
"1962 is a phone queue with no photo or history. We want to be their front door: triage first, then the van goes out with the details. We'd rather partner with 1962 than compete."

**"What stops Google, Sarvam or an agri app from copying this?"**
"They sell models or run marketplaces. We own the farmer–vet workflow, the safety layer, and the relationships with clinics and cooperatives. The local data, symptoms and outcomes by district, grows with every case."

**"What if the AI gives wrong medical advice? Who is liable?"**
"We never give medicine names or doses. It says 'likely', reads the facts back before advising, cites official manuals, and a registered vet sees every case. It's triage and first aid, always pointing to a vet. A vet has not yet reviewed our urgency rules; that's part of our ask."

**"What if the AI or the internet is down?"**
"Four Gemini models in a row, then Claude as a second provider, plus backup keys and four speech providers. Emergency words work with no AI at all, and if everything fails the case goes to a vet. With no internet at all, it doesn't work: the farmer still has 1962."

**"What does a case cost you?"**
"We use the cheapest fast model, short replies, and search the guidelines locally with no AI cost. The real cost per case is something we'll measure in the pilot; we won't guess a number on stage."

**"Why Telegram, not WhatsApp?"**
"Telegram is free to run for testing. The WhatsApp version is built and is what we'd launch with, since that's what farmers already use."

**"Consent and privacy?"**
"Today there is no login. Before a real pilot: consent at the first message, a login, and data kept in India."

**"How many users in a year?"**
Don't invent a number. "Our first target is 100 farmers around one vet hospital in 3 months with 30% coming back. After that we grow one cooperative at a time; each one is a QR poster at its milk centres and a group of vets."

**A question you can't answer**
"We don't know yet. Here's how we'd find out: …" The rules say they score honest answers about unknowns.

## Checklist before your slot

- [ ] Close all open cases (ask Claude) and check the server answers.
- [ ] Server and Telegram bot running; laptop plugged in, no sleep; Docker Desktop open.
- [ ] Vet phone charged, Telegram open, notifications loud.
- [ ] Phone hotspot ready in case the venue Wi-Fi drops.
- [ ] Deck open on slide 1, demo windows one Alt+Tab away.
- [ ] Rehearse once with a timer: stop talking at 4:00.
- [ ] Plan B if the laptop fails: colleague's PC needs the repo, `.env` (copy privately), Docker and uv. Only one PC may run the bot.
