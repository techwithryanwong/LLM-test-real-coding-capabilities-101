"""SQLite schema for client review rounds."""
from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE charts (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    latest_version INTEGER NOT NULL,          -- newest published version
    status TEXT NOT NULL DEFAULT 'not_sent'   -- not_sent | in_review | approved | changes_requested
);
CREATE TABLE rounds (
    id INTEGER PRIMARY KEY,
    number INTEGER NOT NULL UNIQUE,           -- 1, 2, 3 ... shown to the client
    status TEXT NOT NULL DEFAULT 'open',      -- open | submitted | closed
    closed_at TEXT
);
CREATE TABLE items (                          -- one chart version sent in one round
    id INTEGER PRIMARY KEY,
    round_id INTEGER NOT NULL REFERENCES rounds(id),
    chart_id INTEGER NOT NULL REFERENCES charts(id),
    version INTEGER NOT NULL,
    position INTEGER NOT NULL,
    verdict TEXT,                             -- approved | changes | NULL (not answered yet)
    comment TEXT,
    answered_by TEXT
);
CREATE TABLE notes (                          -- the chart's feedback thread
    id INTEGER PRIMARY KEY,
    chart_id INTEGER NOT NULL REFERENCES charts(id),
    round_id INTEGER,
    kind TEXT NOT NULL,                       -- client_comment | status
    text TEXT NOT NULL,
    version INTEGER,
    author TEXT
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", isolation_level=None)  # autocommit; use BEGIN/COMMIT explicitly
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def add_chart(conn, code: str, version: int = 1) -> int:
    return conn.execute("INSERT INTO charts (code, latest_version) VALUES (?, ?)", (code, version)).lastrowid


def publish(conn, code: str) -> int:
    """A new version of the chart is published."""
    conn.execute("UPDATE charts SET latest_version = latest_version + 1 WHERE code = ?", (code,))
    return conn.execute("SELECT latest_version FROM charts WHERE code = ?", (code,)).fetchone()[0]


def answer(conn, round_number: int, code: str, verdict, comment=None, by="client") -> None:
    """The client answers one chart on the review page (round stays open until they submit)."""
    conn.execute(
        "UPDATE items SET verdict = ?, comment = ?, answered_by = ? WHERE round_id = "
        "(SELECT id FROM rounds WHERE number = ?) AND chart_id = (SELECT id FROM charts WHERE code = ?)",
        (verdict, comment, by, round_number, code))


def submit(conn, round_number: int) -> None:
    conn.execute("UPDATE rounds SET status = 'submitted' WHERE number = ?", (round_number,))
