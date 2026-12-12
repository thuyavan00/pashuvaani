"""Emergency signs, found without any AI.

When the AI cannot answer (no key, an outage, or every answer it gave failed the safety checks), the case
still goes to the doctor. Before this, every such case was "yellow, a vet will call you". This module reads
what the farmer said, with plain word lists in English, Hindi, Tamil and the glossary's local words, so that
an animal that cannot stand, is bloated, bleeding, poisoned or struggling to give birth is still marked red
and the farmer is told to call 1962 right away. Likely reportable diseases (foot-and-mouth, lumpy skin,
bird flu...) are also caught, so the animal is isolated and the outbreak map still counts the case.

It only ever raises the urgency; it never gives treatment advice.
"""

from __future__ import annotations

import re
import unicodedata

from . import glossary

# emergency sign -> words for it (lower case; Latin words match whole words only)
RED_FLAGS: dict[str, list[str]] = {
    "cannot stand": ["cannot stand", "can't stand", "not standing", "unable to stand", "fallen down", "lying down and not getting up",
                     "उठ नहीं", "खड़ी नहीं", "खड़ा नहीं", "गिर गई", "गिर गया",
                     "எழுந்திருக்க முடியவில்லை", "எழ முடியவில்லை", "நிற்க முடியவில்லை", "படுத்தே கிடக்கிறது"],
    "bloat": ["bloat", "bloated", "swollen belly", "stomach swollen", "अफारा", "afara", "पेट फूल", "पोटफुगी",
              "வயிறு உப்புசம்", "வயிறு வீங்கி", "ಹೊಟ್ಟೆ ಉಬ್ಬರ"],
    "breathing trouble": ["not breathing", "difficulty breathing", "breathing hard", "gasping", "सांस नहीं", "साँस नहीं",
                          "सांस लेने में", "साँस लेने में", "हांफ", "மூச்சு விட முடியவில்லை", "மூச்சு திணறல்", "மூச்சுத் திணறல்"],
    "bleeding": ["bleeding", "blood coming", "खून बह", "खून आ", "ரத்தம் வருகிறது", "இரத்தம் வருகிறது", "ரத்தப்போக்கு"],
    "difficult birth": ["calf stuck", "difficult birth", "difficult calving", "cannot deliver", "बच्चा फंस", "बच्चा अटक",
                        "ब्याने में", "கன்று சிக்கி", "கன்று மாட்டிக்கொண்டு", "பிரசவ சிக்கல்"],
    "poisoning": ["poison", "poisoned", "pesticide", "ate plastic", "जहर", "ज़हर", "कीटनाशक", "விஷம்", "பூச்சிக்கொல்லி"],
    "convulsions": ["convulsion", "convulsions", "having fits", "seizure", "shaking violently", "दौरा", "झटके", "வலிப்பு"],
    "snake bite": ["snake bite", "snakebite", "bitten by a snake", "सांप ने काट", "साँप ने काट", "பாம்பு கடி", "பாம்பு கடித்து"],
    "sudden deaths": ["died suddenly", "suddenly died", "many died", "अचानक मर", "திடீரென இறந்", "செத்துப்போச்சு"],
}

# glossary diseases -> the reportable disease code the case uses
_REPORTABLE = {
    "foot-and-mouth": "fmd", "lumpy skin": "lumpy_skin", "bird flu": "bird_flu", "avian influenza": "bird_flu",
    "ppr": "ppr", "peste des petits": "ppr", "anthrax": "anthrax",
}


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower()


def _has(text: str, word: str) -> bool:
    w = _norm(word)
    return bool(re.search(rf"\b{re.escape(w)}\b", text)) if w.isascii() else w in text


def red_flags(text: str) -> list[str]:
    """The emergency signs in what the farmer said, e.g. ["bloat", "cannot stand"]."""
    t = _norm(text)
    found = [sign for sign, words in RED_FLAGS.items() if any(_has(t, w) for w in words)]
    for hit in glossary.find_terms(text):            # local words the glossary knows, e.g. "afara" -> bloat
        if hit["category"] == "symptom" and hit["standard"] == "bloat" and "bloat" not in found:
            found.append("bloat")
    return found


def reportable(text: str) -> str:
    """A likely reportable disease named in what the farmer said ("none" if none)."""
    for hit in glossary.find_terms(text):
        if hit["category"] != "disease":
            continue
        name = hit["standard"].lower()
        for key, code in _REPORTABLE.items():
            if key in name:
                return code
    return "none"
