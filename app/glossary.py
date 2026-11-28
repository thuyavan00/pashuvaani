"""Local words for animals, diseases and symptoms, mapped to standard terms.

The glossary is used two ways:
1. Hints are added to the agent prompt for any local term found in the transcript, so a dialect
   word such as "khurpaka" is read as foot-and-mouth disease rather than guessed at.
2. Matches are stored on the case for analytics (which words farmers use in which district).

Extend this list with Pashu Sakhis: it is the single biggest lever on understanding dialects.
"""

from __future__ import annotations

import re
import unicodedata

# local term (any script, lower-case) -> (standard English term, category)
GLOSSARY: dict[str, tuple[str, str]] = {
    # --- diseases ---
    "khurpaka": ("foot-and-mouth disease (FMD)", "disease"),
    "khurpaka muhpaka": ("foot-and-mouth disease (FMD)", "disease"),
    "खुरपका": ("foot-and-mouth disease (FMD)", "disease"),
    "मुँहपका": ("foot-and-mouth disease (FMD)", "disease"),
    "मुंहपका": ("foot-and-mouth disease (FMD)", "disease"),
    "लाळ्या खुरकत": ("foot-and-mouth disease (FMD)", "disease"),
    "लाळ खुरकत": ("foot-and-mouth disease (FMD)", "disease"),
    "ಕಾಲುಬಾಯಿ": ("foot-and-mouth disease (FMD)", "disease"),
    "ಕಾಲು ಬಾಯಿ ರೋಗ": ("foot-and-mouth disease (FMD)", "disease"),
    "கோமாரி": ("foot-and-mouth disease (FMD)", "disease"),
    "கால் வாய் நோய்": ("foot-and-mouth disease (FMD)", "disease"),
    "గాలికుంటు": ("foot-and-mouth disease (FMD)", "disease"),
    "খুরা রোগ": ("foot-and-mouth disease (FMD)", "disease"),
    "ଖୁରା ରୋଗ": ("foot-and-mouth disease (FMD)", "disease"),
    "lumpy": ("lumpy skin disease (LSD)", "disease"),
    "लम्पी": ("lumpy skin disease (LSD)", "disease"),
    "लंपी": ("lumpy skin disease (LSD)", "disease"),
    "ಲಂಪಿ": ("lumpy skin disease (LSD)", "disease"),
    "லம்பி": ("lumpy skin disease (LSD)", "disease"),
    "లంపీ": ("lumpy skin disease (LSD)", "disease"),
    "गलघोंटू": ("haemorrhagic septicaemia (HS)", "disease"),
    "galghotu": ("haemorrhagic septicaemia (HS)", "disease"),
    "घटसर्प": ("haemorrhagic septicaemia (HS)", "disease"),
    "ಗಂಟಲು ಬೇನೆ": ("haemorrhagic septicaemia (HS)", "disease"),
    "தொண்டை அடைப்பான்": ("haemorrhagic septicaemia (HS)", "disease"),
    "गिल्टी रोग": ("anthrax", "disease"),
    "ಅಡಪ್ಪ": ("anthrax", "disease"),
    "ranikhet": ("Newcastle disease (poultry)", "disease"),
    "रानीखेत": ("Newcastle disease (poultry)", "disease"),
    "बर्ड फ्लू": ("avian influenza (bird flu)", "disease"),
    "bird flu": ("avian influenza (bird flu)", "disease"),
    "बकरी प्लेग": ("peste des petits ruminants (PPR)", "disease"),
    "pps": ("peste des petits ruminants (PPR)", "disease"),
    "थनैला": ("mastitis", "disease"),
    "thanaila": ("mastitis", "disease"),
    "ಕೆಚ್ಚಲು ಬಾವು": ("mastitis", "disease"),
    "மடிநோய்": ("mastitis", "disease"),
    "पोटफुगी": ("bloat", "symptom"),
    "अफारा": ("bloat", "symptom"),
    "afara": ("bloat", "symptom"),
    "ಹೊಟ್ಟೆ ಉಬ್ಬರ": ("bloat", "symptom"),
    "வயிறு உப்புசம்": ("bloat", "symptom"),
    # --- symptoms ---
    "लंगड़ा": ("limping", "symptom"),
    "लंगड़ाना": ("limping", "symptom"),
    "langda": ("limping", "symptom"),
    "ಕುಂಟು": ("limping", "symptom"),
    "நொண்டி": ("limping", "symptom"),
    "झाग": ("foaming at the mouth", "symptom"),
    "jhaag": ("foaming at the mouth", "symptom"),
    "लार": ("drooling saliva", "symptom"),
    "ಜೊಲ್ಲು": ("drooling saliva", "symptom"),
    "எச்சில்": ("drooling saliva", "symptom"),
    "छाले": ("blisters", "symptom"),
    "chhale": ("blisters", "symptom"),
    "ಗುಳ್ಳೆ": ("blisters", "symptom"),
    "கொப்புளம்": ("blisters", "symptom"),
    "गाँठ": ("skin nodules / lumps", "symptom"),
    "गांठ": ("skin nodules / lumps", "symptom"),
    "ಗಂಟು": ("skin nodules / lumps", "symptom"),
    "கட்டி": ("skin nodules / lumps", "symptom"),
    "बुखार": ("fever", "symptom"),
    "ताप": ("fever", "symptom"),
    "ಜ್ವರ": ("fever", "symptom"),
    "காய்ச்சல்": ("fever", "symptom"),
    "జ్వరం": ("fever", "symptom"),
    "জ্বর": ("fever", "symptom"),
    "ଜ୍ୱର": ("fever", "symptom"),
    "दस्त": ("diarrhoea", "symptom"),
    "पतला गोबर": ("diarrhoea", "symptom"),
    "ಭೇದಿ": ("diarrhoea", "symptom"),
    "கழிச்சல்": ("diarrhoea", "symptom"),
    "चारा नहीं खा रही": ("not eating", "symptom"),
    "चारा छोड़ दिया": ("not eating", "symptom"),
    "ಮೇವು ತಿನ್ನುತ್ತಿಲ್ಲ": ("not eating", "symptom"),
    "தீவனம் சாப்பிடவில்லை": ("not eating", "symptom"),
    "दूध कम": ("reduced milk yield", "symptom"),
    "दूध घट": ("reduced milk yield", "symptom"),
    "ಹಾಲು ಕಡಿಮೆ": ("reduced milk yield", "symptom"),
    "பால் குறைவு": ("reduced milk yield", "symptom"),
    "जुगाली नहीं": ("not chewing cud (rumination stopped)", "symptom"),
    "ಮೆಲುಕು ಹಾಕುತ್ತಿಲ್ಲ": ("not chewing cud (rumination stopped)", "symptom"),
    "அசை போடவில்லை": ("not chewing cud (rumination stopped)", "symptom"),
    # --- animals ---
    "गाय": ("cow", "animal"), "gaay": ("cow", "animal"), "ಹಸು": ("cow", "animal"), "பசு": ("cow", "animal"),
    "மாடு": ("cow", "animal"), "ఆవు": ("cow", "animal"), "গরু": ("cow", "animal"), "ଗାଈ": ("cow", "animal"),
    "भैंस": ("buffalo", "animal"), "bhains": ("buffalo", "animal"), "म्हैस": ("buffalo", "animal"),
    "ಎಮ್ಮೆ": ("buffalo", "animal"), "எருமை": ("buffalo", "animal"), "గేదె": ("buffalo", "animal"),
    "মহিষ": ("buffalo", "animal"), "ମଇଁଷି": ("buffalo", "animal"),
    "बकरी": ("goat", "animal"), "bakri": ("goat", "animal"), "शेळी": ("goat", "animal"),
    "ಮೇಕೆ": ("goat", "animal"), "ஆடு": ("goat", "animal"), "మేక": ("goat", "animal"), "ছাগল": ("goat", "animal"),
    "भेड़": ("sheep", "animal"), "मेंढी": ("sheep", "animal"), "ಕುರಿ": ("sheep", "animal"),
    "செம்மறி": ("sheep", "animal"), "గొర్రె": ("sheep", "animal"),
    "सूअर": ("pig", "animal"), "डुक्कर": ("pig", "animal"), "ಹಂದಿ": ("pig", "animal"), "பன்றி": ("pig", "animal"),
    "मुर्गी": ("poultry (hen)", "animal"), "कोंबडी": ("poultry (hen)", "animal"), "ಕೋಳಿ": ("poultry (hen)", "animal"),
    "கோழி": ("poultry (hen)", "animal"), "కోడి": ("poultry (hen)", "animal"), "মুরগি": ("poultry (hen)", "animal"),
}


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


_SORTED = sorted(GLOSSARY.items(), key=lambda kv: -len(kv[0]))


def find_terms(text: str) -> list[dict[str, str]]:
    """Return glossary hits in the transcript, longest match first, without overlaps."""
    t = _norm(text)
    hits: list[dict[str, str]] = []
    taken: list[tuple[int, int]] = []
    for term, (standard, cat) in _SORTED:
        nt = _norm(term)
        # Latin-script terms need word boundaries ("pps" must not match inside "apps")
        pattern = rf"\b{re.escape(nt)}\b" if nt.isascii() else re.escape(nt)
        for m in re.finditer(pattern, t):
            span = (m.start(), m.end())
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            taken.append(span)
            hits.append({"local": term, "standard": standard, "category": cat})
    return hits


def prompt_hints(text: str) -> str:
    hits = find_terms(text)
    if not hits:
        return ""
    seen = set()
    lines = []
    for h in hits:
        if h["local"] in seen:
            continue
        seen.add(h["local"])
        lines.append(f'- "{h["local"]}" means {h["standard"]} ({h["category"]})')
    return "Local terms found in what the farmer said:\n" + "\n".join(lines)
