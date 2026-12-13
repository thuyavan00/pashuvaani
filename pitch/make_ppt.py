"""PashuVaani pitch deck (PowerPoint), built around the jury's four 25% criteria."""
import sys
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

OUT, ARCH = sys.argv[1], sys.argv[2]
INK = RGBColor(0x1D, 0x24, 0x30); MUTED = RGBColor(0x5A, 0x63, 0x73); PURPLE = RGBColor(0x5B, 0x4B, 0xC4)
DEEP = RGBColor(0x2B, 0x22, 0x66); WHITE = RGBColor(0xFF, 0xFF, 0xFF); LAV = RGBColor(0xE4, 0xE0, 0xFF)
CARD = RGBColor(0xF4, 0xF5, 0xFB); LINE = RGBColor(0xE1, 0xE6, 0xF0); BG = RGBColor(0xF7, 0xF8, 0xFC)
RED = RGBColor(0xC2, 0x3B, 0x3B); GREEN = RGBColor(0x1B, 0x7F, 0x45); AMBER = RGBColor(0xA2, 0x6A, 0x00)
FONT = "Segoe UI"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W = prs.slide_width


def bg(slide, color):
    f = slide.background.fill; f.solid(); f.fore_color.rgb = color


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.15):
    """runs: a string, or a list of paragraphs; a paragraph is a string or a list of (text, {bold, color, size})."""
    tb = slide.shapes.add_textbox(x, y, w, h); tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04); tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align; p.line_spacing = spacing
        parts = para if isinstance(para, list) else [(para, {})]
        for t, o in parts:
            r = p.add_run(); r.text = t
            r.font.name = FONT; r.font.size = Pt(o.get("size", size)); r.font.bold = o.get("bold", bold)
            r.font.color.rgb = o.get("color", color)
    return tb


def box(slide, x, y, w, h, fill=CARD, line=LINE, radius=0.08):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    s.adjustments[0] = radius
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None: s.line.fill.background()
    else: s.line.color.rgb = line; s.line.width = Pt(1)
    s.shadow.inherit = False
    return s


def header(slide, kicker, title, crit=None):
    bg(slide, BG)
    text(slide, Inches(0.7), Inches(0.45), Inches(9), Inches(0.4), kicker.upper(), size=13, color=PURPLE, bold=True)
    if crit:
        b = box(slide, Inches(10.35), Inches(0.38), Inches(2.3), Inches(0.42), fill=LAV, line=None, radius=0.5)
        text(slide, Inches(10.35), Inches(0.4), Inches(2.3), Inches(0.4), crit, size=12, color=DEEP, bold=True, align=PP_ALIGN.CENTER)
    text(slide, Inches(0.7), Inches(0.85), Inches(11.9), Inches(1.0), title, size=28, color=INK, bold=True, spacing=1.0)


def foot(slide, n, dark=False):
    c = RGBColor(0xB9, 0xB0, 0xF2) if dark else RGBColor(0x8A, 0x93, 0xA3)
    text(slide, Inches(0.7), Inches(7.0), Inches(6), Inches(0.3), "PashuVaani · github.com/thuyavan00/pashuvaani", size=10, color=c)
    text(slide, Inches(11.6), Inches(7.0), Inches(1.0), Inches(0.3), str(n), size=10, color=c, align=PP_ALIGN.RIGHT)


def card(slide, x, y, w, h, title, body, title_color=INK, size=13):
    box(slide, x, y, w, h)
    text(slide, x + Inches(0.22), y + Inches(0.16), w - Inches(0.44), Inches(0.45), title, size=15, bold=True, color=title_color)
    text(slide, x + Inches(0.22), y + Inches(0.62), w - Inches(0.44), h - Inches(0.75), body, size=size, color=MUTED, spacing=1.2)


def bullets(items, size=14):
    return [[("•  ", {"color": PURPLE, "bold": True, "size": size}), *([(i, {"size": size})] if isinstance(i, str) else i)] for i in items]


# 1 · title ------------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK); bg(s, DEEP)
text(s, Inches(0.8), Inches(1.6), Inches(11), Inches(0.4), "PASHUVAANI", size=14, color=RGBColor(0xCF, 0xC8, 0xFF), bold=True)
text(s, Inches(0.8), Inches(2.05), Inches(11.5), Inches(1.2), "A vet helpline farmers just talk to", size=48, color=WHITE, bold=True)
text(s, Inches(0.8), Inches(3.35), Inches(11), Inches(1.3),
     "A farmer sends a voice note about a sick animal, in their own language. PashuVaani asks like a vet, gives safe "
     "first aid by voice, and puts the case on a government vet's phone. The vet answers by voice; the farmer hears "
     "it in their language.", size=19, color=LAV, spacing=1.25)
for i, t in enumerate(["Live on Telegram (WhatsApp-ready)", "Tamil & English tested, 7 more built in",
                       "Vets accept cases on their phones", "Advice cited from 12 official manuals"]):
    x = Inches(0.8 + i * 3.0)
    b = box(s, x, Inches(5.0), Inches(2.85), Inches(0.5), fill=RGBColor(0x45, 0x39, 0x9A), line=RGBColor(0x6C, 0x5A, 0xD6), radius=0.5)
    text(s, x, Inches(5.06), Inches(2.85), Inches(0.4), t, size=11.5, color=WHITE, align=PP_ALIGN.CENTER)
text(s, Inches(0.8), Inches(6.0), Inches(11), Inches(0.4), "Scaler × Wispr · India Runs on Voice · 13 December 2026", size=13, color=RGBColor(0xB9, 0xB0, 0xF2))
foot(s, 1, dark=True)

# 2 · user and pain -------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Problem · who and how much it hurts", "A small dairy farmer, a sick cow, a vet far away", "Problem & market · 25%")
card(s, Inches(0.7), Inches(2.0), Inches(5.9), Inches(2.35), "Our user (not \"everyone\")",
     bullets(["A small dairy farmer with a few cows, buffaloes or goats, e.g. in a Kanchipuram village",
              "Speaks Tamil (or Hindi), has a basic smartphone and WhatsApp, does not like typing",
              "Hands busy with the animal: voice, not forms"], 13))
card(s, Inches(6.8), Inches(2.0), Inches(5.85), Inches(2.35), "The pain",
     bullets(["When an animal falls sick, there is no quick, trusted person to ask",
              "Advice comes from neighbours or the drug shop; the vet hears late, by phone, with no details",
              [("A late or wrong guess costs a dead or dry animal: ", {}), ("months of income", {"bold": True, "color": INK})]], 13))
for i, (n, l) in enumerate([("535.78 M", "livestock in India (20th Livestock Census, 2019)"),
                            ("302 M", "cattle (192.49 M) and buffaloes (109.85 M)"),
                            ("24%", "of world milk: India is the largest producer (FAOSTAT 2021-22)")]):
    x = Inches(0.7 + i * 4.0)
    box(s, x, Inches(4.6), Inches(3.8), Inches(1.6))
    text(s, x + Inches(0.22), Inches(4.7), Inches(3.4), Inches(0.75), n, size=34, bold=True, color=PURPLE)
    text(s, x + Inches(0.22), Inches(5.45), Inches(3.4), Inches(0.7), l, size=12.5, color=MUTED)
text(s, Inches(0.7), Inches(6.35), Inches(12), Inches(0.5),
     "Figures as quoted by ICAR's \"Animal Husbandry\" note, citing DAHD's 20th Livestock Census and FAOSTAT. "
     "The government runs 1962 (mobile vet units): the need is recognised.", size=10.5, color=MUTED)
foot(s, 2)

# 3 · market and evidence -----------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Market · who pays, how big", "Free for farmers. Paid by dairies, states and insurers", "Problem & market · 25%")
card(s, Inches(0.7), Inches(2.0), Inches(6.0), Inches(3.0), "Who pays (to test in the pilot)",
     bullets([[("Dairy cooperatives and milk companies", {"bold": True, "color": INK}), (": a sick or dry cow is milk they do not collect; their milk centre is our distribution", {})],
              [("State animal husbandry departments / 1962", {"bold": True, "color": INK}), (": triage before the van goes out, outbreak signals by district", {})],
              [("Livestock insurers", {"bold": True, "color": INK}), (": early, timestamped reports with photo, voice and location", {})]], 13))
card(s, Inches(6.9), Inches(2.0), Inches(5.75), Inches(3.0), "How we size it (bottom-up)",
     [[("Market = farmers reached through each payer × price per farmer per year", {"bold": True, "color": INK, "size": 14})],
      [("", {"size": 6})],
      *bullets(["302 M cattle and buffaloes are the base",
                "We start with one district's dairy cooperative and work the price out with them",
                "We do not quote a ₹ figure until a real cooperative gives us one"], 13)])
box(s, Inches(0.7), Inches(5.25), Inches(11.95), Inches(1.45), fill=RGBColor(0xFF, 0xF8, 0xEF), line=RGBColor(0xF3, 0xCF, 0x9F))
text(s, Inches(0.95), Inches(5.38), Inches(11.5), Inches(1.25),
     [[("Evidence so far, honestly: ", {"bold": True, "color": AMBER}),
       ("we tested every flow end to end on real phones (team members as farmer and vet, in Tamil and English). ", {}),
       ("We have not yet run it with real farmers.", {"bold": True, "color": INK}),
       (" Next: one real vet hospital and one cooperative in Kanchipuram, measuring how many farmers use it twice.", {})]],
     size=13.5, color=MUTED, spacing=1.25)
foot(s, 3)

# 4 · the core task by voice ---------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "How it works · the core task, end to end by voice", "Scan, speak, get help. The vet has the case", "Technical depth · 25%")
steps = [("1 · Scan", "A QR poster opens PashuVaani on Telegram. Pick Tamil, hear a welcome."),
         ("2 · Speak", "A voice note about the animal. It asks at most 2 questions and for a photo."),
         ("3 · Check", "It reads the facts back in the farmer's words. Advice only after a real \"yes\"."),
         ("4 · Advise", "A voice reply: green / yellow / red, up to 4 safe first-aid steps, \"call 1962\" if urgent."),
         ("5 · Vet", "Every vet's phone gets the case; first to accept takes it and replies by voice, heard in Tamil.")]
for i, (t, b) in enumerate(steps):
    x = Inches(0.7 + i * 2.42)
    box(s, x, Inches(2.0), Inches(2.3), Inches(2.25))
    text(s, x + Inches(0.18), Inches(2.12), Inches(2.0), Inches(0.4), t, size=14, bold=True, color=PURPLE)
    text(s, x + Inches(0.18), Inches(2.55), Inches(1.98), Inches(1.65), b, size=12.5, color=MUTED, spacing=1.2)
box(s, Inches(0.7), Inches(4.5), Inches(5.9), Inches(2.2), fill=RGBColor(0xFF, 0xF6, 0xF5), line=RGBColor(0xE9, 0xA3, 0xA3))
text(s, Inches(0.92), Inches(4.62), Inches(5.5), Inches(0.4), "Emergency: no questions first", size=15, bold=True, color=RED)
text(s, Inches(0.92), Inches(5.05), Inches(5.5), Inches(1.6),
     bullets(["\"Can't stand\", \"bleeding from the nose\", \"bloat\"… caught by our own word lists in 9 languages",
              "Skips the queue and the AI: \"call 1962\" now, every vet and the district officer alerted",
              "Works with the AI switched off"], 12.5))
card(s, Inches(6.8), Inches(4.5), Inches(5.85), Inches(2.2), "Why voice fits this user",
     bullets(["Many farmers cannot comfortably type in their own script",
              "Voice notes in WhatsApp/Telegram are already how villages talk",
              "Dialect, Hinglish and mixed Tamil-English are handled; the read-back catches mishearing"], 12.5))
foot(s, 4)

# 5 · what we built --------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Technical depth · what we built on top of the APIs", "Not a chatbot: Gemini is one step, the rest is our code", "Technical depth · 25%")
cards = [("Conversation engine", "Our code decides each step (ask → read back → advise → vet → check-in in 2 days); the AI only fills it in. Answers that break a rule are rejected and asked again."),
         ("Safety layer", "Emergency word lists (9 languages); no medicine names or doses; fixed safety sentences, never AI text; the AI can never lower a red case."),
         ("Cited advice (RAG)", "2,164 passages from 12 official manuals (DAHD, ICAR, FAO, WOAH, NDDB), searched locally at no AI cost. The vet sees the PDF and page."),
         ("Vet loop on Telegram", "Case offered to every vet, first to accept wins, 5-min timer, two cases at once, Reply to answer, case history, ⏰ check-ins."),
         ("Case lifecycle", "One animal = one case with a number; close with a reason; \"which animal?\"; questions about old cases answered from the record."),
         ("Built to stay up", "Backup keys, fallback model, four speech providers, Postgres; photo check (wrong animal / not an animal); 237 automated tests.")]
for i, (t, b) in enumerate(cards):
    x = Inches(0.7 + (i % 3) * 4.02); y = Inches(2.0 + (i // 3) * 2.45)
    card(s, x, y, Inches(3.85), Inches(2.3), t, b, title_color=PURPLE, size=12.5)
foot(s, 5)

# 6 · architecture -----------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK); bg(s, BG)
s.shapes.add_picture(ARCH, Inches(0.35), Inches(0.3), width=Inches(12.6))

# 7 · live demo ---------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Live demo · laptop = farmer, phone = vet", "What you will see in the next 2–3 minutes", "Technical depth · 25%")
card(s, Inches(0.7), Inches(2.0), Inches(5.9), Inches(4.6), "1 · An emergency (≈ 30 s)",
     bullets(["Farmer says in Tamil: \"my cow is bleeding from her nose, she can't stand\"",
              "Instant voice reply: emergency, call 1962. No read-back",
              "The vet's phone buzzes with a red card → Accept",
              "Vet taps Close case → Referred. Every case has a number and an end"], 13.5), title_color=RED)
card(s, Inches(6.8), Inches(2.0), Inches(5.85), Inches(4.6), "2 · A sick cow, not urgent (≈ 75 s)",
     bullets(["\"Lakshmi has lumps on her face\" → two questions + a photo",
              "Read-back → \"yes\" → likely lumpy skin, yellow, safe first aid, in Tamil voice",
              "Vet sees the photo, an English summary and 📚 the guideline PDF + page",
              "Vet speaks English → farmer hears Tamil",
              "Vet sets ⏰ a check-in: PashuVaani asks the farmer later"], 13.5))
foot(s, 7)

# 8 · competition ------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Competitive edge · how farmers cope today", "Others: forms, queues, paid calls. Us: voice triage + a vet", "Edge & adoption · 25%")
rows = [("Today", "What it is", "What is missing"),
        ("Neighbours, drug shop", "Fast, free, familiar", "Guesswork; antibiotics without a vet"),
        ("1962 call centres / mobile vet units", "Human operators, a van", "Phone queue; no photo or history; we can be their front door"),
        ("Government apps (e.g. e-GOPALA)", "Records, breeding services", "Text and forms, not triage"),
        ("Agri apps (e.g. DeHaat, AgroStar, Animall)", "Crops or trading first", "Vet advice on the side, text or call-back"),
        ("Private tele-vet", "A paid call with a vet", "Limited by vet time; cost for the farmer")]
tbl = s.shapes.add_table(len(rows), 3, Inches(0.7), Inches(2.0), Inches(7.6), Inches(3.4)).table
for c, wd in enumerate([2.6, 2.1, 2.9]): tbl.columns[c].width = Inches(wd)
for r, row in enumerate(rows):
    for c, v in enumerate(row):
        cell = tbl.cell(r, c); cell.text = v
        cell.fill.solid(); cell.fill.fore_color.rgb = DEEP if r == 0 else (WHITE if r % 2 else CARD)
        for p in cell.text_frame.paragraphs:
            for run in p.runs:
                run.font.name = FONT; run.font.size = Pt(11.5); run.font.bold = r == 0 or c == 0
                run.font.color.rgb = WHITE if r == 0 else (INK if c == 0 else MUTED)
        cell.margin_left = cell.margin_right = Inches(0.08)
card(s, Inches(8.5), Inches(2.0), Inches(4.15), Inches(2.1), "Why they would switch",
     bullets(["Talk, don't type, in their own language", "Answer in seconds, day or night", "A real vet still sees it, free"], 12.5))
card(s, Inches(8.5), Inches(4.25), Inches(4.15), Inches(2.45), "Hard to copy",
     bullets(["Distribution: vets and milk centres put up the QR", "Trust: vet in the loop, official sources shown",
              "Data: local words, symptoms and outcomes by district"], 12.5))
text(s, Inches(0.7), Inches(5.55), Inches(7.6), Inches(1.1),
     [[("\"What stops Google or Sarvam?\" ", {"bold": True, "color": INK}),
       ("They sell voice models; we own the farmer–vet workflow, the safety layer, the local data and the relationships with clinics and cooperatives.", {})]],
     size=12.5, color=MUTED, spacing=1.2)
foot(s, 8)

# 9 · adoption ---------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Adoption · how it spreads", "Through the vet and milk centre farmers already visit", "Edge & adoption · 25%")
for i, (t, b) in enumerate([("Week 1", "One vet hospital in Kanchipuram. QR poster at the clinic and its milk collection centres."),
                            ("Month 1–3", "Farmers who meet the vet anyway start with a voice note. The vet takes cases on Telegram."),
                            ("After the pilot", "Same setup per cooperative: one QR, one group of vets. WhatsApp in production.")]):
    x = Inches(0.7 + i * 4.02)
    card(s, x, Inches(2.0), Inches(3.85), Inches(2.0), t, b, title_color=PURPLE, size=13)
box(s, Inches(0.7), Inches(4.25), Inches(11.95), Inches(2.45))
text(s, Inches(0.95), Inches(4.38), Inches(11.5), Inches(0.4), "A realistic estimate (a target, not a result)", size=15, bold=True)
text(s, Inches(0.95), Inches(4.85), Inches(11.5), Inches(1.8),
     bullets(["Pilot goal: 100 farmers around one vet hospital in 3 months, and 30% of them using it a second time",
              "Why that is realistic: farmers already come to the milk centre daily, and nothing to install: one scan, then voice notes",
              "What we will measure: farmers who use it twice, time from voice note to vet reply, and the 2-day check-in outcome (better / same / worse)"], 13.5))
foot(s, 9)

# 10 · risks -----------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
header(s, "Risks and challenges · and the fallback for each", "What could kill it, and what we do about it", "Risks · 25%")
rows = [("Risk", "Fallback (built today unless marked)"),
        ("Wrong medical advice", "No medicines or doses; \"likely\" only; read-back before advice; cited official sources; a vet sees every case; \"I'm not sure\" → hands to a vet"),
        ("AI or speech service down", "Backup keys, fallback model, 4 speech providers; emergency words work without AI; the case always reaches a vet"),
        ("Misheard speech, dialects", "Indian-language speech first, glossary, keeps the farmer's last correction, read-back the farmer confirms"),
        ("API cost at scale", "Flash-Lite model, short replies, local guideline search (no extra AI calls). Cost per case: to measure in the pilot"),
        ("Consent and privacy", "Planned before a real pilot: login, consent at the first message, data kept in India. Today there is no login"),
        ("Regulation", "Triage and first aid only, always pointing to a registered vet; work with the state department")]
tbl = s.shapes.add_table(len(rows), 2, Inches(0.7), Inches(2.0), Inches(11.95), Inches(4.6)).table
tbl.columns[0].width = Inches(3.0); tbl.columns[1].width = Inches(8.95)
for r, row in enumerate(rows):
    for c, v in enumerate(row):
        cell = tbl.cell(r, c); cell.text = v
        cell.fill.solid(); cell.fill.fore_color.rgb = DEEP if r == 0 else (WHITE if r % 2 else CARD)
        for p in cell.text_frame.paragraphs:
            for run in p.runs:
                run.font.name = FONT; run.font.size = Pt(12.5); run.font.bold = r == 0 or c == 0
                run.font.color.rgb = WHITE if r == 0 else (INK if c == 0 else MUTED)
        cell.margin_left = cell.margin_right = Inches(0.1)
foot(s, 10)

# 11 · what we don't know + ask ----------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK); bg(s, DEEP)
text(s, Inches(0.7), Inches(0.45), Inches(9), Inches(0.4), "WHAT WE DON'T KNOW YET · AND OUR ASK", size=13, color=RGBColor(0xCF, 0xC8, 0xFF), bold=True)
text(s, Inches(0.7), Inches(0.85), Inches(11.9), Inches(1.0), "Honest gaps, and the pilot that closes them", size=32, color=WHITE, bold=True)
for i, (t, b) in enumerate([("We don't know yet", ["Will farmers trust a voice bot enough to use it twice?",
                                                   "The real cost per case at scale",
                                                   "Hindi and 6 other languages: built and auto-tested, not yet tested live",
                                                   "Who pays first: cooperative or state",
                                                   "A vet has not yet reviewed our urgency rules"]),
                            ("Our ask", ["One vet hospital and one dairy cooperative in Kanchipuram for a 3-month pilot",
                                         "A vet to review the urgency rules and first-aid steps",
                                         "Introductions to a state animal husbandry department or 1962 operator"])]):
    x = Inches(0.7 + i * 6.1)
    box(s, x, Inches(2.0), Inches(5.85), Inches(4.4), fill=RGBColor(0x3A, 0x30, 0x88), line=RGBColor(0x6C, 0x5A, 0xD6))
    text(s, x + Inches(0.25), Inches(2.15), Inches(5.4), Inches(0.45), t, size=17, bold=True, color=WHITE)
    text(s, x + Inches(0.25), Inches(2.7), Inches(5.4), Inches(3.6),
         [[("•  ", {"color": RGBColor(0xCF, 0xC8, 0xFF), "bold": True}), (l, {})] for l in b], size=14, color=LAV, spacing=1.3)
text(s, Inches(0.7), Inches(6.5), Inches(12), Inches(0.4), "Free for farmers. A vet in the loop. Their language, their voice.", size=15, color=WHITE, bold=True)
foot(s, 11, dark=True)

prs.save(OUT)
print("saved", OUT)
