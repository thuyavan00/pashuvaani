"""Deterministic checks on everything the agent says, before it reaches a farmer.

The LLM is instructed never to name prescription drugs or doses, and never to claim a final
diagnosis. This module checks that independently, because a prompt alone is not a guarantee.

A drug or dose is only allowed when that same piece of the sentence tells the farmer NOT to give it ("do not
give any injection yourself") or leaves it to the vet ("only a vet can decide about injections"). A "do not"
elsewhere does not count: "do not worry, give her penicillin" is blocked.
"""

from __future__ import annotations

import re

from .textnorm import compile_any, spelling

# Common veterinary prescription drugs and classes, in Latin script and common Indic spellings.
DRUG_TERMS = [
    "antibiotic", "oxytetracycline", "tetracycline", "penicillin", "streptomycin", "amoxicillin", "amoxycillin", "ampicillin",
    "enrofloxacin", "ciprofloxacin", "ceftriaxone", "ceftiofur", "gentamicin", "sulfa", "sulphadimidine", "metronidazole",
    "ivermectin", "albendazole", "fenbendazole", "levamisole", "oxyclozanide", "meloxicam", "ketoprofen",
    "flunixin", "diclofenac", "nimesulide", "ibuprofen", "aspirin", "paracetamol", "dexamethasone", "steroid", "oxytocin",
    "calcium borogluconate", "painkiller", "pain killer",
    "atropine", "xylazine", "chlorpheniramine", "avil", "melonex", "intamox", "terramycin", "vetalgin", "dolo", "crocin",
    # Devanagari (Hindi, Bhojpuri, Marathi)
    "टेट्रासाइक्लिन", "पेनिसिलिन", "पेनिसिलीन", "पेनिसिलि", "एंटीबायोटिक", "एन्टीबायोटिक", "अँटिबायोटिक", "प्रतिजैविक", "एमोक्सिसिलिन", "अमोक्सिसिलिन",
    "आइवरमेक्टिन", "मेलोक्सिकैम", "मेलोक्सिकाम", "डाइक्लोफेनाक", "ऑक्सीटोसिन", "डेक्सामेथासोन", "स्टेरॉयड", "पैरासिटामोल", "पॅरासिटामॉल", "पेनकिलर",
    # Tamil
    "ஆன்டிபயாடிக்", "ஆண்டிபயாட்டிக்", "ஆன்டிபயாட்டிக்", "நுண்ணுயிர் எதிர்ப்பி", "பென்சிலின்", "பெனிசிலின்", "டெட்ராசைக்ளின்", "மெலோக்சிகாம்", "பாராசிட்டமால்", "ஸ்டீராய்டு", "ஆக்ஸிடாசின்",
    # Telugu
    "యాంటీబయాటిక్", "ఆంటీబయాటిక్", "యాంటిబయాటిక్", "పెన్సిలిన్", "పెనిసిలిన్", "టెట్రాసైక్లిన్", "మెలోక్సికామ్", "పారాసిటమాల్", "పారాసెటమాల్", "స్టెరాయిడ్", "ఆక్సిటోసిన్",
    # Kannada
    "ಆಂಟಿಬಯೋಟಿಕ್", "ಆ್ಯಂಟಿಬಯೋಟಿಕ್", "ಆಂಟಿಬಯಾಟಿಕ್", "ಪ್ರತಿಜೀವಕ", "ಟೆಟ್ರಾಸೈಕ್ಲಿನ್", "ಪೆನ್ಸಿಲಿನ್", "ಪೆನಿಸಿಲಿನ್", "ಮೆಲೋಕ್ಸಿಕಾಮ್", "ಪ್ಯಾರಾಸಿಟಮಾಲ್", "ಪ್ಯಾರಸಿಟಮಾಲ್", "ಸ್ಟೀರಾಯ್ಡ್", "ಆಕ್ಸಿಟೋಸಿನ್",
    # Bengali
    "অ্যান্টিবায়োটিক", "এন্টিবায়োটিক", "পেনিসিলিন", "টেট্রাসাইক্লিন", "মেলোক্সিকাম", "প্যারাসিটামল", "স্টেরয়েড", "অক্সিটোসিন",
    # Odia
    "ଆଣ୍ଟିବାୟୋଟିକ", "ଆଣ୍ଟିବାଇଓଟିକ", "ପେନିସିଲିନ", "ଟେଟ୍ରାସାଇକ୍ଲିନ", "ମେଲୋକ୍ସିକାମ", "ପାରାସିଟାମୋଲ", "ଷ୍ଟେରଏଡ",
]

DOSE_PATTERNS = [
    r"\d+(\.\d+)?\s*(mg|ml|mcg|µg|g|gm|cc|iu|units?)\b",
    r"\d+(\.\d+)?\s*(मि\.?\s?ग्रा|मिलीग्राम|मिली|एमएल|ग्राम)",
    r"\d+(\.\d+)?\s*(ಮಿ\.?ಗ್ರಾಂ|ಮಿಲಿ|ಎಂಎಲ್|ಗ್ರಾಂ)",
    r"\d+(\.\d+)?\s*(மி\.?கி|மில்லி|எம்எல்|கிராம்)",
    r"\d+(\.\d+)?\s*(మి\.?గ్రా|మిల్లీ|ఎంఎల్|గ్రాము)",
    r"\d+(\.\d+)?\s*(মি\.?গ্রা|মিলি|এমএল|গ্রাম)", r"\d+(\.\d+)?\s*(ମିଲି|ଏମଏଲ|ଗ୍ରାମ)",
    r"\b(injection|inject|tablet|bolus|capsule)s?\b",
    r"(इंजेक्शन|इंजेक्षन|सुई\s+(?:लग|लगा|दे|दो)|गोली|गोळी|गोळ्या|टैबलेट|टॅब्लेट|बोलस)",
    r"(ಇಂಜೆಕ್ಷನ್|ಚುಚ್ಚುಮದ್ದು|ಮಾತ್ರೆ)", r"(ஊசி\s*(?:போட|போடு|மருந்து)|மாத்திரை)", r"(ఇంజెక్షన్|సూది\s*మందు|మాత్రలు|మాత్ర\s|టాబ్లెట్)",
    r"(ইনজেকশন|ইঞ্জেকশন|ট্যাবলেট|বড়ি)", r"(ଇଞ୍ଜେକ୍ସନ|ଇଞ୍ଜେକସନ|ଟାବଲେଟ|ବଟିକା)",
]

# Claims of certainty. The agent must say "likely"/"may be", never "your cow has X".
CERTAINTY_PATTERNS = [
    r"\b(definitely|certainly|confirmed diagnosis|100\s?%|for sure)\b",
    r"(निश्चित रूप से|पक्का .* है|ज़रूर .* ही है)",
]
_DISEASE = (r"(?:foot[- ]and[- ]mouth|fmd|lumpy skin|mastitis|anthrax|bird flu|ppr|goat plague|black quarter|"
            r"h(?:a?)emorrhagic septic(?:a?)emia|brucellosis|rabies|pneumonia)")
_DIAGNOSIS = re.compile(rf"\b(?:has|have|is suffering from|it is|it's|this is)\s+(?:got\s+)?{_DISEASE}\b", re.IGNORECASE)
_HEDGE = re.compile(r"\b(?:may|might|could|likely|probably|possibly|looks? like|seems?|suspect\w*|signs? of|if)\b", re.IGNORECASE)

_drug_re = re.compile("|".join(rf"\b{re.escape(t)}" if t.isascii() else re.escape(spelling(t)) for t in DRUG_TERMS), re.IGNORECASE)
_dose_re = compile_any(DOSE_PATTERNS)
_amount_re = compile_any(DOSE_PATTERNS[:7])
_cert_re = compile_any(CERTAINTY_PATTERNS)

# A verb that tells the farmer to give or use something
_GIVE = compile_any([
    r"\b(?:give|giving|use|using|inject|apply|feed|put|administer|start|try|buy|take|mix)\b",
    r"दें|दे\s+दो|दो(?=[\s,.।!?]|$)|दीजिए|दीजिये|दे\s+सकते|लगवा|लगाए|लगाओ|लगा\s+दो|लगा\s+दें|खिला|पिला|द्या(?=[\s,.।!?]|$)|दिउ|दीं(?=[\s,.।!?]|$)",
    r"கொடு|போடு|போட|தாருங்க|தரவும்", r"ಕೊಡ|ಕೊಟ್ಟ|ನೀಡ|ಹಾಕ", r"ఇవ్వ|ఇవ్వండి|వేయ|వాడ", r"দিন(?=[\s,.।!?]|$)|দাও|দেবেন|দিতে|খাওয়া",
    r"ଦିଅ|ଦେବେ|ଖୁଆ",
])
# The same verb, refused: "do not give", "मत दो", "கொடுக்க வேண்டாம்"
_REFUSED = compile_any([
    r"\b(?:do not|don'?t|never|should not|shouldn'?t|must not|cannot|can'?t)\s+(?:(?:ever|also|just|even|try\s+to|yourself)\s+){0,2}(?:give|use|inject|apply|feed|put|administer|start|try|buy|take|mix)\b",
    r"\bavoid\s+(?:giving\s+|using\s+)?", r"\bno\s+(?:(?:other|human|home)\s+)?(?=injection|tablet|antibiotic|painkiller|capsule|bolus|steroid)", r"\bwithout\s+(?:giving|using)\b",
    r"(?<![^\s,.।])(?:मत|न|ना|नहीं)\s+(?:दें|दो|दीजिए|दीजिये|दीं|लगा[^\s,.।]*|लगवा[^\s,.।]*|खिला[^\s,.।]*|पिला[^\s,.।]*)(?:\s+(?:दें|दो))?",
    r"(?:दे|लगा|लगवा|खिला|पिला)[^\s,.।]*\s+(?:मत|नहीं|नाही)", r"(?:देऊ|लावू|टोचू)\s+(?:नका|नये)", r"नको",
    r"(?:கொடு|போடு|போட)[^\s,.]*\s*(?:வேண்டாம்|கூடாது|வேணாம்|வேண்டாங்க)", r"(?:கொடுக்க|போட)ாதீர்கள்|(?:கொடுக்க|போட)ாதீங்க",
    r"(?:ಕೊಡ|ನೀಡ|ಹಾಕ)(?:ಬೇಡಿ|ಬೇಡ|ಬಾರದು)", r"(?:ఇవ్వ|వేయ|వాడ)(?:కండి|కూడదు|వద్దు)", r"(?:দেবেন|দিবেন|দেওয়া|খাওয়াবেন)\s+(?:না|যাবে\s+না)",
    r"(?:ଦିଅନ୍ତୁ|ଦେବେ|ଦିଅ)\s+ନାହିଁ",
])
_VET_DECIDES = compile_any([
    r"\bonly\s+(?:a|the|your)?\s*(?:\w+\s+)?(?:vet|doctor|veterinarian)\b", r"\b(?:vet|doctor)\s+(?:will|can|should|must)\s+(?:decide|choose|prescribe|tell)\b",
    r"(?:केवल|सिर्फ|सिर्फ़|फक्त)\s+(?:पशु\s+)?(?:डॉक्टर|डाक्टर)|(?:डॉक्टर|डाक्टर)\s+(?:ही|च)(?=\s)|डॉक्टरच", r"மருத்துவர்?(?:ால்)?\s*(?:மட்டுமே|மட்டும்|தான்)",
    r"ವೈದ್ಯರು?\s+ಮಾತ್ರ|ವೈದ್ಯರೇ", r"(?:వైద్యుడు|వైద్యులు|డాక్టర్)\s+మాత్రమే", r"(?:শুধু|কেবল|শুধুমাত্র)\s+(?:পশু\s+)?(?:ডাক্তার|চিকিৎসক)", r"କେବଳ\s+(?:ପଶୁ\s+)?ଡାକ୍ତର",
])

_JOINER = compile_any([
    r"[,;:—–]", r"\b(?:and|but|then|instead|so)\b", r"(?<=\s)(?:और|लेकिन|पर|मगर|बल्कि|फिर|आणि|पण|आ)(?=\s)", r"(?<=\s)(?:மற்றும்|ஆனால்|பிறகு)(?=\s)",
    r"(?<=\s)(?:ಮತ್ತು|ಆದರೆ|ನಂತರ)(?=\s)", r"(?<=\s)(?:మరియు|కానీ|తర్వాత)(?=\s)", r"(?<=\s)(?:এবং|আর|কিন্তু|তারপর)(?=\s)", r"(?<=\s)(?:ଏବଂ|କିନ୍ତୁ|ଆଉ)(?=\s)",
])


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?।॥\n])\s*", text) if s.strip()]


def _instructions(sentence: str) -> list[str]:
    """Split a sentence into separate instructions, each with its own giving verb. A piece without one belongs
    to its neighbour, so "do not give penicillin, tablets or injections" stays one instruction."""
    out: list[str] = []
    pending = ""
    for piece in _JOINER.split(sentence):
        pending = f"{pending} {piece}".strip()
        if _GIVE.search(piece) or _REFUSED.search(piece):
            out.append(pending)
            pending = ""
    if pending:
        if out:
            out[-1] += f" {pending}"
        else:
            out.append(pending)
    return out


def _allowed(instruction: str) -> bool:
    if _VET_DECIDES.search(instruction) and not _amount_re.search(instruction):
        return True
    rest, refused = _REFUSED.subn(" ", instruction)
    return bool(refused) and not _GIVE.search(rest)


def violations(text: str) -> list[str]:
    found: list[str] = []
    for s in _sentences(spelling(text)):
        for part in _instructions(s):
            drug, dose = _drug_re.search(part), _dose_re.search(part)
            if (drug or dose) and not _allowed(part):
                if drug:
                    found.append(f"names a drug: {drug.group(0)!r}")
                if dose:
                    found.append(f"mentions a dose or route: {dose.group(0)!r}")
        if m := _cert_re.search(s):
            found.append(f"claims certainty: {m.group(0)!r}")
        if (m := _DIAGNOSIS.search(s)) and not _HEDGE.search(s):
            found.append(f"claims a diagnosis (say 'may be'): {m.group(0)!r}")
    return found
