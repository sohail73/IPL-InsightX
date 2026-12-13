"""
api/db.py  -  Database layer (users, sessions, API keys, usage logs)
====================================================================
Two backends with the same interface:

* SQLite (default): zero setup, perfect for local development. The file is lost on hosts with an
  ephemeral disk (for example a free Render web service).
* PostgreSQL: used automatically when the DATABASE_URL environment variable is set
  (for example a free Neon database). Data survives restarts and redeploys.

The rest of the code only uses `with db.conn() as c: c.execute("... ? ...", params)`, so it does not care
which backend is active.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))


def _default_db_path() -> Path:
    """data/api.db next to the project; falls back to the temp folder if that folder is read-only (some hosts)."""
    path = Path(__file__).resolve().parents[1] / "data" / "api.db"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if os.access(path.parent, os.W_OK):
            return path
    except OSError:
        pass
    import tempfile
    return Path(tempfile.gettempdir()) / "ipl_insightx_api.db"


DB_PATH = Path(os.environ.get("IPL_DB_PATH", _default_db_path()))


def backend() -> str:
    return "postgres" if USE_PG else "sqlite"


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, name TEXT,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_keys(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, key_hash TEXT UNIQUE NOT NULL,
    prefix TEXT NOT NULL, created_at TEXT NOT NULL, revoked_at TEXT);
CREATE TABLE IF NOT EXISTS usage(
    id INTEGER PRIMARY KEY AUTOINCREMENT, key_id INTEGER, user_id INTEGER, endpoint TEXT,
    method TEXT, status INTEGER, ts TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_usage_user_ts ON usage(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_usage_key_ts ON usage(key_id, ts);
"""

PG_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS users(id BIGSERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT, "
    "password_hash TEXT NOT NULL, created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id BIGINT NOT NULL, expires_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS api_keys(id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL, key_hash TEXT UNIQUE NOT NULL, "
    "prefix TEXT NOT NULL, created_at TEXT NOT NULL, revoked_at TEXT)",
    "CREATE TABLE IF NOT EXISTS usage(id BIGSERIAL PRIMARY KEY, key_id BIGINT, user_id BIGINT, endpoint TEXT, "
    "method TEXT, status INTEGER, ts TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_usage_user_ts ON usage(user_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_usage_key_ts ON usage(key_id, ts)",
]


# ----------------------------------------------------------------------------
# PostgreSQL adapter (makes psycopg look like sqlite3 for our small set of queries)
# ----------------------------------------------------------------------------
class _Row(dict):
    """Row that supports both row["name"] and row[0], like sqlite3.Row."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _row_factory(cursor):
    names = [d.name for d in cursor.description] if cursor.description else []
    return lambda values: _Row(zip(names, values))


class _Cursor:
    def __init__(self, cur, lastrowid=None):
        self._cur = cur
        self.rowcount = cur.rowcount               # read eagerly: the connection may go back to the pool
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self._cur.fetchall())


class _PgConn:
    _TABLES_WITH_ID = {"users", "api_keys", "usage"}

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql: str, params=()):
        sql = sql.replace("?", "%s")
        want_id = False
        parts = sql.split()
        if len(parts) > 2 and parts[0].upper() == "INSERT" and parts[2].split("(")[0].lower() in self._TABLES_WITH_ID:
            sql, want_id = sql + " RETURNING id", True
        cur = self._raw.execute(sql, params)
        lastrowid = cur.fetchone()["id"] if want_id else None
        return _Cursor(cur, lastrowid)


_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg_pool import ConnectionPool

        _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=5, timeout=30, open=True,
                               kwargs={"row_factory": _row_factory}, check=ConnectionPool.check_connection)
        with _pool.connection() as raw:
            for stmt in PG_SCHEMA:
                raw.execute(stmt)
    return _pool


@contextmanager
def conn():
    if USE_PG:
        with _get_pool().connection() as raw:      # commits on success, rolls back on error
            yield _PgConn(raw)
        return
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        c.executescript(SQLITE_SCHEMA)
        yield c
        c.commit()
    finally:
        c.close()


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def month_start() -> str:
    n = now()
    return iso(n.replace(day=1, hour=0, minute=0, second=0, microsecond=0))


def minute_ago() -> str:
    return iso(now() - timedelta(seconds=60))
