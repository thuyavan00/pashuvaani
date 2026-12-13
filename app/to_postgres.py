"""Copy the SQLite database into Postgres (DATABASE_URL), then check that every table has the same rows.

    uv run --env-file .env python -m app.to_postgres                 # data/pashuvaani.db -> DATABASE_URL
    uv run --env-file .env python -m app.to_postgres other.db        # another SQLite file
    uv run --env-file .env python -m app.to_postgres --replace       # empty the Postgres tables first

The SQLite file is only read, never changed: it stays as the backup. Voice notes and photos stay on disk
(data/media); the database keeps their paths.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from . import config, db

# parents before children, for the foreign keys
ORDER = ["farmers", "vet_hospitals", "officials", "animals", "cases", "messages", "conversations", "notes",
         "chat_links", "chat_texts", "case_offers", "official_alerts", "outbreak_alerts"]


def main(argv: list[str]) -> int:
    if not config.DATABASE_URL:
        print("DATABASE_URL is not set (run with: uv run --env-file .env python -m app.to_postgres)")
        return 2
    replace = "--replace" in argv
    paths = [a for a in argv if not a.startswith("--")]
    src_path = Path(paths[0]) if paths else config.DB_PATH
    src = sqlite3.connect(f"file:{src_path.as_posix()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = [r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'"
                                        " AND name NOT LIKE 'sqlite_%'")]
    unknown = sorted(set(tables) - set(ORDER))
    if unknown:
        print(f"Tables this tool does not know: {unknown}. Add them to ORDER first.")
        return 2

    pg = db.connect()   # creates the tables and columns in Postgres
    present = [t for t in ORDER if t in tables]
    filled = [t for t in present if db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"]]
    if filled and not replace:
        print(f"Postgres already has data in {filled}. Nothing copied. Use --replace to empty them first.")
        return 1
    with pg.transaction():
        if replace:
            pg.execute("TRUNCATE " + ", ".join(present) + " RESTART IDENTITY CASCADE")
        for t in present:
            pg_cols = {r["column_name"] for r in pg.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name=%s", (t,)).fetchall()}
            rows = src.execute(f"SELECT * FROM {t}").fetchall()
            if not rows:
                continue
            cols = [c for c in rows[0].keys() if c in pg_cols]
            sql = f"INSERT INTO {t}({', '.join(cols)}) VALUES({', '.join(['%s'] * len(cols))})"
            with pg.cursor() as cur:
                cur.executemany(sql, [tuple(r[c] for c in cols) for r in rows])
            if "id" in cols:   # new rows continue after the copied ids
                pg.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), (SELECT MAX(id) FROM {t}))")

    ok = True
    print(f"{'table':18} {'sqlite':>7} {'postgres':>9}")
    for t in present:
        a = src.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        b = db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"]
        ok &= a == b
        print(f"{t:18} {a:>7} {b:>9}{'' if a == b else '   <-- different'}")
    print("All rows copied." if ok else "Some tables differ.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
