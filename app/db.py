"""SQLite storage for farmers, cases, voice notes, conversation state and outbreak alerts."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS farmers (
    id INTEGER PRIMARY KEY,
    channel_id TEXT UNIQUE NOT NULL,            -- e.g. "tg:123456789" (Telegram chat id)
    phone TEXT,                                 -- filled when the farmer taps "share phone number"
    name TEXT,
    village TEXT,
    district TEXT,
    state TEXT,
    language TEXT,
    lat REAL,
    lon REAL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS animals (
    id INTEGER PRIMARY KEY,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id),
    species TEXT NOT NULL,
    name TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id),
    animal_id INTEGER REFERENCES animals(id),
    species TEXT,
    animals_affected INTEGER,
    status TEXT NOT NULL DEFAULT 'gathering',   -- gathering|confirming|advised|escalated|followup_sent|resolved|worse|closed
    condition_local TEXT,
    condition_en TEXT,
    urgency TEXT,                               -- green|yellow|red
    reportable_disease TEXT,                    -- fmd|lumpy_skin|bird_flu|ppr|anthrax|NULL
    symptoms_en TEXT,                           -- JSON list
    facts_en TEXT,                              -- one-line read-back in English
    first_aid TEXT,                             -- JSON list (farmer language)
    advice_text TEXT,                           -- full spoken reply (farmer language)
    language TEXT,
    lat REAL,
    lon REAL,
    village TEXT,
    district TEXT,
    nearest_vet TEXT,                           -- JSON {name, phone, distance_km}
    needs_human INTEGER NOT NULL DEFAULT 0,
    followup_due REAL,
    followup_sent_at REAL,
    outcome TEXT,                               -- improved|same|worse
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    case_id INTEGER REFERENCES cases(id),
    farmer_id INTEGER NOT NULL REFERENCES farmers(id),
    direction TEXT NOT NULL,                    -- in|out
    kind TEXT NOT NULL,                         -- audio|image|text|location
    ext_message_id TEXT,                        -- channel message id, for de-duplication
    media_path TEXT,
    transcript TEXT,
    translation_en TEXT,
    language TEXT,
    stt_confidence REAL,
    created_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_ext ON messages(ext_message_id) WHERE ext_message_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS conversations (
    channel_id TEXT PRIMARY KEY,
    case_id INTEGER REFERENCES cases(id),
    stage TEXT NOT NULL,                        -- gathering|confirming|followup
    followups_asked INTEGER NOT NULL DEFAULT 0,
    confirm_attempts INTEGER NOT NULL DEFAULT 0,
    history TEXT NOT NULL DEFAULT '[]',         -- JSON list of {role, text}
    photo_paths TEXT NOT NULL DEFAULT '[]',     -- JSON list
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS vet_hospitals (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    district TEXT,
    lat REAL NOT NULL,
    lon REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS outbreak_alerts (
    id INTEGER PRIMARY KEY,
    disease TEXT NOT NULL,
    district TEXT,
    center_lat REAL NOT NULL,
    center_lon REAL NOT NULL,
    case_ids TEXT NOT NULL,                     -- JSON list
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
"""


def connect() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
            _conn.executescript(SCHEMA)
        return _conn


def reset_for_tests(path) -> None:
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        config.DB_PATH = path


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    conn = connect()
    with _lock:
        conn.execute("BEGIN")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def query(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    with _lock:
        return [dict(r) for r in connect().execute(sql, params).fetchall()]


def one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | dict = ()) -> int:
    with _lock:
        cur = connect().execute(sql, params)
        return cur.lastrowid or 0


def now() -> float:
    return time.time()


# ---------- farmers ----------

def get_or_create_farmer(channel_id: str, name: str | None = None) -> dict[str, Any]:
    """New farmers are registered automatically the first time they message the bot."""
    f = one("SELECT * FROM farmers WHERE channel_id=?", (channel_id,))
    if f:
        return f
    execute("INSERT OR IGNORE INTO farmers(channel_id, name, created_at) VALUES(?, ?, ?)", (channel_id, name, now()))
    return one("SELECT * FROM farmers WHERE channel_id=?", (channel_id,))  # type: ignore[return-value]


def update_farmer(farmer_id: int, **fields: Any) -> None:
    fields = {k: v for k, v in fields.items() if v is not None}
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    execute(f"UPDATE farmers SET {cols} WHERE id=?", (*fields.values(), farmer_id))


def get_or_create_animal(farmer_id: int, species: str) -> int:
    a = one("SELECT id FROM animals WHERE farmer_id=? AND species=? ORDER BY id LIMIT 1", (farmer_id, species))
    if a:
        return a["id"]
    return execute(
        "INSERT INTO animals(farmer_id, species, created_at) VALUES(?,?,?)", (farmer_id, species, now())
    )


# ---------- cases ----------

def create_case(farmer: dict[str, Any]) -> int:
    t = now()
    return execute(
        "INSERT INTO cases(farmer_id, status, lat, lon, village, district, language, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (farmer["id"], "gathering", farmer.get("lat"), farmer.get("lon"), farmer.get("village"),
         farmer.get("district"), farmer.get("language"), t, t),
    )


JSON_CASE_FIELDS = {"symptoms_en", "first_aid", "nearest_vet"}


def update_case(case_id: int, **fields: Any) -> None:
    for k in list(fields):
        if k in JSON_CASE_FIELDS and fields[k] is not None and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    fields["updated_at"] = now()
    cols = ", ".join(f"{k}=?" for k in fields)
    execute(f"UPDATE cases SET {cols} WHERE id=?", (*fields.values(), case_id))


def get_case(case_id: int) -> dict[str, Any] | None:
    c = one("SELECT * FROM cases WHERE id=?", (case_id,))
    return decode_case(c) if c else None


def decode_case(c: dict[str, Any]) -> dict[str, Any]:
    for k in JSON_CASE_FIELDS:
        if c.get(k):
            try:
                c[k] = json.loads(c[k])
            except (TypeError, json.JSONDecodeError):
                pass
    return c


# ---------- messages ----------

def message_seen(ext_message_id: str) -> bool:
    return one("SELECT 1 AS x FROM messages WHERE ext_message_id=?", (ext_message_id,)) is not None


def add_message(**fields: Any) -> int:
    fields.setdefault("created_at", now())
    cols = ", ".join(fields)
    qs = ", ".join("?" for _ in fields)
    return execute(f"INSERT INTO messages({cols}) VALUES({qs})", tuple(fields.values()))


# ---------- conversation state ----------

def get_conversation(channel_id: str) -> dict[str, Any] | None:
    c = one("SELECT * FROM conversations WHERE channel_id=?", (channel_id,))
    if not c:
        return None
    c["history"] = json.loads(c["history"])
    c["photo_paths"] = json.loads(c["photo_paths"])
    return c


def save_conversation(conv: dict[str, Any]) -> None:
    execute(
        "INSERT INTO conversations(channel_id, case_id, stage, followups_asked, confirm_attempts, history, photo_paths, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(channel_id) DO UPDATE SET case_id=excluded.case_id, stage=excluded.stage,"
        " followups_asked=excluded.followups_asked, confirm_attempts=excluded.confirm_attempts,"
        " history=excluded.history, photo_paths=excluded.photo_paths, updated_at=excluded.updated_at",
        (conv["channel_id"], conv.get("case_id"), conv["stage"], conv.get("followups_asked", 0),
         conv.get("confirm_attempts", 0), json.dumps(conv.get("history", []), ensure_ascii=False),
         json.dumps(conv.get("photo_paths", [])), now()),
    )


def clear_conversation(channel_id: str) -> None:
    execute("DELETE FROM conversations WHERE channel_id=?", (channel_id,))
