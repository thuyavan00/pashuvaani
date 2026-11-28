"""The people who use the app: two farmers and one doctor. No made-up cases, animals or messages.

Cases, animals and the message log fill up only from what the farmers actually say in the app.
Every case goes to the doctor (see geo.doctor_for).
"""

from __future__ import annotations

from . import db

# key, name
FARMERS = [
    ("naveen", "Naveen"),
    ("thuyavan", "Thuyavan"),
]

DOCTOR = "Dr. Sanjeevi"


def seed(force: bool = False) -> bool:
    if not force and db.one("SELECT 1 AS x FROM farmers LIMIT 1"):
        return False
    if not db.one("SELECT 1 AS x FROM vet_hospitals WHERE doctor_name=?", (DOCTOR,)):
        db.execute("INSERT INTO vet_hospitals(name, doctor_name) VALUES(?, ?)", (DOCTOR, DOCTOR))
    for key, name in FARMERS:
        db.execute("INSERT OR IGNORE INTO farmers(channel_id, name, created_at) VALUES(?,?,?)",
                   (f"app:{key}", name, db.now()))
    return True


if __name__ == "__main__":
    print("created" if seed() else "already there")
