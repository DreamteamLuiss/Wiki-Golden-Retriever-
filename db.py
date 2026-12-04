"""SQLite storage layer: schema + helpers shared by ingest and report."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "wiki_edits.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS edits (
    event_id    TEXT PRIMARY KEY,      -- meta.id (UUID), dedupes replays after reconnect
    rc_id       INTEGER,               -- recentchange id (unique per wiki)
    wiki        TEXT NOT NULL,         -- e.g. enwiki, dewiki, commonswiki
    title       TEXT NOT NULL,
    namespace   INTEGER,               -- 0 = articles
    type        TEXT NOT NULL,         -- edit | new
    user        TEXT,
    bot         INTEGER NOT NULL,      -- 0/1
    minor       INTEGER,               -- 0/1
    ts          INTEGER NOT NULL,      -- unix seconds
    len_old     INTEGER,
    len_new     INTEGER,
    rev_old     INTEGER,
    rev_new     INTEGER,
    comment     TEXT,
    url         TEXT
);
CREATE INDEX IF NOT EXISTS idx_edits_ts         ON edits(ts);
CREATE INDEX IF NOT EXISTS idx_edits_wiki_title ON edits(wiki, title);

-- Stores the stream position so a restarted ingester resumes where it stopped.
CREATE TABLE IF NOT EXISTS stream_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")  # WAL: readers read while ingest.py writes. Nobody gets locked in.
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    return conn


def get_state(conn, key):
    row = conn.execute("SELECT value FROM stream_state WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def set_state(conn, key, value):
    conn.execute(
        "INSERT INTO stream_state(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
