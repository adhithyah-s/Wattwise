"""Opt-in application storage for a pre-migrated PostgreSQL database.

Use the same transaction boundary and result shape as storage.transaction.
Schema ownership belongs to the installer, never to the application.
"""
from contextlib import contextmanager
from functools import lru_cache
import os
import re
from threading import Lock

_pool = None
_guard = Lock()


@lru_cache(maxsize=256)
def _row_type(names):
    class Record(tuple):
        def keys(self):
            return names

        def __getitem__(self, key):
            return super().__getitem__(names.index(key) if isinstance(key, str) else key)
    return Record


def _rows(cursor):
    names = tuple(c.name for c in cursor.description or ())
    # rowid only supplies a stable insertion order, just as in SQLite.
    if "rowid" in names:
        idx = names.index("rowid")
        record = _row_type(names[:idx] + names[idx+1:])
        return lambda values: record(values[:idx] + values[idx+1:])
    return _row_type(names)


def _configure(conn):
    with conn.transaction():
        conn.execute("SET search_path TO pg_catalog, ww_runtime, pg_temp")
        conn.execute("SET lock_timeout = '30s'")
        conn.execute("SET statement_timeout = '60s'")


def pool():
    global _pool
    with _guard:
        if _pool is None:
            from psycopg.conninfo import conninfo_to_dict
            from psycopg_pool import ConnectionPool
            dsn = os.environ["WATTWISE_POSTGRES_DSN"]
            info = conninfo_to_dict(dsn)
            if not all(info.get(k) for k in ("dbname", "user", "host")):
                raise ValueError("Supply an explicit PostgreSQL database, host and role.")
            if info.get("service") or info.get("hostaddr") or "," in info["host"]:
                raise ValueError("Configure one explicit database host.")
            if info["host"] not in ("127.0.0.1", "::1") and info.get("sslmode") != "verify-full":
                raise ValueError("Remote PostgreSQL requires sslmode=verify-full.")
            _pool = ConnectionPool(dsn, min_size=0, max_size=6, timeout=15,
                                   kwargs={"connect_timeout": 5, "row_factory": _rows},
                                   configure=_configure, open=True)
        return _pool


def close():
    global _pool
    with _guard:
        if _pool is not None:
            _pool.close()
            _pool = None


class Database:
    """Translate the small set of SQLite conventions used by the application."""
    def __init__(self, conn):
        self.conn = conn

    def execute(self, statement, params=()):
        sql = statement.strip()
        # SQLite lazily initializes these objects. Migration v1 supplies them,
        # including native PostgreSQL equivalents of the SQLite triggers.
        if sql.startswith(("CREATE TABLE IF NOT EXISTS ", "CREATE INDEX IF NOT EXISTS ",
                           "CREATE VIEW IF NOT EXISTS ", "CREATE TRIGGER IF NOT EXISTS ")):
            return None
        lookup = re.fullmatch(r"SELECT 1 FROM sqlite_master WHERE name='(\w+)'", sql)
        if lookup:
            return self.conn.execute("SELECT 1 WHERE to_regclass(%s) IS NOT NULL",
                                     ("ww_runtime." + lookup[1],))
        if sql == "PRAGMA table_info(campus_actions)":
            sql = """SELECT column_name AS name FROM information_schema.columns
                     WHERE table_schema='ww_runtime' AND table_name='campus_actions'"""
        if sql.startswith("INSERT OR IGNORE INTO "):
            sql = sql.replace("INSERT OR IGNORE", "INSERT", 1) + " ON CONFLICT DO NOTHING"
        return self.conn.execute(sql.replace("?", "%s"), params)

    def executemany(self, statement, values):
        with self.conn.cursor() as cursor:
            cursor.executemany(statement.replace("?", "%s"), values)


@contextmanager
def transaction(write):
    with pool().connection() as conn, conn.transaction():
        if write:
            # Preserve BEGIN IMMEDIATE semantics for existing read/check/write
            # flows across processes. Readers never acquire this lock.
            conn.execute("SELECT pg_advisory_xact_lock(172635, 1)")
        else:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        version = conn.execute("SELECT version FROM ww_runtime.schema_version").fetchall()
        if version != [(1,)]:
            raise RuntimeError("Unsupported WattWise PostgreSQL schema version.")
        yield Database(conn)
