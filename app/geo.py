"""Nearest government vet hospital and outbreak cluster detection."""

from __future__ import annotations

import json
import math
from typing import Any

from . import config, db


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_hospital(lat: float | None, lon: float | None, max_km: float = 60.0) -> dict[str, Any] | None:
    if lat is None or lon is None:
        return None
    best = None
    for h in db.query("SELECT * FROM vet_hospitals WHERE lat IS NOT NULL AND lon IS NOT NULL AND demo=0"):
        d = haversine_km(lat, lon, h["lat"], h["lon"])
        if d <= max_km and (best is None or d < best["distance_km"]):
            best = {"id": h["id"], "name": h["name"], "phone": h["phone"], "district": h["district"],
                    "doctor_name": h.get("doctor_name"), "distance_km": round(d, 1)}
    return best


def doctor_for(lat: float | None, lon: float | None) -> dict[str, Any] | None:
    """The doctor a new case is sent to: the nearest one with a known location, otherwise the first doctor
    registered (today that is the only doctor, so every case reaches them)."""
    near = nearest_hospital(lat, lon)
    if near:
        return near
    h = db.one("SELECT * FROM vet_hospitals WHERE demo=0 ORDER BY id LIMIT 1")
    if not h:
        return None
    return {"id": h["id"], "name": h["name"], "phone": h["phone"] or "", "district": h["district"],
            "doctor_name": h.get("doctor_name"), "distance_km": None}


def district_for(lat: float, lon: float) -> str | None:
    h = nearest_hospital(lat, lon, max_km=80)
    return h["district"] if h else None


DISEASE_NAMES = {
    "fmd": "Foot-and-mouth disease",
    "lumpy_skin": "Lumpy skin disease",
    "bird_flu": "Avian influenza (bird flu)",
    "ppr": "PPR (goat plague)",
    "anthrax": "Anthrax",
}


def check_outbreak(case_id: int) -> dict[str, Any] | None:
    """Raise or extend an alert when >= 3 suspected cases of the same reportable disease fall within
    10 km of each other within 7 days. Returns the alert if one was created or updated."""
    c = db.one("SELECT * FROM cases WHERE id=?", (case_id,))
    if not c or not c["reportable_disease"] or c["lat"] is None:
        return None
    window = config.OUTBREAK_WINDOW_DAYS * 86400
    nearby = [
        o for o in db.query(
            "SELECT id, lat, lon, district, created_at FROM cases WHERE reportable_disease=? AND lat IS NOT NULL"
            " AND created_at BETWEEN ? AND ?",
            (c["reportable_disease"], c["created_at"] - window, c["created_at"] + window),
        )
        if haversine_km(c["lat"], c["lon"], o["lat"], o["lon"]) <= config.OUTBREAK_RADIUS_KM
    ]
    if len(nearby) < config.OUTBREAK_MIN_CASES:
        return None
    ids = sorted(o["id"] for o in nearby)
    clat = sum(o["lat"] for o in nearby) / len(nearby)
    clon = sum(o["lon"] for o in nearby) / len(nearby)
    t = db.now()
    for a in db.query("SELECT * FROM outbreak_alerts WHERE disease=? AND active=1", (c["reportable_disease"],)):
        if haversine_km(clat, clon, a["center_lat"], a["center_lon"]) <= config.OUTBREAK_RADIUS_KM:
            merged = sorted(set(json.loads(a["case_ids"])) | set(ids))
            db.execute("UPDATE outbreak_alerts SET case_ids=?, center_lat=?, center_lon=?, updated_at=? WHERE id=?",
                       (json.dumps(merged), clat, clon, t, a["id"]))
            return db.one("SELECT * FROM outbreak_alerts WHERE id=?", (a["id"],))
    aid = db.execute(
        "INSERT INTO outbreak_alerts(disease, district, center_lat, center_lon, case_ids, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (c["reportable_disease"], c["district"], clat, clon, json.dumps(ids), t, t),
    )
    return db.one("SELECT * FROM outbreak_alerts WHERE id=?", (aid,))
