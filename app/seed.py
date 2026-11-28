"""Demo data: 3 districts, 15 cases, including a foot-and-mouth cluster near Niphad (Nashik).

Vet hospital names and phone numbers are DEMO PLACEHOLDERS. Replace them with the state animal
husbandry department's directory before any real use.
"""

from __future__ import annotations

import json

from . import db, geo

DAY = 86400

HOSPITALS = [
    # name, phone, district, lat, lon
    ("Veterinary Hospital Belagavi (demo)", "0831 200 0101", "Belagavi", 15.852, 74.498),
    ("Veterinary Dispensary Gokak (demo)", "08332 200 102", "Belagavi", 16.167, 74.830),
    ("Veterinary Dispensary Hukkeri (demo)", "08333 200 103", "Belagavi", 16.230, 74.600),
    ("District Veterinary Polyclinic Nashik (demo)", "0253 200 0201", "Nashik", 19.997, 73.790),
    ("Veterinary Dispensary Niphad (demo)", "02550 200 202", "Nashik", 20.080, 74.112),
    ("Veterinary Dispensary Sinnar (demo)", "02551 200 203", "Nashik", 19.850, 74.000),
    ("District Animal Hospital Gaya (demo)", "0631 200 0301", "Gaya", 24.790, 85.000),
    ("Veterinary Hospital Sherghati (demo)", "06327 200 302", "Gaya", 24.560, 84.790),
    ("Veterinary Hospital Tekari (demo)", "06326 200 303", "Gaya", 24.940, 84.840),
]

FARMERS = [
    # key, name, phone, village, district, state, lang, lat, lon
    ("lakshmi", "Lakshmi Patil", "+91 90000 10001", "Hukkeri", "Belagavi", "Karnataka", "kn", 16.228, 74.604),
    ("basavva", "Basavva Naik", "+91 90000 10002", "Gokak", "Belagavi", "Karnataka", "kn", 16.172, 74.822),
    ("shankar", "Shankar Gowda", "+91 90000 10003", "Khanapur", "Belagavi", "Karnataka", "kn", 15.640, 74.510),
    ("savita", "Savita Jadhav", "+91 90000 20001", "Niphad", "Nashik", "Maharashtra", "mr", 20.081, 74.109),
    ("rameshwar", "Rameshwar Kadam", "+91 90000 20002", "Kundewadi", "Nashik", "Maharashtra", "mr", 20.104, 74.137),
    ("sunanda", "Sunanda More", "+91 90000 20003", "Shirwade", "Nashik", "Maharashtra", "mr", 20.058, 74.088),
    ("dnyaneshwar", "Dnyaneshwar Shinde", "+91 90000 20004", "Kherwadi", "Nashik", "Maharashtra", "mr", 20.097, 74.068),
    ("kamal", "Kamal Bhor", "+91 90000 20005", "Sinnar", "Nashik", "Maharashtra", "mr", 19.853, 74.004),
    ("sunita", "Sunita Devi", "+91 90000 30001", "Tekari", "Gaya", "Bihar", "bho", 24.942, 84.842),
    ("ramdulari", "Ramdulari Devi", "+91 90000 30002", "Sherghati", "Gaya", "Bihar", "hi", 24.558, 84.793),
    ("mahesh", "Mahesh Yadav", "+91 90000 30003", "Wazirganj", "Gaya", "Bihar", "bho", 24.870, 85.180),
]

# farmer, species, days_ago, urgency, status, reportable, condition_en, condition_local, symptoms, transcript, translation, first_aid
CASES = [
    ("lakshmi", "cow", 1.2, "yellow", "advised", None, "Possible mastitis (udder infection)", "ಕೆಚ್ಚಲು ಬಾವು ಇರಬಹುದು",
     ["swollen hot udder", "clots in milk", "reduced milk yield"],
     "ನಮ್ಮ ಹಸುವಿನ ಕೆಚ್ಚಲು ಊದಿಕೊಂಡಿದೆ, ಬಿಸಿಯಾಗಿದೆ, ಹಾಲಿನಲ್ಲಿ ಗಂಟು ಬರುತ್ತಿದೆ, ಎರಡು ದಿನದಿಂದ.",
     "My cow's udder is swollen and hot, there are clots in the milk, for two days.",
     ["ಕರುವನ್ನು ಆ ಕೆಚ್ಚಲಿನಿಂದ ದೂರ ಇಡಿ", "ಕೈ ತೊಳೆದು ಸ್ವಚ್ಛವಾಗಿ ಹಾಲು ಕರೆಯಿರಿ", "ಕೆಟ್ಟ ಹಾಲನ್ನು ಮಣ್ಣಿನಲ್ಲಿ ಹೂತುಹಾಕಿ", "ಒಣ ಸ್ವಚ್ಛ ಜಾಗದಲ್ಲಿ ಕಟ್ಟಿ"]),
    ("lakshmi", "goat", 9, "green", "resolved", None, "Minor wound on leg", "ಕಾಲಿನಲ್ಲಿ ಸಣ್ಣ ಗಾಯ",
     ["small cut on leg", "eating normally"],
     "ಮೇಕೆಯ ಕಾಲಿಗೆ ಮುಳ್ಳು ಚುಚ್ಚಿ ಸಣ್ಣ ಗಾಯ ಆಗಿದೆ, ಚೆನ್ನಾಗಿ ತಿನ್ನುತ್ತಿದೆ.",
     "A thorn pricked my goat's leg, small wound, she is eating well.",
     ["ಗಾಯವನ್ನು ಶುದ್ಧ ನೀರಿನಿಂದ ತೊಳೆಯಿರಿ", "ನೊಣ ಕೂರದಂತೆ ನೋಡಿಕೊಳ್ಳಿ"]),
    ("basavva", "buffalo", 0.3, "red", "advised", None, "Possible severe bloat", "ತೀವ್ರ ಹೊಟ್ಟೆ ಉಬ್ಬರ ಇರಬಹುದು",
     ["left belly very swollen", "breathing fast", "restless"],
     "ಎಮ್ಮೆಯ ಹೊಟ್ಟೆ ಎಡಗಡೆ ತುಂಬಾ ಉಬ್ಬಿದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗ್ತಿದೆ, ಹಸಿರು ಸೊಪ್ಪು ತಿಂದಿತ್ತು.",
     "The buffalo's left belly is very swollen, she is struggling to breathe, she ate green fodder.",
     ["ಮುಂದಿನ ಕಾಲುಗಳು ಎತ್ತರದಲ್ಲಿರುವಂತೆ ನಿಲ್ಲಿಸಿ", "ಇನ್ನು ಮೇವು ಕೊಡಬೇಡಿ", "ನಿಧಾನವಾಗಿ ನಡೆಸಿ"]),
    ("shankar", "cow", 3, "yellow", "escalated", None, "Unclear: not eating, cause not known", "ಕಾರಣ ಗೊತ್ತಿಲ್ಲ",
     ["not eating", "dull"],
     "ಹಸು ಸರಿಯಾಗಿ ತಿನ್ನುತ್ತಿಲ್ಲ... (ಶಬ್ದ)", "The cow is not eating properly... (noise)", []),
    ("basavva", "cow", 6, "yellow", "worse", "lumpy_skin", "Possible lumpy skin disease", "ಲಂಪಿ ಚರ್ಮ ರೋಗ ಇರಬಹುದು",
     ["round lumps on skin", "fever", "watery eyes"],
     "ಹಸುವಿನ ಮೈ ಮೇಲೆ ಗಂಟುಗಳು ಬಂದಿವೆ, ಜ್ವರ ಇದೆ, ಕಣ್ಣಿಂದ ನೀರು ಬರುತ್ತಿದೆ.",
     "There are lumps all over the cow's body, she has fever, water from her eyes.",
     ["ಬೇರೆ ಹಸುಗಳಿಂದ ದೂರ ಕಟ್ಟಿ", "ನೊಣ ಸೊಳ್ಳೆ ಓಡಿಸಲು ಹೊಗೆ ಹಾಕಿ", "ಶುದ್ಧ ನೀರು ಕೊಡಿ"]),
    # --- Nashik: foot-and-mouth cluster around Niphad (4 cases within ~5 km, last 5 days)
    ("savita", "cow", 4.5, "yellow", "advised", "fmd", "Possible foot-and-mouth disease", "लाळ्या खुरकत असू शकतो",
     ["blisters in mouth", "drooling", "limping", "fever"],
     "गायीच्या तोंडात फोड आले आहेत, लाळ गळते आहे, ती लंगडत आहे, दोन दिवसांपासून.",
     "My cow has blisters in her mouth, saliva is dripping, she is limping, for two days.",
     ["गायीला इतर जनावरांपासून वेगळे ठेवा", "मऊ चारा आणि स्वच्छ पाणी द्या", "खूर स्वच्छ पाण्याने धुवा", "बाहेरच्या लोकांना गोठ्यात येऊ देऊ नका"]),
    ("rameshwar", "buffalo", 3, "yellow", "advised", "fmd", "Possible foot-and-mouth disease", "लाळ्या खुरकत असू शकतो",
     ["foam from mouth", "not eating", "sores between hooves"],
     "म्हशीच्या तोंडातून फेस येतोय, खात नाही, खुरांच्या मध्ये जखमा आहेत.",
     "Foam is coming from my buffalo's mouth, she is not eating, there are sores between the hooves.",
     ["म्हशीला वेगळे बांधा", "मऊ चारा द्या", "खुरांवर माश्या बसू देऊ नका"]),
    ("sunanda", "cow", 1.5, "red", "advised", "fmd", "Possible foot-and-mouth disease, several animals", "लाळ्या खुरकत असू शकतो",
     ["three cows sick", "mouth blisters", "milk dropped sharply"],
     "माझ्या तीन गायी आजारी आहेत, सगळ्यांच्या तोंडात फोड, दूध एकदम कमी झाले.",
     "Three of my cows are sick, all have blisters in the mouth, milk dropped suddenly.",
     ["आजारी गायी वेगळ्या ठेवा", "वासरांना आजारी गायींचे दूध पाजू नका", "गोठा चुन्याने स्वच्छ करा"]),
    ("dnyaneshwar", "cow", 0.4, "yellow", "advised", "fmd", "Possible foot-and-mouth disease", "लाळ्या खुरकत असू शकतो",
     ["drooling", "limping", "fever"],
     "गाय लंगडते आहे, तोंडातून लाळ, अंग गरम आहे. शेजारच्या गावात पण असेच आहे.",
     "The cow is limping, saliva from the mouth, body is hot. Same thing in the next village.",
     ["गायीला वेगळे ठेवा", "मऊ चारा द्या", "पशुवैद्यांना लगेच कळवा"]),
    ("kamal", "goat", 2, "green", "advised", None, "Mild cough, likely cold", "हलका खोकला",
     ["mild cough", "eating well"],
     "शेळीला थोडा खोकला आहे, पण चारा खाते आहे.", "My goat has a little cough, but is eating fodder.",
     ["कोरड्या, हवेशीर जागी ठेवा", "थंड वाऱ्यापासून वाचवा"]),
    ("kamal", "cow", 12, "green", "resolved", None, "Slight drop in milk after heat", "उष्णतेमुळे दूध थोडे कमी",
     ["slight drop in milk"], "उन्हामुळे दूध थोडे कमी झाले.", "Milk reduced a little because of the heat.",
     ["सावलीत ठेवा", "भरपूर पाणी द्या"]),
    # --- Gaya
    ("sunita", "buffalo", 0.8, "red", "advised", None, "Possible haemorrhagic septicaemia", "गलघोंटू हो सकेला",
     ["throat swelling", "high fever", "difficulty breathing"],
     "हमार भईंस के गला सूज गइल बा, बहुत बुखार बा, साँस लेवे में दिक्कत होत बा।",
     "My buffalo's throat is swollen, she has high fever, trouble breathing.",
     ["भईंस के छाँव में अलग राखीं", "जबरदस्ती पानी ना पियाईं", "तुरंत 1962 पर फोन करीं"]),
    ("ramdulari", "poultry", 2, "yellow", "advised", None, "Possible Newcastle disease (Ranikhet)", "रानीखेत रोग हो सकता है",
     ["5 hens dead", "twisted necks", "green droppings"],
     "मेरी पाँच मुर्गियाँ मर गईं, कुछ की गर्दन टेढ़ी हो रही है, हरी बीट कर रही हैं।",
     "Five of my hens died, some have twisted necks, green droppings.",
     ["बीमार मुर्गियों को अलग करें", "मरी मुर्गियों को गहरा गाड़ दें", "बाड़े में किसी बाहरी को न आने दें"]),
    ("mahesh", "goat", 5, "yellow", "followup_same", "ppr", "Possible PPR (goat plague)", "बकरी प्लेग हो सकेला",
     ["fever", "nose discharge", "diarrhoea", "mouth sores"],
     "बकरी के नाक से पानी गिरत बा, दस्त बा, मुँह में घाव बा, तीन दिन से।",
     "Water dripping from the goat's nose, diarrhoea, sores in the mouth, for three days.",
     ["बकरी के बाकी से अलग राखीं", "साफ पानी दीं", "मुँह साफ पानी से धोईं"]),
    ("sunita", "cow", 8, "green", "resolved", None, "Mild diarrhoea, recovered", "हल्का दस्त",
     ["loose dung one day"], "गाय के एक दिन से पतला गोबर होत बा, खात बिया।", "The cow has loose dung since a day, she is eating.",
     ["साफ पानी भरपूर दीं", "सूखा चारा दीं"]),
]


def seed(force: bool = False) -> bool:
    if not force and db.one("SELECT 1 AS x FROM cases LIMIT 1"):
        return False
    now = db.now()
    for h in HOSPITALS:
        db.execute("INSERT INTO vet_hospitals(name, phone, district, lat, lon) VALUES(?,?,?,?,?)", h)
    ids: dict[str, int] = {}
    for key, name, phone, village, district, state, lang, lat, lon in FARMERS:
        ids[key] = db.execute(
            "INSERT INTO farmers(channel_id, phone, name, village, district, state, language, lat, lon, created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (f"seed:{key}", phone, name, village, district, state, lang, lat, lon, now - 30 * DAY),
        )
    farmer_info = {f[0]: f for f in FARMERS}
    for (fkey, species, days_ago, urgency, status, reportable, cond_en, cond_local, symptoms,
         transcript, translation, first_aid) in CASES:
        f = farmer_info[fkey]
        lat, lon, lang = f[7], f[8], f[6]
        created = now - days_ago * DAY
        vet = geo.nearest_hospital(lat, lon)
        animal_id = db.get_or_create_animal(ids[fkey], species)
        case_id = db.execute(
            "INSERT INTO cases(farmer_id, animal_id, species, animals_affected, status, condition_local, condition_en,"
            " urgency, reportable_disease, symptoms_en, facts_en, first_aid, language, lat, lon, village, district,"
            " nearest_vet, needs_human, followup_due, followup_sent_at, outcome, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ids[fkey], animal_id, species, 3 if "three" in translation.lower() else 1, status, cond_local, cond_en,
             urgency, reportable, json.dumps(symptoms), translation, json.dumps(first_aid, ensure_ascii=False), lang,
             lat, lon, f[3], f[4], json.dumps(vet) if vet else None, 1 if status in ("escalated", "worse") else 0,
             created + 2 * DAY, created + 2 * DAY if days_ago > 2 else None,
             {"resolved": "improved", "worse": "worse", "followup_same": "same"}.get(status), created, created),
        )
        db.add_message(case_id=case_id, farmer_id=ids[fkey], direction="in", kind="audio", transcript=transcript,
                       translation_en=translation, language=lang, stt_confidence=0.9, created_at=created)
        if first_aid:
            db.add_message(case_id=case_id, farmer_id=ids[fkey], direction="out", kind="text",
                           transcript=f"{cond_local}. " + " ".join(first_aid), language=lang, created_at=created + 120)
        if reportable:
            geo.check_outbreak(case_id)
    return True


if __name__ == "__main__":
    print("seeded" if seed() else "already seeded")
