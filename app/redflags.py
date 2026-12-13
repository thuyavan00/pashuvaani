"""Emergency signs, found without any AI, in all nine languages.

Used in two ways:
1. The AI cannot answer (no key, an outage, a used-up limit, or every answer failed the safety checks): an
   animal that cannot stand, is bloated, bleeding, poisoned or struggling to give birth is still marked red and
   the farmer is told to call 1962. Likely reportable diseases are caught too.
2. The AI does answer: its urgency may not be lower than what the farmer's own words call for (`minimum_urgency`).

It only ever raises the urgency; it never gives treatment advice. Patterns are matched on normalised text
(app/textnorm.py). Native speakers should review and extend them, like the glossary.
"""

from __future__ import annotations

import re

from . import glossary
from .textnorm import compile_any, norm

# Words that may stand between "stand" and "not" without changing the meaning. Anything else may not, so
# "she is standing but not eating" is not read as "not standing".
_EN = r"(?:(?:be|been|able|to|even|properly|really|at|all|on|her|his|its|own)\s+){0,3}"
_LA = r"(?:(?:ho|hi|bhi|pa|paa|pati|paati|rahi|raha|sakti|sakta|kar)\s+){0,3}"
_HI = r"(?:(?:हो|ही|भी|पा|पाती|पाता|रही|रहा|सकती|सकता|सक|कर|होत|राहत|राहू|राहता|शकत|शकते|येत)\s+){0,3}"
_1 = r"(?:[^\s,.।!?;]+\s+){0,1}"     # at most one word in between
_2 = r"(?:[^\s,.।!?;]+\s+){0,2}"
_END = r"(?=[\s,.।!?;]|$)"

_PATTERNS: dict[str, list[str]] = {
    "cannot stand": [
        rf"\b(?:can\s?not|can'?t|couldn'?t|could not|unable|not|won'?t|doesn'?t|isn'?t|refus\w+)\s+{_EN}(?:stand(?:ing)?|get(?:ting)?\s+up|rise)\b",
        r"\bcollapsed?\b", r"\b(?:fallen|fell)\s+(?:down|over)\b", r"\blying down and not getting up\b",
        rf"\b(?:khad[aeiy]+|khari|uth\w*)\s+{_LA}(?:nahi|nahin|nahee|nai)\b", rf"\b(?:nahi|nahin)\s+{_LA}(?:uth\w*|khad[aeiy]+)\b",
        r"\bgir\s+(?:gayi|gaya|gai|padi|pada)\b",
        rf"(?:उठ|खड़ी|खड़ा|खड़े|उभी|उभा|उभे)[^\s,.।]*\s+{_HI}(?:नहीं|नही|नाही|नइखे|नईखे)", rf"(?:नहीं|नही|नइखे)\s+{_HI}(?:उठ|खड़ी|खड़ा)",
        r"गिर\s+(?:गई|गयी|गया|गइल|पड़ी|पड़ा)", r"कोसळ",
        rf"(?:எழ|எழுந்|எந்திரி)[^\s,.]*\s+{_1}(?:முடியவில்லை|முடியல|முடியாம|மாட்டே)", r"எழவில்லை|எழுந்திருக்கவில்லை|எழுந்திருக்கல|எந்திரிக்கல",
        r"எழுந்து\s+(?:நிற்க|நிக்க)(?:வில்லை|ல|\s*முடிய)", rf"(?:மாடு|ஆடு|பசு|எருமை|கன்று)\s+{_1}(?:நிற்க|நிக்க)(?:வில்லை|ல|\s*முடிய)", r"படுத்தே\s+கிட",
        r"ಎದ್ದೇಳ[^\s,.]*ಲ್ಲ", r"ಎದ್ದೇಳ[^\s,.]*\s+(?:ಆಗ|ಸಾಧ್ಯ)[^\s,.]*ಲ್ಲ", r"ಎದ್ದು\s+ನಿಲ್ಲ[^\s,.]*ಲ್ಲ", r"ಎದ್ದು\s+ನಿಲ್ಲ[^\s,.]*\s+ಆಗ[^\s,.]*ಲ್ಲ", r"ಏಳ(?:ುತ್ತಿಲ್ಲ|ಲು\s+ಆಗ|ಲಾಗ)", r"ಕುಸಿದು",
        r"లేవలే", r"లేవ(?:డం|టం)\s+లేదు", r"లేవట్లేదు", r"నిలబడలే", r"నిలబడ(?:డం|టం)\s+లేదు", r"నిలబడట్లేదు", r"కుప్పకూలి",
        r"(?:উঠতে|দাঁড়াতে)\s+(?:পার|চা)[^\s,.।]*\s+না", r"(?:উঠছে|দাঁড়াচ্ছে)\s+না", r"পড়ে\s+(?:গেছে|গিয়েছে)",
        r"(?:ଉଠି|ଠିଆ\s*ହୋଇ|ଛିଡ଼ା\s*ହୋଇ)\s*ପାରୁ\s*ନାହ", r"ଉଠୁ\s*ନାହ", r"ପଡ଼ି\s*(?:ଯାଇ|ଗଲା)",
    ],
    "bloat": [
        r"\bbloat(?:ed|ing)?\b", r"\b(?:stomach|belly|tummy|abdomen)\s+(?:(?!not\b|no\b)\w+\s+){0,3}(?:swollen|swelling|swelled|swelling|blown|inflated)\b",
        r"\b(?:swollen|swelling|blown up)\s+(?:\w+\s+){0,2}(?:stomach|belly|tummy|abdomen)\b",
        r"\bpet\s+(?:(?!nahi)\w+\s+){0,2}(?:ph|f)(?:oo|u)l\w*", r"\b(?:afara|aphara|afra)\b",
        r"अफारा|अफरा", r"(?:पेट|पोट)\s+(?:(?:बहुत|खूप|एकदम|काफी|ज्यादा)\s+)?(?:फूल|फुल|फुग|सूज|सुज)", r"पोटफुग",
        rf"வயிறு\s+{_1}(?:உப்ப|உப்பு|வீங்|ஊதி)", r"வயிற்று\s+(?:உப்புசம்|வீக்கம்)",
        rf"ಹೊಟ್ಟೆ\s+{_1}(?:ಉಬ್ಬ|ಊದ)", rf"(?:కడుపు|పొట్ట)\s+{_1}(?:ఉబ్బ|వాచ|వాపు)",
        rf"পেট\s+{_1}(?:ফুল|ফাঁপ|ফেঁপ|ফোলা)", rf"ପେଟ\s+{_1}(?:ଫୁଲ|ଫାମ୍ପ)",
    ],
    "breathing trouble": [
        r"\b(?:not|can'?t|cannot|difficulty|trouble|hard|problem|struggling|unable)\s+(?:(?:in|to|with|her|his|for)\s+){0,2}breath\w*",
        r"\bbreath\w*\s+(?:(?!not\b)\w+\s+){0,1}(?:hard|heavily|difficult\w*|trouble|problem)\b", r"\bgasping\b", r"\bchoking\b",
        r"\bsa+ns\s+(?:\w+\s+){0,2}(?:nahi|nahin|taklif|dikkat|phool|phul)\w*",
        rf"(?:सांस|श्वास)\s+{_2}(?:नहीं|नही|नाही|नइखे|तकलीफ|दिक्कत|मुश्किल|फूल|फुल|त्रास)", r"हांफ|दम\s+(?:घुट|लाग)",
        rf"மூச்சு[^\s,.]*\s+{_1}(?:முடிய|திணற|வாங்க|கஷ்ட|சிரம)", r"மூச்சுத்திணற",
        rf"ಉಸಿರಾ[^\s,.]*\s+{_1}(?:ಕಷ್ಟ|ತೊಂದರೆ|ಆಗುತ್ತಿಲ್ಲ|ಆಗಲ್ಲ)", r"ಏದುಸಿರು",
        rf"(?:ఊపిరి|శ్వాస)[^\s,.]*\s+{_1}(?:ఆడట్లే|ఆడడం\s+లే|ఆడటం\s+లే|ఆడక|కష్ట|ఇబ్బంది|అందడం\s+లే)", r"ఆయాస",
        rf"(?:নিঃশ্বাস|শ্বাস)[^\s,.।]*\s+{_1}(?:কষ্ট|পারছে\s+না|সমস্যা)", r"হাঁপা", rf"ଶ୍ୱାସ[^\s,.।]*\s+{_1}(?:କଷ୍ଟ|ପାରୁ)",
    ],
    "bleeding": [
        r"\bbleed(?:ing|s)?\b", r"\bblood\s+(?:(?!not\b)\w+\s+){0,2}(?:coming|flowing|pouring|dripping|from)\b",
        r"\bkho+n\s+(?:(?!nahi)\w+\s+){0,1}(?:beh|bah|nikal|aa|ar)\w*",
        r"(?:खून|रक्त|रगत)\s+(?:बह|आ\s|आ$|आवत|निकल|येत|वाह|गळ)",
        rf"(?:ரத்தம்|இரத்தம்)\s+{_1}(?:வரு|வடி|கொட்ட|ஒழுக)", r"ரத்தப்போக்கு", rf"ರಕ್ತ\s+{_1}(?:ಬರುತ್ತಿದೆ|ಬರ್ತಿದೆ|ಸುರಿ|ಸೋರ|ಹರಿ)", r"ರಕ್ತಸ್ರಾವ",
        rf"(?:రక్తం|నెత్తురు)\s+{_1}(?:వస్త|కారు|పోతో)", r"రక్తస్రావ", rf"রক্ত\s+{_1}(?:পড়ছে|বের\s|বেরো|ঝর|আসছে)", r"রক্তক্ষরণ",
        rf"ରକ୍ତ\s+{_1}(?:ବାହାର|ବହୁ|ପଡ଼ୁ|ଆସୁ)", r"ରକ୍ତସ୍ରାବ",
    ],
    # blood from the nose or mouth: a classic sign of anthrax or haemorrhagic septicaemia, never "a little scratch"
    "bleeding from nose or mouth": [
        r"\bnose\s?bleed\w*", r"\b(?:bleed\w*|blood\w*)\s+(?:\w+\s+){0,4}(?:nose|nostrils?|mouth)\b",
        r"\b(?:nose|nostrils?|mouth)\s+(?:\w+\s+){0,2}(?:bleed\w*|blood\w*)\b",
        r"\b(?:naak|muh|munh|mooh)\s+(?:\w+\s+){0,2}kho+n\b",
        rf"(?:नाक|मुँह|मुंह|तोंड)\S*\s+{_2}(?:खून|रक्त|रगत)", rf"(?:खून|रक्त|रगत)\s+{_2}(?:नाक|मुँह|मुंह|तोंड)",
        rf"(?:மூக்கு|மூக்கில்|மூக்கிலிருந்து|வாய்|வாயில்|வாயிலிருந்து)\S*\s+{_2}(?:ரத்த|இரத்த)",
        rf"(?:ಮೂಗು|ಮೂಗಿನ|ಬಾಯಿ)\S*\s+{_2}ರಕ್ತ", rf"(?:ముక్కు|నోటి|నోరు)\S*\s+{_2}(?:రక్త|నెత్తురు)",
        rf"(?:নাক|মুখ)\S*\s+{_2}রক্ত", rf"(?:ନାକ|ପାଟି)\S*\s+{_2}ରକ୍ତ",
    ],
    "difficult birth": [
        r"\b(?:calf|kid|baby|lamb)\s+(?:(?!not\s+stuck)\w+\s+){0,2}(?:stuck|not\s+coming\s+out)\b", r"\bdifficult\s+(?:birth|calving|delivery|labou?r)\b",
        r"\b(?:cannot|can'?t|unable\s+to)\s+(?:deliver|give\s+birth|calve)\b",
        r"\bbach+h?[dr]?[aei]\w*\s+(?:(?!nahi)\w+\s+){0,1}(?:ph|f)an?s\w*", r"\bbach+h?[dr]?[aei]\w*\s+atak\w*",
        rf"(?:बच्चा|बछड़ा|बछिया|बछड़े|पाड़ा|वासरू|वासरु|पिल्लू|रेडकू)\s+{_1}(?:फंस|फस|अटक|अडक)", r"ब्याने\s+(?:में|मे)",
        rf"(?:கன்று|குட்டி)\s+{_1}(?:சிக்கி|மாட்டி|வெளியே\s+வரவில்லை|வெளியே\s+வரல)", r"பிரசவ\s+சிக்கல்",
        rf"(?:ಕರು|ಮರಿ)\s+{_1}(?:ಸಿಕ್ಕಿ|ಸಿಲುಕ|ಬರುತ್ತಿಲ್ಲ)", rf"(?:దూడ|పిల్ల)\s+{_1}(?:ఇరుక్క|రావడం\s+లేదు)",
        rf"(?:বাছুর|বাচ্চা)\s+{_1}আটক", rf"(?:ବାଛୁରୀ|ଛୁଆ)\s+{_1}ଅଟକ",
    ],
    "poisoning": [
        r"\bpoison\w*\b", r"\bpesticides?\b", r"\binsecticides?\b", r"\b(?:ate|eaten|swallowed)\s+(?:\w+\s+){0,2}(?:plastic|urea)\b",
        r"\b(?:zeher|zehar|zahar|jahar|keetnashak)\b", r"जहर|विषबाधा|विष\s+खा|कीटनाशक|कीडनाशक",
        r"விஷ(?!ய)|பூச்சிக்கொல்லி|பூச்சி\s+மருந்து", r"ವಿಷ(?!ಯ)|ಕೀಟನಾಶಕ", r"విష(?!య)|పురుగు(?:ల)?\s*మందు", r"বিষ(?!য|ণ)|কীটনাশক", r"ବିଷ(?!ୟ|ଯ)|କୀଟନାଶକ",
    ],
    "convulsions": [
        r"\bconvuls\w*", r"\bhaving\s+fits\b", r"\bseizures?\b", r"\bshaking\s+violently\b", r"\b(?:daura|jhatke|mirgi)\b",
        r"दौरा(?!न)|दौरे\s+पड़|झटके|आकडी|मिर्गी|फेफरे", r"வலிப்பு", r"ಫಿಟ್ಸ್|ಸೆಳೆತ|ಮೂರ್ಛೆ", r"మూర్ఛ|ఫిట్స్", r"খিঁচুনি", r"ଅପସ୍ମାର|ଖିଞ୍ଚ",
    ],
    "snake bite": [
        r"\bsnake\s?bit\w*", r"\bbit(?:ten)?\s+(?:\w+\s+){0,2}snake\b", r"\bsnake\s+(?:\w+\s+){0,1}bit\w*", r"\bsa+n?p\s+(?:\w+\s+){0,2}ka+t\w*",
        rf"(?:सांप|साप|सर्प)[^\s,.।]*\s+{_2}(?:काट|चाव|डस|डंस|दंश)", r"सर्पदंश",
        rf"பாம்பு\s*{_1}(?:கடி|தீண்ட|கொத்தி)", rf"ಹಾವು\s+{_1}(?:ಕಚ್ಚ|ಕಡಿ)", rf"పాము\s+{_1}(?:కాటు|కరిచ|కుట్ట)",
        rf"সাপে?\s+{_1}(?:কামড়|কেটে|ছোবল|কাট)", rf"ସାପ\s+{_1}(?:କାମୁଡ଼|ଦଂଶ)",
    ],
    "sudden deaths": [
        r"\bsudden(?:ly)?\s+(?:\w+\s+){0,1}(?:died|deaths?|dead)\b", r"\bdied\s+suddenly\b", r"\bmany\s+(?:\w+\s+){0,2}(?:died|dead)\b",
        rf"अचानक\s+{_1}(?:मर|मेल)", rf"திடீர[^\s,.]*\s+{_1}(?:இற|செத்)", r"செத்துப்போச்சு", rf"ಇದ್ದಕ್ಕಿದ್ದಂತೆ\s+{_1}(?:ಸತ್ತ|ಸಾಯ)",
        rf"(?:హఠాత్తుగా|అకస్మాత్తుగా)\s+{_1}(?:చని|చచ్చ)", rf"হঠাৎ\s+{_1}(?:মর|মারা)", rf"ହଠାତ୍\s+{_1}ମର",
    ],
}
RED_FLAGS = {sign: compile_any(ps) for sign, ps in _PATTERNS.items()}

# Always an emergency, whatever the AI thinks. The other signs can be mild (a little blood from a scratch), so
# with a working AI they only rule out "green"; without one they count as red.
ALWAYS_RED = {"cannot stand", "breathing trouble", "difficult birth", "poisoning", "convulsions", "snake bite",
              "bleeding from nose or mouth"}

# "there is no bleeding", "not bloated": the sign is being denied
_DENIED_BEFORE = re.compile(r"\b(?:no|not|without|never|isn'?t)\s+(?:(?:any|very|more|really|a)\s+)?$", re.IGNORECASE)
_DENIED_AFTER = compile_any([r"^[^\s,.।!?;]*\s*(?:नहीं|नही|नाही|नइखे|இல்லை|இல்ல|ಇಲ್ಲ|లేదు|না|নেই|নি|ନାହିଁ|ନାହି)" + _END])
_CONTAINS_NOT = {"cannot stand", "breathing trouble", "difficult birth"}   # "not" is part of the sign itself

# glossary diseases -> the reportable disease code the case uses
_REPORTABLE = {
    "foot-and-mouth": "fmd", "lumpy skin": "lumpy_skin", "bird flu": "bird_flu", "avian influenza": "bird_flu",
    "ppr": "ppr", "peste des petits": "ppr", "anthrax": "anthrax",
}


def red_flags(text: str) -> list[str]:
    """The emergency signs in what the farmer said, e.g. ["bloat", "cannot stand"]."""
    t = norm(text)
    found = []
    for sign, pattern in RED_FLAGS.items():
        for m in pattern.finditer(t):
            if sign not in _CONTAINS_NOT and (_DENIED_BEFORE.search(t[:m.start()]) or _DENIED_AFTER.search(t[m.end():])):
                continue
            found.append(sign)
            break
    return found


def minimum_urgency(flags: list[str]) -> str:
    """The lowest urgency the AI may give when the farmer's words contain these signs."""
    if not flags:
        return "none"
    return "red" if ALWAYS_RED & set(flags) else "yellow"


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
