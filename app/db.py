"""Storage for farmers, cases, voice notes, conversation state and outbreak alerts.

Postgres when DATABASE_URL is set, otherwise one SQLite file (tests, offline demos). The rest of the app
writes SQLite-style SQL with ? placeholders; _pg_sql() turns it into Postgres SQL. Copy an existing SQLite
database into Postgres with: uv run --env-file .env python -m app.to_postgres"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from decimal import Decimal
from functools import lru_cache
import time
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

_lock = threading.RLock()
_conn: Any = None          # sqlite3.Connection or psycopg.Connection

SCHEMA = """
CREATE TABLE IF NOT EXISTS farmers (
    id INTEGER PRIMARY KEY,
    channel_id TEXT UNIQUE NOT NULL,            -- e.g. "app:naveen"
    phone TEXT,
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
CREATE TABLE IF NOT EXISTS vet_hospitals (       -- one row per doctor / vet clinic
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT,
    district TEXT,
    lat REAL,
    lon REAL
);
CREATE TABLE IF NOT EXISTS notes (              -- a farmer asks PashuVaani to tell the doctor something
    id INTEGER PRIMARY KEY,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id),
    case_id INTEGER REFERENCES cases(id),
    vet_hospital_id INTEGER REFERENCES vet_hospitals(id),
    text TEXT NOT NULL,                         -- in the farmer's language
    text_en TEXT,
    created_at REAL NOT NULL,
    read_at REAL
);
CREATE TABLE IF NOT EXISTS chat_links (            -- a Telegram/WhatsApp chat that belongs to a farmer's profile
    chat_channel TEXT PRIMARY KEY,                -- "tg:<chat id>"
    farmer_channel TEXT NOT NULL,                 -- the farmer's own channel_id, e.g. "app:naveen"
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_texts (            -- the words of a voice reply sent in Telegram/WhatsApp
    key TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS case_offers (           -- a case shown to a doctor on Telegram, waiting for "Accept"
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    vet_id INTEGER NOT NULL REFERENCES vet_hospitals(id),
    chat_id TEXT NOT NULL,                        -- the doctor's Telegram chat
    message_id INTEGER,                           -- the offer message, edited when the case is taken or expires
    sent_at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'           -- open|accepted|taken|passed|expired
);
CREATE TABLE IF NOT EXISTS officials (              -- the district veterinary officer / 1962 desk: every red case at once
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    district TEXT,
    tg_chat TEXT,                                 -- their Telegram chat, linked by the QR code on the district page
    link_code TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS official_alerts (       -- an emergency card sent to an official, edited once one of them calls
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    official_id INTEGER NOT NULL REFERENCES officials(id),
    chat_id TEXT NOT NULL,
    message_id INTEGER,
    sent_at REAL NOT NULL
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


def is_pg() -> bool:
    return bool(config.DATABASE_URL)


def connect() -> Any:
    global _conn
    with _lock:
        if _conn is None:
            if is_pg():
                _conn = _pg_connect()
            else:
                config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
                _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
                _conn.row_factory = sqlite3.Row
                _conn.execute("PRAGMA journal_mode=WAL")
                _conn.execute("PRAGMA foreign_keys=ON")
                _conn.executescript(SCHEMA)
                _migrate(_conn)
        return _conn


# ---------- Postgres ----------

ID_TABLES = {"farmers", "animals", "cases", "messages", "vet_hospitals", "notes", "case_offers", "officials",
             "official_alerts", "outbreak_alerts"}   # tables with an "id" column: INSERT ... RETURNING id


def pg_type(decl: str) -> str:
    """SQLite column types -> Postgres. Times are time.time() floats: DOUBLE PRECISION, never REAL (4 bytes)."""
    decl = decl.replace("INTEGER PRIMARY KEY", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
    decl = re.sub(r"\bREAL\b", "DOUBLE PRECISION", decl)
    return re.sub(r"\bINTEGER\b", "BIGINT", decl)


def _pg_connect() -> Any:
    import psycopg
    from psycopg.rows import dict_row
    conn = psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row)
    for stmt in pg_type(SCHEMA).split(";"):
        if stmt.strip():
            conn.execute(stmt)
    for table, col, decl in MIGRATIONS:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {pg_type(decl)}")
    return conn


@lru_cache(maxsize=2048)
def _pg_sql(sql: str) -> str:
    """The app's SQLite SQL, as Postgres SQL."""
    ignore = re.search(r"\bINSERT OR IGNORE INTO\b", sql)
    if ignore:
        sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO") + " ON CONFLICT DO NOTHING"
    sql = sql.replace("IS NOT ?", "IS DISTINCT FROM ?")
    sql = sql.replace("MAX(COALESCE(", "GREATEST(COALESCE(")   # SQLite's MAX(a, b, ...) of values
    sql = re.sub(r"\bDESC\b(?!\s+NULLS)", "DESC NULLS LAST", sql)   # SQLite puts empty values last
    sql = sql.replace("%", "%%").replace("?", "%s")
    m = re.match(r"\s*INSERT INTO\s+(\w+)", sql)
    if m and m.group(1) in ID_TABLES:
        sql += " RETURNING id"
    return sql


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    """Postgres sums are Decimal: make them ints/floats like SQLite's."""
    for k, v in row.items():
        if isinstance(v, Decimal):
            row[k] = int(v) if v == v.to_integral_value() else float(v)
    return row


def _run(sql: str, params: tuple | dict) -> Any:
    """Run one statement and return the cursor. A lost Postgres connection is opened again once."""
    global _conn
    with _lock:
        if not is_pg():
            return connect().execute(sql, params)
        import psycopg
        try:
            return connect().execute(_pg_sql(sql), tuple(params) if not isinstance(params, dict) else params)
        except psycopg.OperationalError:
            if _conn is not None and not _conn.closed:
                raise
            _conn = None
            return connect().execute(_pg_sql(sql), tuple(params) if not isinstance(params, dict) else params)


# Columns added after the first release. ALTER TABLE keeps existing databases working.
MIGRATIONS = [
    ("farmers", "link_code", "TEXT"),                         # secret part of the farmer's own Telegram QR code
    ("animals", "count", "INTEGER NOT NULL DEFAULT 1"),      # herd size for an unnamed group, 1 for a named animal
    ("animals", "updated_at", "REAL"),
    ("animals", "last_case_id", "INTEGER"),
    ("animals", "name_en", "TEXT"),
    ("cases", "demo", "INTEGER NOT NULL DEFAULT 0"),   # demo data (app/demo.py), removed with `python -m app.demo remove`          # the name in English letters ("செலஸ்டின்" -> "Celestine")
    ("animals", "summary_json", "TEXT"),     # cached AI summary of the animal's history {local, en, lang}
    ("animals", "summary_at", "REAL"),       # when it was made; remade when a case changes after this
    ("cases", "vet_hospital_id", "INTEGER REFERENCES vet_hospitals(id)"),  # the doctor this case is sent to
    ("vet_hospitals", "doctor_name", "TEXT"),
    ("vet_hospitals", "demo", "INTEGER NOT NULL DEFAULT 0"),   # demo doctors (app/demo.py): never sent real cases
    ("messages", "sender", "TEXT"),            # out messages: NULL = PashuVaani, 'doctor' = the doctor's own reply
    ("messages", "tts_path", "TEXT"),          # doctor reply spoken in the farmer's language
    ("messages", "read_at", "REAL"),           # doctor reply: when the farmer heard or opened it
    ("vet_hospitals", "tg_chat", "TEXT"),      # the doctor's own Telegram chat ("tg:<id>"), linked by their QR code
    ("vet_hospitals", "link_code", "TEXT"),    # secret part of the doctor's QR code (t.me/<bot>?start=d<code>)
    ("vet_hospitals", "active_case_id", "INTEGER"),   # the case the doctor is talking about on Telegram now
    ("cases", "offer_expires_at", "REAL"),     # offered to every linked doctor until then (5 minutes)
    ("cases", "offer_state", "TEXT"),          # offered|taken|expired
    ("cases", "claimed_by", "INTEGER"),        # the doctor who accepted it
    ("cases", "claimed_at", "REAL"),
    ("cases", "official_id", "INTEGER"),       # the official who is calling the farmer about this emergency
    ("cases", "official_at", "REAL"),
    ("cases", "closed_reason", "TEXT"),        # recovered|referred|died|no_reply|dashboard (app/lifecycle.py)
    ("cases", "closed_at", "REAL"),
    ("cases", "citations", "TEXT"),
    ("cases", "doctor_followup_at", "REAL"),   # a doctor asked PashuVaani to check on the animal then
    ("cases", "doctor_followup_by", "INTEGER"),            # JSON list: the guideline pages the advice came from (app/guidelines.py)
]


def _migrate(conn: Any) -> None:
    for table, col, decl in MIGRATIONS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def reset_for_tests(path) -> None:
    """A fresh, empty database for one test. Never the real one: TEST_DATABASE_URL, or a temporary SQLite file."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        config.DB_PATH = path
        config.DATABASE_URL = config.TEST_DATABASE_URL
        if is_pg():
            import psycopg
            with psycopg.connect(config.DATABASE_URL, autocommit=True) as c:
                c.execute("DROP SCHEMA public CASCADE")
                c.execute("CREATE SCHEMA public")
            _pg_sql.cache_clear()


@contextmanager
def tx() -> Iterator[Any]:
    conn = connect()
    with _lock:
        if is_pg():
            with conn.transaction():
                yield conn
            return
        conn.execute("BEGIN")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def query(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    with _lock:
        cur = _run(sql, params)
        if is_pg():
            return [_plain(r) for r in cur.fetchall()]
        return [dict(r) for r in cur.fetchall()]


def one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | dict = ()) -> int:
    """Run a statement; for an INSERT, return the new row's id (0 if none, e.g. INSERT OR IGNORE skipped it)."""
    with _lock:
        cur = _run(sql, params)
        if not is_pg():
            return cur.lastrowid or 0
        if cur.description:   # INSERT ... RETURNING id
            row = cur.fetchone()
            return row["id"] if row else 0
        return 0


def changed(sql: str, params: tuple | dict = ()) -> int:
    """Run an UPDATE and return how many rows it changed (used to let only the first doctor take a case)."""
    with _lock:
        return _run(sql, params).rowcount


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
    """The farmer's unnamed group of this species (created with count 1 if new)."""
    return upsert_animal(farmer_id, species)


def apply_herd_update(farmer_id: int, species: str, name: str, update: str, count: int,
                      case_id: int | None = None, name_en: str = "") -> int:
    """What the farmer said about an animal or group:
    update="set"    -> the farmer gave a number: the group now has `count` animals (named animal: 1)
    update="remove" -> sold or died: the named animal / the whole unnamed group is gone (count 0, kept for history)
    update="none"   -> only mentioned: create it if new, change nothing else."""
    aid = upsert_animal(farmer_id, species, name, count if update == "set" else 0, case_id)
    if update == "remove":
        execute("UPDATE animals SET count=0, updated_at=? WHERE id=?", (now(), aid))
    elif update == "set" and not name and count > 0:
        execute("UPDATE animals SET count=? WHERE id=?", (count, aid))
    elif name:  # a named animal mentioned again is back in the herd
        execute("UPDATE animals SET count=1 WHERE id=? AND count=0", (aid,))
    name_en = (name_en or (name if name.isascii() else "")).strip()
    if name and name_en:
        execute("UPDATE animals SET name_en=? WHERE id=? AND (name_en IS NULL OR name_en='')", (name_en, aid))
    return aid


def add_note(farmer_id: int, case_id: int | None, vet_hospital_id: int | None, text: str, text_en: str) -> int:
    return execute("INSERT INTO notes(farmer_id, case_id, vet_hospital_id, text, text_en, created_at) VALUES(?,?,?,?,?,?)",
                   (farmer_id, case_id, vet_hospital_id, text, text_en, now()))


def upsert_animal(farmer_id: int, species: str, name: str = "", count: int = 0,
                  case_id: int | None = None) -> int:
    """Herd tracking. A named animal ("Gauri") is one row; unnamed animals of a species are one group
    row whose count is the herd size the farmer last reported ("I have 5 goats")."""
    name = (name or "").strip()
    t = now()
    if name:
        a = one("SELECT * FROM animals WHERE farmer_id=? AND LOWER(name)=LOWER(?)", (farmer_id, name))
        if a:
            execute("UPDATE animals SET species=?, updated_at=?, last_case_id=COALESCE(?, last_case_id) WHERE id=?",
                    (species if species not in ("other", "unknown") else a["species"], t, case_id, a["id"]))
            return a["id"]
        return execute("INSERT INTO animals(farmer_id, species, name, count, created_at, updated_at, last_case_id)"
                       " VALUES(?,?,?,1,?,?,?)", (farmer_id, species, name, t, t, case_id))
    a = one("SELECT * FROM animals WHERE farmer_id=? AND species=? AND (name IS NULL OR name='')"
            " ORDER BY id LIMIT 1", (farmer_id, species))
    if a:
        execute("UPDATE animals SET count=CASE WHEN ?>0 THEN ? ELSE count END, updated_at=?,"
                " last_case_id=COALESCE(?, last_case_id) WHERE id=?", (count, count, t, case_id, a["id"]))
        return a["id"]
    return execute("INSERT INTO animals(farmer_id, species, count, created_at, updated_at, last_case_id)"
                   " VALUES(?,?,?,?,?,?)", (farmer_id, species, max(count, 1), t, t, case_id))


# ---------- cases ----------

def create_case(farmer: dict[str, Any], vet_hospital_id: int | None = None) -> int:
    t = now()
    return execute(
        "INSERT INTO cases(farmer_id, status, lat, lon, village, district, language, vet_hospital_id,"
        " created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (farmer["id"], "gathering", farmer.get("lat"), farmer.get("lon"), farmer.get("village"),
         farmer.get("district"), farmer.get("language"), vet_hospital_id, t, t),
    )


JSON_CASE_FIELDS = {"symptoms_en", "first_aid", "nearest_vet", "citations"}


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
