"""Small decisions about what the farmer said that must not be left to the AI alone:
did they really say yes, and which language are they speaking right now?"""

from __future__ import annotations

import re

from .textnorm import compile_any, norm

_END = r"(?=[\s,.।!?;]|$)"
_YES = compile_any([
    r"\b(?:yes|yeah|yep|yup|correct|right|true|exactly|ok|okay|sure|absolutely|of course)\b",
    r"\b(?:haan|han|haa|ji|sahi|theek|thik|avunu|houdu|howdu|aama|aamaam|sari|hoy|barobar|hyan)\b",
    r"हां|(?:^|\s)(?:हा|हं|जी|होय|हो जी)" + _END, r"^हो" + _END, r"सही|ठीक|बिल्कुल|बिलकुल|बरोबर",
    r"ಹೌದು|ಸರಿ|ಹೂಂ", r"ஆமா|ஆம்|சரி|உண்மை", r"అవును|ఔను|సరే|సరి|కరెక్ట్|నిజ",
    r"হ্যাঁ|হ্যা|হাঁ|ঠিক|(?:^|\s)(?:জি|হুম)" + _END, r"ହଁ|ଠିକ|ସତ",
])
# "not right", "सही नहीं": removed before looking for a yes
_NOT_YES = compile_any([
    r"\b(?:not|isn'?t|no longer)\s+(?:\w+\s+){0,1}(?:right|correct|true|ok|okay|sure)\b", r"\b(?:sahi|theek|thik)\s+(?:nahi|nahin|nai)\b",
    r"(?:सही|ठीक|बरोबर)\s+(?:नहीं|नही|नाही|नइखे)", r"ಸರಿ\s*(?:ಯಿಲ್ಲ|ಯಾಗಿಲ್ಲ|ಇಲ್ಲ|ಅಲ್ಲ)", r"சரி\s*(?:யில்லை|யில்ல|இல்லை|இல்ல|யல்ல)",
    r"సరి\s*(?:కాదు|లేదు|గా\s+లేదు)", r"ঠিক\s+(?:না|নয়|নেই)", r"ଠିକ\s+(?:ନୁହେଁ|ନାହ)",
])
_STARTS_NO = compile_any([
    r"^\s*(?:no|nope|wrong|incorrect|nahi|nahin)\b", r"^\s*(?:नहीं|नही|गलत|नाही|नइखे|ना)" + _END,
    r"^\s*(?:ಇಲ್ಲ|ತಪ್ಪು|இல்லை|இல்ல|தவறு|தப்பு|లేదు|కాదు|తప్పు|না|ভুল|ନା|ନାହିଁ|ଭୁଲ)" + _END,
])


def said_yes(*heard: str) -> bool:
    """True when the farmer's words (as spoken, or their English translation) contain a yes."""
    texts = [norm(h) for h in heard if h and h.strip()]
    if any(_STARTS_NO.search(t) for t in texts):
        return False
    return any(_YES.search(_NOT_YES.sub(" ", t)) for t in texts)


_SCRIPTS = [(0x0900, 0x097F, ("hi", "bho", "mr")), (0x0980, 0x09FF, ("bn",)), (0x0B00, 0x0B7F, ("or",)),
            (0x0B80, 0x0BFF, ("ta",)), (0x0C00, 0x0C7F, ("te",)), (0x0C80, 0x0CFF, ("kn",))]
_ENGLISH = set("the a an is are was has have had not and my she he it her his for from with what who how when tell me "
               "i you do does did can in of to on this that there since days day only please".split())


def spoken_languages(text: str, stt_lang: str | None = None) -> tuple[str, ...]:
    """The languages this message can be in, from its script: ("ta",), ("en",) or ("hi", "bho", "mr").
    () when it is too short to tell ("ok", "yes") or is an Indian language typed in English letters:
    the conversation then stays in the language it was in."""
    words = re.findall(r"\S+", text or "")
    if len(words) < 3:
        return ()
    counts: dict[tuple[str, ...], int] = {}
    latin = 0
    for ch in text:
        if ch.isascii():
            latin += ch.isalpha()
            continue
        for lo, hi, langs in _SCRIPTS:
            if lo <= ord(ch) <= hi:
                counts[langs] = counts.get(langs, 0) + 1
    best = max(counts, key=counts.get) if counts else ()
    if best and counts[best] >= latin:
        return best
    tokens = re.findall(r"[a-z']+", text.lower())
    if tokens and (stt_lang == "en" or sum(w in _ENGLISH for w in tokens) / len(tokens) >= 0.25):
        return ("en",)
    return ()
