# Jury deck, demo slide: what happens when a farmer talks, and where the case stands.
# Not run on its own: make_jury_ppt.py runs it in place of make_ppt.py's demo slide.
s = prs.slides.add_slide(BLANK)
header(s, "Live demo · laptop = farmer, phone = vet", "What you'll see: a farmer talks, a vet answers", "Technical depth · 25%")

WA = RGBColor(0x07, 0x5E, 0x54); WA_ME = RGBColor(0xD9, 0xFD, 0xD3); WA_BG = RGBColor(0xEF, 0xEA, 0xE2)
TG = RGBColor(0x2A, 0x8B, 0xD2); FRAME = RGBColor(0x1D, 0x24, 0x30); YEL = RGBColor(0xF2, 0xB7, 0x05)
GREY = RGBColor(0x8A, 0x93, 0xA3)


def phone(x, y, w, h, bar, title, sub):
    box(s, x, y, w, h, fill=FRAME, line=None, radius=0.1)
    box(s, x + Inches(0.1), y + Inches(0.1), w - Inches(0.2), h - Inches(0.2), fill=WA_BG, line=None, radius=0.07)
    b = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x + Inches(0.1), y + Inches(0.25), w - Inches(0.2), Inches(0.5))
    b.fill.solid(); b.fill.fore_color.rgb = bar; b.line.fill.background(); b.shadow.inherit = False
    text(s, x + Inches(0.25), y + Inches(0.27), w - Inches(0.4), Inches(0.3), title, size=12, color=WHITE, bold=True)
    text(s, x + Inches(0.25), y + Inches(0.5), w - Inches(0.4), Inches(0.25), sub, size=9, color=LAV)


def bubble(x, y, w, h, runs, mine, size=11):
    box(s, x, y, w, h, fill=WA_ME if mine else WHITE, line=None, radius=0.18)
    text(s, x + Inches(0.1), y + Inches(0.05), w - Inches(0.2), h - Inches(0.1), runs, size=size, color=INK,
         anchor=MSO_ANCHOR.MIDDLE, spacing=1.05)


def arrow(x, y, w, color=PURPLE, flip=False):
    a = s.shapes.add_shape(MSO_SHAPE.LEFT_ARROW if flip else MSO_SHAPE.RIGHT_ARROW, x, y, w, Inches(0.32))
    a.fill.solid(); a.fill.fore_color.rgb = color; a.line.fill.background(); a.shadow.inherit = False


# farmer's phone ---------------------------------------------------------------------------------
PX, PY, PW, PH = Inches(0.7), Inches(1.85), Inches(3.55), Inches(4.45)
phone(PX, PY, PW, PH, WA, "🐄  PashuVaani", "farmer's chat app · Tamil")
bx = PX + Inches(0.22); bw = PW - Inches(0.44)
bubble(bx + Inches(0.55), PY + Inches(0.9), bw - Inches(0.55), Inches(0.62),
       [[("🎤  ▂▅▇▃▆▂▅  0:08", {"bold": True})], [("“Lakshmi has lumps on her face”", {"size": 10, "color": MUTED})]], True)
bubble(bx, PY + Inches(1.62), bw - Inches(0.15), Inches(0.62),
       [[("🔊  How many days? Is she eating?", {})], [("Send a photo of the lumps", {"size": 10, "color": MUTED})]], False)
bubble(bx + Inches(1.45), PY + Inches(2.34), bw - Inches(1.45), Inches(0.42), [[("📷  photo", {"bold": True})]], True)
bubble(bx, PY + Inches(2.86), bw - Inches(0.3), Inches(0.62),
       [[("🔊  Likely lumpy skin  🟡", {"bold": True})], [("Safe first aid now · a vet has your case", {"size": 10, "color": MUTED})]], False)
bubble(bx, PY + Inches(3.58), bw - Inches(0.3), Inches(0.62),
       [[("🔊  Vet’s reply, in Tamil", {"bold": True})], [("“Isolate her, I'll visit tomorrow”", {"size": 10, "color": MUTED})]], False)

# what PashuVaani does ---------------------------------------------------------------------------
CX, CW = Inches(4.75), Inches(3.85)
arrow(Inches(4.32), Inches(3.0), Inches(0.38))
steps = [("👂", "Understands her voice", "Tamil, dialect, mixed English"),
         ("🩺", "Asks like a vet", "at most 2 questions + a photo"),
         ("✅", "Reads it back", "advice only after her “yes”"),
         ("📖", "Checks official manuals", "12 official vet manuals")]
for i, (ic, t, sub) in enumerate(steps):
    y = Inches(1.85 + i * 1.12)
    box(s, CX, y, CW, Inches(0.98), fill=WHITE, line=LINE, radius=0.14)
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, CX + Inches(0.18), y + Inches(0.17), Inches(0.64), Inches(0.64))
    c.fill.solid(); c.fill.fore_color.rgb = LAV; c.line.fill.background(); c.shadow.inherit = False
    text(s, CX + Inches(0.18), y + Inches(0.17), Inches(0.64), Inches(0.64), ic, size=20, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, CX + Inches(0.98), y + Inches(0.17), CW - Inches(1.1), Inches(0.35), t, size=14, bold=True)
    text(s, CX + Inches(0.98), y + Inches(0.52), CW - Inches(1.1), Inches(0.3), sub, size=11, color=MUTED)
arrow(Inches(8.68), Inches(3.0), Inches(0.38))

# vet's phone ------------------------------------------------------------------------------------
VX = Inches(9.12); VW = Inches(3.55)
phone(VX, PY, VW, PH, TG, "🩺  Vet on duty", "government vet's phone")
cx = VX + Inches(0.22); cw = VW - Inches(0.44)
box(s, cx, PY + Inches(0.9), cw, Inches(2.25), fill=WHITE, line=None, radius=0.08)
y0 = PY + Inches(0.98)
dot = s.shapes.add_shape(MSO_SHAPE.OVAL, cx + Inches(0.12), y0 + Inches(0.08), Inches(0.18), Inches(0.18))
dot.fill.solid(); dot.fill.fore_color.rgb = YEL; dot.line.fill.background()
text(s, cx + Inches(0.38), y0, cw - Inches(0.5), Inches(0.3), "New case #12 · cow", size=12, bold=True)
ph = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, cx + Inches(0.12), y0 + Inches(0.42), Inches(0.95), Inches(0.8))
ph.fill.solid(); ph.fill.fore_color.rgb = CARD; ph.line.color.rgb = LINE; ph.shadow.inherit = False
text(s, cx + Inches(0.12), y0 + Inches(0.42), Inches(0.95), Inches(0.8), "🐄📷", size=20, align=PP_ALIGN.CENTER,
     anchor=MSO_ANCHOR.MIDDLE)
text(s, cx + Inches(1.17), y0 + Inches(0.4), cw - Inches(1.25), Inches(0.9),
     [[("Lumps on face, 3 days, not eating", {})], [("Likely lumpy skin", {"bold": True})],
      [("📚 guideline PDF, page", {"color": PURPLE})]], size=10, color=INK, spacing=1.05)
btn = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, cx + Inches(0.12), y0 + Inches(1.45), cw - Inches(0.24), Inches(0.62))
btn.adjustments[0] = 0.3
btn.fill.solid(); btn.fill.fore_color.rgb = TG; btn.line.fill.background(); btn.shadow.inherit = False
text(s, cx + Inches(0.12), y0 + Inches(1.45), cw - Inches(0.24), Inches(0.62), "✋  Accept case", size=13, color=WHITE,
     bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
bubble(cx + Inches(0.55), PY + Inches(3.3), cw - Inches(0.55), Inches(0.9),
       [[("🎤  ▂▅▇▃▆▂  0:06", {"bold": True})], [("Vet speaks English →", {"size": 10, "color": MUTED})],
        [("farmer hears Tamil", {"size": 10, "color": MUTED})]], True)

# where the case stands ---------------------------------------------------------------------------
text(s, Inches(0.7), Inches(6.43), Inches(1.9), Inches(0.36), "WHERE IT STANDS", size=11, bold=True, color=PURPLE,
     anchor=MSO_ANCHOR.MIDDLE)
stages = [("Voice note", True), ("Questions", True), ("Advice", True), ("With a vet", True), ("Check-in in 2 days", False)]
sx = Inches(2.55); sw = Inches(1.85); gap = Inches(0.17)
for i, (t, done) in enumerate(stages):
    x = sx + i * (sw + gap)
    current = i == 3
    p = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(6.43), sw, Inches(0.38))
    p.adjustments[0] = 0.5; p.shadow.inherit = False
    p.fill.solid(); p.fill.fore_color.rgb = PURPLE if current else (LAV if done else WHITE)
    p.line.color.rgb = PURPLE if (current or done) else LINE
    label = ("● " if current else ("✓ " if done else "")) + t
    text(s, x, Inches(6.43), sw, Inches(0.38), label, size=11, bold=current,
         color=WHITE if current else (DEEP if done else GREY), align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
foot(s, 7)
