"""The portal's own SQLite database: server-side sessions, personal API tokens and API request counts."""
from __future__ import annotations

import os
import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id        TEXT PRIMARY KEY,
    actor     TEXT,
    actor_id  TEXT,
    profile   TEXT NOT NULL DEFAULT '{}',
    csrf      TEXT NOT NULL,
    data      TEXT NOT NULL DEFAULT '{}',
    created   INTEGER NOT NULL,
    expires   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_actor ON sessions(actor_id);
CREATE INDEX IF NOT EXISTS sessions_expires ON sessions(expires);
CREATE TABLE IF NOT EXISTS api_tokens (
    id          TEXT PRIMARY KEY,
    token_hash  TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    prefix      TEXT NOT NULL,
    actor       TEXT NOT NULL,
    actor_id    TEXT NOT NULL,
    source      TEXT NOT NULL,
    created     INTEGER NOT NULL,
    expires     INTEGER NOT NULL,
    last_used   INTEGER
);
CREATE INDEX IF NOT EXISTS api_tokens_actor ON api_tokens(actor_id);
CREATE TABLE IF NOT EXISTS request_counts (
    key  TEXT NOT NULL,
    at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS request_counts_key ON request_counts(key, at);
"""


def _open(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(path: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    conn = _open(path)
    try:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass
        conn.executescript(SCHEMA)
    finally:
        conn.close()


def get() -> sqlite3.Connection:
    conn = g.get("_db")
    if conn is None:
        conn = g._db = _open(current_app.config["DATABASE_PATH"])
    return conn


def close(_exc=None) -> None:
    conn = g.pop("_db", None)
    if conn is not None:
        conn.close()


def execute(sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
    return get().execute(sql, params)


def one(sql: str, params: tuple | list = ()):
    return get().execute(sql, params).fetchone()


def all_rows(sql: str, params: tuple | list = ()) -> list:
    return get().execute(sql, params).fetchall()
