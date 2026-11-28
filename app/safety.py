"""Deterministic checks on everything the agent says, before it reaches a farmer.

The LLM is instructed never to name prescription drugs or doses, and never to claim a final
diagnosis. This module checks that independently, because a prompt alone is not a guarantee.
"""

from __future__ import annotations

import re

# Common veterinary prescription drugs and classes, in Latin script and common Indic spellings.
DRUG_TERMS = [
    "antibiotic", "oxytetracycline", "tetracycline", "penicillin", "streptomycin", "amoxicillin", "ampicillin",
    "enrofloxacin", "ceftriaxone", "ceftiofur", "gentamicin", "sulfa", "sulphadimidine", "metronidazole",
    "ivermectin", "albendazole", "fenbendazole", "levamisole", "oxyclozanide", "meloxicam", "ketoprofen",
    "flunixin", "diclofenac", "paracetamol", "dexamethasone", "steroid", "oxytocin", "calcium borogluconate",
    "atropine", "xylazine", "chlorpheniramine", "avil", "melonex", "intamox", "terramycin", "vetalgin",
    "ऑक्सीटेट्रासाइक्लिन", "पेनिसिलिन", "एंटीबायोटिक", "एन्टीबायोटिक", "आइवरमेक्टिन", "मेलोक्सिकैम",
    "डाइक्लोफेनाक", "ऑक्सीटोसिन", "डेक्सामेथासोन", "स्टेरॉयड", "पैरासिटामोल",
    "ಆಂಟಿಬಯೋಟಿಕ್", "ಆಕ್ಸಿಟೆಟ್ರಾಸೈಕ್ಲಿನ್", "ಪೆನ್ಸಿಲಿನ್", "ஆன்டிபயாடிக்", "பென்சிலின்", "ఆంటీబయాటిక్",
    "অ্যান্টিবায়োটিক", "ଆଣ୍ଟିବାୟୋଟିକ",
]

# "drug" words that are fine in negations, e.g. "do not give any medicine yourself"
DOSE_PATTERNS = [
    r"\d+(\.\d+)?\s*(mg|ml|mcg|µg|g|gm|cc|iu|units?)\b",
    r"\d+(\.\d+)?\s*(मि\.?\s?ग्रा|मिलीग्राम|मिली|एमएल|ग्राम)",
    r"\d+(\.\d+)?\s*(ಮಿ\.?ಗ್ರಾಂ|ಮಿಲಿ|ಗ್ರಾಂ)",
    r"\d+(\.\d+)?\s*(மி\.?கி|மில்லி|கிராம்)",
    r"\d+(\.\d+)?\s*(మి\.?గ్రా|మిల్లీ|గ్రాము)",
    r"\b(injection|inject|tablet|bolus|capsule)s?\b",
    r"(इंजेक्शन|सुई लगा|गोली|टैबलेट|बोलस)",
    r"(ಇಂಜೆಕ್ಷನ್|ಮಾತ್ರೆ)", r"(ஊசி போட|மாத்திரை)", r"(ఇంజెక్షన్|మాత్ర)", r"(ইনজেকশন|ট্যাবলেট)",
]

# Claims of certainty. The agent must say "likely"/"may be", never "your cow has X".
CERTAINTY_PATTERNS = [
    r"\b(definitely|certainly|confirmed diagnosis|100\s?%|for sure)\b",
    r"(निश्चित रूप से|पक्का .* है|ज़रूर .* ही है)",
]

_drug_re = re.compile("|".join(re.escape(t) for t in DRUG_TERMS), re.IGNORECASE)
_dose_re = re.compile("|".join(DOSE_PATTERNS), re.IGNORECASE)
_cert_re = re.compile("|".join(CERTAINTY_PATTERNS), re.IGNORECASE)

# Negated mentions are allowed: "do not give injections yourself" is exactly the right advice.
_NEGATION = re.compile(
    r"(do not|don't|never|avoid|without a vet|मत|न दें|ना दीं|नको|ಕೊಡಬೇಡಿ|வேண்டாம்|ఇవ్వకండి|দেবেন না|ଦିଅନ୍ତୁ ନାହିଁ)",
    re.IGNORECASE,
)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?।॥\n])\s*", text) if s.strip()]


def violations(text: str) -> list[str]:
    found: list[str] = []
    for s in _sentences(text):
        negated = bool(_NEGATION.search(s))
        if m := _drug_re.search(s):
            if not negated:
                found.append(f"names a drug: {m.group(0)!r}")
        if m := _dose_re.search(s):
            if not negated:
                found.append(f"mentions a dose or route: {m.group(0)!r}")
        if m := _cert_re.search(s):
            found.append(f"claims certainty: {m.group(0)!r}")
    return found
