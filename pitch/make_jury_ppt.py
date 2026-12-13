"""Jury-round deck: the same slides as make_ppt.py, reordered for a 5-minute investor pitch.

Problem, market, live demo, edge, adoption, risks, ask; the technical slides move to an appendix.
Usage: python pitch/make_jury_ppt.py OUT.pptx ARCH.png
"""
import re, pathlib

src = (pathlib.Path(__file__).parent / "make_ppt.py").read_text(encoding="utf-8")
head, rest = src.split("# 1 · title", 1)
rest = "# 1 · title" + rest
body, tail = rest.split("prs.save(OUT)", 1)
parts = re.split(r"(?m)^(?=# \d+ · )", body)
blocks = {int(re.match(r"# (\d+)", p).group(1)): p for p in parts if p.strip()}
blocks[7] = (pathlib.Path(__file__).parent / "demo_slide.py").read_text(encoding="utf-8") + "\n"

appendix = '''# appendix divider ----------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK); bg(s, DEEP)
text(s, Inches(0.8), Inches(2.6), Inches(11), Inches(0.4), "APPENDIX", size=14, color=RGBColor(0xCF, 0xC8, 0xFF), bold=True)
text(s, Inches(0.7), Inches(3.0), Inches(11.5), Inches(1.2), "How it works, if you ask", size=44, color=WHITE, bold=True)
text(s, Inches(0.8), Inches(4.2), Inches(11), Inches(0.5), "The voice flow end to end, what we built on top of the APIs, and the architecture", size=17, color=LAV)
foot(s, 0, dark=True)

'''
order = [1, 2, 3, 7, 8, 9, 10, 11]
new_body = "".join(blocks[n] for n in order) + appendix + "".join(blocks[n] for n in (4, 5, 6))

n = 0
def renum(m):
    global n
    n += 1
    return f"foot(s, {n}"
new_body = re.sub(r"foot\(s, \d+", renum, new_body)

NOTES = [
    "0:00–0:10 · We're PashuVaani: a vet helpline farmers just talk to.",
    "0:10–0:35 · India has 535 million livestock and about 82,000 registered vets. Our user is a small dairy farmer "
    "in a Kanchipuram village with a few cows, who speaks Tamil and doesn't like typing. When a cow falls sick, advice "
    "comes from neighbours or the drug shop, and a late or wrong guess costs months of income.",
    "0:35–0:55 · Farmers never pay. Dairy cooperatives, state departments and insurers do: a sick cow is milk the "
    "cooperative doesn't collect, and its milk centre is our distribution. Honestly: we've tested every flow end to end "
    "on real phones, but not yet with real farmers.",
    "0:55–2:05 · LIVE DEMO, one case. Point at the slide for 5 seconds: left is the farmer's chat app, right is the vet's "
    "phone, the bar at the bottom is where the case stands. Then switch to the laptop: 'Lakshmi has lumps on her face' "
    "-> two questions + a photo -> read-back, yes -> likely lumpy skin in Tamil voice. On the phone: the case card, "
    "Accept, the vet speaks English and the farmer hears Tamil.",
    "2:05–2:25 · Today farmers use neighbours, the drug shop or a 1962 phone queue. We answer by voice in seconds, in "
    "their language, and a real vet still sees it. Hard to copy: vets and milk centres put up our QR, and every case "
    "builds local data.",
    "2:25–2:40 · We start with one vet hospital in Kanchipuram: 100 farmers in 3 months, and 30% using it a second time.",
    "2:40–3:00 · The biggest risk is wrong advice: no medicines or doses, read-back first, cited official manuals, and a "
    "vet sees every case. If the AI is down, emergency words still trigger the 1962 alert and the case still reaches a vet.",
    "3:00–3:15 · What we don't know yet: will farmers trust it twice, and the real cost per case. Our ask: one vet "
    "hospital and one cooperative for a 3-month pilot. Free for farmers. A vet in the loop. Their language, their voice. "
    "[Stop. About 1:45 left for questions.]",
    "Appendix: only if asked how it works.",
]

notes = "for _s, _t in zip(prs.slides, NOTES):\n    _s.notes_slide.notes_text_frame.text = _t\n"
exec(compile(head + new_body + notes + "prs.save(OUT)" + tail, "make_jury_ppt", "exec"))
