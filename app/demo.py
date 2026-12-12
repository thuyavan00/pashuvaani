"""Demo data for showing the district dashboard (for a video or a walkthrough), and removing it again.

    uv run python -m app.demo load      # add demo farms and cases in Kanchipuram district + one case for Thuyavan
    uv run python -m app.demo remove    # take every demo row out and put back what was changed

Everything added is marked: demo farmers have channel_id "demo:...", every demo case has demo=1, and
what was changed on the real farmers/doctor (their map location) is saved in data/demo_state.json so
`remove` can put it back. Demo farmers are hidden from the farmer picker, and their cases go to no
doctor, so Dr. Sanjeevi's dashboard shows only Naveen's and Thuyavan's cases.
"""

from __future__ import annotations

import json
import sys

from . import config, db, geo

STATE = config.DATA_DIR / "demo_state.json"
DAY = 86400

# Where the real people are shown for the demo: both in Kanchipuram district, the district the official looks after.
NAVEEN_AT = {"lat": 12.8342, "lon": 79.7036, "village": "Kanchipuram", "district": "Kanchipuram", "state": "Tamil Nadu"}
THUYAVAN_AT = {"lat": 12.7905, "lon": 79.8190, "village": "Walajabad", "district": "Kanchipuram", "state": "Tamil Nadu"}
DOCTOR_AT = {"lat": 12.8380, "lon": 79.7090, "district": "Kanchipuram"}

# farmer, village, district, state, lang, lat, lon, species, n, urgency, status, disease, needs_human, days_ago, condition, said
# Every demo farm is in Kanchipuram district, the district the official's 3D view shows. Three outbreaks, far apart:
# lumpy skin around Walajabad (with Thuyavan), foot-and-mouth around Uthiramerur, bird flu near Sriperumbudur.
CASES = [
    # Walajabad: lumpy skin disease (Thuyavan's cow Lakshmi is the fourth case)
    ("Murugan", "Walajabad", "Kanchipuram", "Tamil Nadu", "ta", 12.803, 79.836, "cow", 1, "yellow", "advised", "lumpy_skin", 0, 2,
     "Lumpy skin disease", "My cow has round lumps on her skin and a fever since yesterday."),
    ("Selvi", "Thimmarajampettai", "Kanchipuram", "Tamil Nadu", "ta", 12.772, 79.852, "cow", 2, "yellow", "escalated", "lumpy_skin", 1, 3,
     "Lumpy skin disease", "Two of my cows have lumps all over the body and are not eating well."),
    ("Ramesh", "Avalur", "Kanchipuram", "Tamil Nadu", "ta", 12.815, 79.803, "buffalo", 1, "yellow", "followup_sent", "lumpy_skin", 0, 5,
     "Lumpy skin disease", "My buffalo has swellings on the neck and watery eyes."),
    # Uthiramerur: foot-and-mouth disease
    ("Anbu", "Uthiramerur", "Kanchipuram", "Tamil Nadu", "ta", 12.616, 79.761, "cow", 2, "yellow", "advised", "fmd", 0, 2,
     "Foot-and-mouth disease", "Two cows are limping and have blisters in the mouth."),
    ("Kannan", "Manampathy", "Kanchipuram", "Tamil Nadu", "ta", 12.641, 79.734, "cow", 3, "red", "escalated", "fmd", 1, 3,
     "Foot-and-mouth disease", "Three cows are sick with mouth sores and fever, one cannot stand."),
    ("Valli", "Thirupulivanam", "Kanchipuram", "Tamil Nadu", "ta", 12.596, 79.788, "buffalo", 1, "yellow", "advised", "fmd", 0, 4,
     "Foot-and-mouth disease", "My buffalo is drooling and not eating, milk has dropped."),
    # Sriperumbudur: bird flu in backyard poultry
    ("Saravanan", "Sriperumbudur", "Kanchipuram", "Tamil Nadu", "ta", 12.971, 79.944, "poultry", 40, "red", "escalated", "bird_flu", 1, 1,
     "Suspected bird flu", "Forty of my hens died in two days, the rest are sitting with their eyes closed."),
    ("Revathi", "Mambakkam", "Kanchipuram", "Tamil Nadu", "ta", 12.986, 79.918, "poultry", 25, "red", "escalated", "bird_flu", 1, 1,
     "Suspected bird flu", "My hens have swollen heads and many died this morning."),
    ("Ganesan", "Irungattukottai", "Kanchipuram", "Tamil Nadu", "ta", 12.984, 79.976, "poultry", 18, "red", "advised", "bird_flu", 0, 2,
     "Suspected bird flu", "Eighteen birds are not eating and have blue combs."),
    # the rest of the district
    ("Lakshmi Ammal", "Damal", "Kanchipuram", "Tamil Nadu", "ta", 12.876, 79.592, "goat", 3, "green", "resolved", None, 0, 12,
     "Mild diarrhoea", "Three of my goats have loose dung since this morning, but they are eating."),
    ("Karthik", "Ayyampettai", "Kanchipuram", "Tamil Nadu", "ta", 12.801, 79.652, "buffalo", 1, "yellow", "advised", None, 0, 4,
     "Mastitis (udder infection)", "My buffalo's udder is hard and hot, the milk has clots."),
    ("Muthu", "Magaral", "Kanchipuram", "Tamil Nadu", "ta", 12.736, 79.678, "cow", 1, "red", "escalated", None, 1, 0,
     "Severe bloat", "My cow's left side is swollen like a drum and she is struggling to breathe."),
    ("Devi", "Salavakkam", "Kanchipuram", "Tamil Nadu", "ta", 12.541, 79.829, "goat", 1, "green", "advised", None, 0, 3,
     "Small leg wound", "My goat cut her leg on a fence, it is bleeding a little."),
    ("Palani", "Padappai", "Kanchipuram", "Tamil Nadu", "ta", 12.881, 80.021, "sheep", 4, "yellow", "advised", None, 0, 5,
     "Tick infestation", "My sheep have many ticks on the ears and belly."),
    ("Suresh", "Oragadam", "Kanchipuram", "Tamil Nadu", "ta", 12.836, 79.951, "goat", 5, "yellow", "advised", None, 0, 1,
     "Fever and cough", "Five of my goats have a fever and a cough for three days."),
    ("Meena", "Sunguvarchatram", "Kanchipuram", "Tamil Nadu", "ta", 12.938, 79.857, "cow", 1, "green", "resolved", None, 0, 15,
     "Small wound", "My cow has a small wound on the leg."),
]

# Demo vets in the district. Each attends the demo farms within 15 km; farms further away wait for a doctor, which
# is what the district official needs to see. They are hidden from the doctor picker and never get real cases.
DOCTORS = [
    ("Dr. Kavitha", "Veterinary Dispensary, Uthiramerur", "Kanchipuram", 12.619, 79.752),
    ("Dr. Ravi", "Veterinary Hospital, Sriperumbudur", "Kanchipuram", 12.963, 79.950),
    ("Dr. Meera", "Veterinary Dispensary, Walajabad", "Kanchipuram", 12.791, 79.826),
]

# The rest of each demo farmer's herd, besides the sick animals: (species, count, name) by the sick species.
COW_NAMES = ["Ganga", "Kaveri", "Nandini", "Gowri", "Meenakshi", "Kamadhenu", "Sundari", "Rani", "Thangam", "Ammu"]


def _herd(i: int, species: str) -> list[tuple[str, int, str | None]]:
    name = COW_NAMES[i % len(COW_NAMES)]
    if species in ("cow", "buffalo"):
        return [("cow" if species == "buffalo" else "buffalo", 1 + i % 2, None), ("goat", 2 + i % 5, None),
                ("poultry", 4 + i % 7, None), *([("cow", 1, name)] if i % 3 == 0 else [])]
    if species in ("goat", "sheep"):
        return [("cow", 1, name), ("goat" if species == "sheep" else "sheep", 2 + i % 4, None), ("poultry", 5 + i % 6, None)]
    if species == "poultry":
        return [("cow", 1, name), ("goat", 2 + i % 3, None)]
    return [("cow", 1, name), ("poultry", 6, None)]

# Thuyavan's own case: his cow Lakshmi, in Tamil, part of the Walajabad lumpy skin cluster.
THUYAVAN_CHAT = [
    ("in", "என் மாடு லட்சுமிக்கு ரெண்டு நாளா காய்ச்சல், உடம்பு முழுக்க கட்டி கட்டியா வந்திருக்கு. சாப்பிட மாட்டேங்குது.",
     "My cow Lakshmi has had a fever for two days, and lumps have come up all over her body. She is not eating."),
    ("out", "லட்சுமிக்கு கண்ணுல தண்ணி வருதா? பக்கத்துல வேற மாடுகளுக்கும் இப்படி இருக்கா?",
     "Are Lakshmi's eyes watering? Do other cows nearby have the same?"),
    ("in", "ஆமா, கண்ணுல தண்ணி வருது. பக்கத்து வீட்டு மாட்டுக்கும் இப்படி தான் இருக்கு.",
     "Yes, her eyes are watering. The neighbour's cow has the same."),
    ("out", "லட்சுமிக்கு ரெண்டு நாளா காய்ச்சல், உடம்பு முழுக்க கட்டிகள், கண்ணுல தண்ணி, சாப்பிடல. சரியா?",
     "Lakshmi has had a fever for two days, lumps all over the body, watery eyes, and is not eating. Is that right?"),
    ("in", "ஆமா, சரி.", "Yes, that's right."),
    ("out", "இது தோல் கழலை நோய் மாதிரி தெரியுது. இது மத்த மாடுகளுக்கு பரவும். லட்சுமியை தனியா கட்டுங்க, நிழல்ல வைங்க, "
            "சுத்தமான தண்ணி குடுங்க, ஈ கொசு வராம பாத்துக்கோங்க. 24 மணி நேரத்துக்குள்ள டாக்டரை பாருங்க.",
     "This looks like lumpy skin disease. It spreads to other cows. Tie Lakshmi separately, keep her in the shade, give clean "
     "water, and keep flies and mosquitoes away. See the doctor within 24 hours."),
]
THUYAVAN_FIRST_AID = ["லட்சுமியை மத்த மாடுகள்கிட்ட இருந்து தனியா கட்டுங்க", "நிழல்ல வைங்க, சுத்தமான தண்ணி குடுங்க",
                      "ஈ, கொசு வராம பாத்துக்கோங்க", "நீங்களா எந்த மருந்தும் குடுக்காதீங்க"]


def _save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _put_on_map(table: str, row_id: int, where: dict, state: dict) -> None:
    cols = list(where)
    old = db.one(f"SELECT {', '.join(cols)} FROM {table} WHERE id=?", (row_id,))
    state.setdefault("restore", []).append({"table": table, "id": row_id, "values": old})
    db.execute(f"UPDATE {table} SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?", (*where.values(), row_id))


def load() -> None:
    db.connect()
    if STATE.exists():
        print("Demo data is already loaded. Run `python -m app.demo remove` first to load it again.")
        return
    state: dict = {"animals": []}
    now = db.now()
    naveen = db.one("SELECT * FROM farmers WHERE channel_id='app:naveen'")
    thuyavan = db.one("SELECT * FROM farmers WHERE channel_id='app:thuyavan'")
    doctor = db.one("SELECT * FROM vet_hospitals ORDER BY id LIMIT 1")

    # the real people, placed on the map (put back by `remove`)
    if doctor and doctor["lat"] is None:
        _put_on_map("vet_hospitals", doctor["id"], DOCTOR_AT, state)
    if naveen:
        if naveen["lat"] is None:
            _put_on_map("farmers", naveen["id"], NAVEEN_AT, state)
        for c in db.query("SELECT id FROM cases WHERE farmer_id=? AND lat IS NULL", (naveen["id"],)):
            _put_on_map("cases", c["id"], {k: NAVEEN_AT[k] for k in ("lat", "lon", "village", "district")}, state)
    if thuyavan and thuyavan["lat"] is None:
        _put_on_map("farmers", thuyavan["id"], {**THUYAVAN_AT, "language": "ta"}, state)

    new_cases: list[int] = []
    doctors = []
    for dname, hosp, dist, lat, lon in DOCTORS:
        did = db.execute("INSERT INTO vet_hospitals(name, doctor_name, district, lat, lon, demo) VALUES(?,?,?,?,?,1)",
                         (hosp, dname, dist, lat, lon))
        doctors.append({"id": did, "lat": lat, "lon": lon})
    state["doctors"] = [d["id"] for d in doctors]

    def nearest_demo_doctor(lat: float, lon: float) -> int | None:
        best = min(doctors, key=lambda d: geo.haversine_km(lat, lon, d["lat"], d["lon"]), default=None)
        return best["id"] if best and geo.haversine_km(lat, lon, best["lat"], best["lon"]) <= 15 else None

    # Thuyavan's case with Dr. Sanjeevi
    if thuyavan:
        t0 = now - 1 * DAY
        aid = db.execute("INSERT INTO animals(farmer_id, species, name, name_en, count, created_at, updated_at)"
                         " VALUES(?,?,?,?,1,?,?)", (thuyavan["id"], "cow", "லட்சுமி", "Lakshmi", t0, t0))
        goats = db.execute("INSERT INTO animals(farmer_id, species, count, created_at, updated_at) VALUES(?,?,6,?,?)",
                           (thuyavan["id"], "goat", t0, t0))
        state["animals"] += [aid, goats]
        cid = db.execute(
            "INSERT INTO cases(farmer_id, animal_id, species, animals_affected, status, condition_local, condition_en, urgency,"
            " reportable_disease, symptoms_en, facts_en, first_aid, advice_text, language, lat, lon, village, district,"
            " vet_hospital_id, needs_human, created_at, updated_at, demo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (thuyavan["id"], aid, "cow", 1, "advised", "தோல் கழலை நோய்", "Lumpy skin disease", "yellow", "lumpy_skin",
             json.dumps(["fever for 2 days", "lumps all over the body", "watery eyes", "not eating"]),
             "Lakshmi has had a fever for two days, lumps all over the body, watery eyes, and is not eating.",
             json.dumps(THUYAVAN_FIRST_AID, ensure_ascii=False), THUYAVAN_CHAT[-1][1], "ta",
             THUYAVAN_AT["lat"], THUYAVAN_AT["lon"], THUYAVAN_AT["village"], THUYAVAN_AT["district"],
             doctor["id"] if doctor else None, 0, t0, t0 + 300))
        db.execute("UPDATE animals SET last_case_id=? WHERE id=?", (cid, aid))
        for i, (direction, text, en) in enumerate(THUYAVAN_CHAT):
            db.add_message(case_id=cid, farmer_id=thuyavan["id"], direction=direction, kind="text",
                           transcript=text, translation_en=en, language="ta", created_at=t0 + i * 50)
        new_cases.append(cid)

    # demo farmers in the district; a demo vet within 15 km attends them (never Dr. Sanjeevi)
    for i, (name, village, district, st, lang, lat, lon, species, n, urg, status, disease, human, days, cond, said) in enumerate(CASES):
        t0 = now - days * DAY - (i % 5) * 3600
        fid = db.execute("INSERT INTO farmers(channel_id, name, village, district, state, language, lat, lon, created_at)"
                         " VALUES(?,?,?,?,?,?,?,?,?)", (f"demo:{i + 1}", name, village, district, st, lang, lat, lon, t0))
        aid = db.execute("INSERT INTO animals(farmer_id, species, count, created_at, updated_at) VALUES(?,?,?,?,?)",
                         (fid, species, max(n, 1), t0, t0))
        cid = db.execute(
            "INSERT INTO cases(farmer_id, animal_id, species, animals_affected, status, condition_en, urgency, reportable_disease,"
            " symptoms_en, facts_en, language, lat, lon, village, district, needs_human, created_at, updated_at, demo)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (fid, aid, species, n, status, cond, urg, disease, json.dumps([cond.lower()]), said, lang, lat, lon,
             village, district, human, t0, t0 + 600))
        db.execute("UPDATE animals SET last_case_id=? WHERE id=?", (cid, aid))
        for sp, cnt, aname in _herd(i, species):
            db.execute("INSERT INTO animals(farmer_id, species, name, name_en, count, created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
                       (fid, sp, aname, aname, cnt, t0, t0))
        if status not in ("resolved", "closed") and (vet := nearest_demo_doctor(lat, lon)):
            db.execute("UPDATE cases SET vet_hospital_id=? WHERE id=?", (vet, cid))
        db.add_message(case_id=cid, farmer_id=fid, direction="in", kind="text", transcript=said, translation_en=said,
                       language="en", created_at=t0)
        new_cases.append(cid)

    # outbreak alerts from the clusters, exactly as the live app raises them
    before = {a["id"] for a in db.query("SELECT id FROM outbreak_alerts")}
    for c in db.query("SELECT id FROM cases WHERE reportable_disease IS NOT NULL AND lat IS NOT NULL ORDER BY created_at"):
        geo.check_outbreak(c["id"])
    state["alerts"] = [a["id"] for a in db.query("SELECT id FROM outbreak_alerts") if a["id"] not in before]
    state["cases"] = new_cases
    _save_state(state)
    print(f"Loaded {len(new_cases)} demo cases ({len(CASES)} in Kanchipuram district + 1 for Thuyavan), "
          f"{len(state['alerts'])} outbreak alerts.")


def remove() -> None:
    db.connect()
    if not STATE.exists():
        print("No demo data loaded.")
        return
    state = json.loads(STATE.read_text(encoding="utf-8"))
    demo_cases = [r["id"] for r in db.query("SELECT id FROM cases WHERE demo=1")]
    demo_farmers = [r["id"] for r in db.query("SELECT id FROM farmers WHERE channel_id LIKE 'demo:%'")]
    q = lambda ids: ",".join("?" * len(ids))
    if demo_cases:
        db.execute(f"DELETE FROM notes WHERE case_id IN ({q(demo_cases)})", tuple(demo_cases))
        db.execute(f"DELETE FROM messages WHERE case_id IN ({q(demo_cases)})", tuple(demo_cases))
        db.execute(f"DELETE FROM conversations WHERE case_id IN ({q(demo_cases)})", tuple(demo_cases))
        db.execute(f"DELETE FROM cases WHERE id IN ({q(demo_cases)})", tuple(demo_cases))
    if demo_farmers:
        db.execute(f"DELETE FROM animals WHERE farmer_id IN ({q(demo_farmers)})", tuple(demo_farmers))
        db.execute(f"DELETE FROM farmers WHERE id IN ({q(demo_farmers)})", tuple(demo_farmers))
    for aid in state.get("animals", []):
        if not db.one("SELECT 1 AS x FROM cases WHERE animal_id=?", (aid,)):
            db.execute("DELETE FROM animals WHERE id=?", (aid,))
    if state.get("doctors"):
        db.execute(f"DELETE FROM vet_hospitals WHERE id IN ({q(state['doctors'])}) AND demo=1", tuple(state["doctors"]))
    if state.get("alerts"):
        db.execute(f"DELETE FROM outbreak_alerts WHERE id IN ({q(state['alerts'])})", tuple(state["alerts"]))
    for r in reversed(state.get("restore", [])):
        cols = list(r["values"])
        if db.one(f"SELECT 1 AS x FROM {r['table']} WHERE id=?", (r["id"],)):
            db.execute(f"UPDATE {r['table']} SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?",
                       (*r["values"].values(), r["id"]))
    STATE.unlink()
    print(f"Removed {len(demo_cases)} demo cases and {len(demo_farmers)} demo farmers; locations put back.")


if __name__ == "__main__":
    {"load": load, "remove": remove}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
