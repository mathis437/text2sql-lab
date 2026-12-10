"""Run model-written SQL safely: read-only, one statement, row cap, time limit."""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

DB_PATH = Path("data/Chinook_Sqlite.sqlite")
MAX_ROWS = 10_000
TIMEOUT_S = 5.0


class SqlRefused(Exception):
    """The statement is not a single read-only query."""


class SqlTimeout(Exception):
    pass


def connect(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")

    def authorizer(action, *_):
        ok = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
        return sqlite3.SQLITE_OK if action in ok else sqlite3.SQLITE_DENY

    conn.set_authorizer(authorizer)
    return conn


def clean(sql: str) -> str:
    """Strip code fences and a trailing semicolon."""
    s = sql.strip()
    s = re.sub(r"^```(?:sql)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    return s.strip().rstrip(";").strip()


def run(sql: str, conn: sqlite3.Connection | None = None, timeout: float = TIMEOUT_S):
    """Return (column_names, rows). Raises SqlRefused, SqlTimeout or sqlite3.Error."""
    sql = clean(sql)
    if not sql:
        raise SqlRefused("empty statement")
    own = conn is None
    conn = conn or connect()
    start = time.monotonic()

    def guard():
        return 1 if time.monotonic() - start > timeout else 0

    conn.set_progress_handler(guard, 10_000)
    try:
        cur = conn.execute(sql)  # sqlite3 raises ProgrammingError if there is more than one statement
        cols = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(MAX_ROWS + 1)
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "interrupted" in msg:
            raise SqlTimeout(f"query exceeded {timeout}s") from e
        if "not authorized" in msg or "readonly" in msg:
            raise SqlRefused("only read-only queries are allowed") from e
        raise
    except (sqlite3.ProgrammingError, sqlite3.Warning) as e:
        # one statement only: Python 3.11 and older raise Warning, 3.12 and newer raise ProgrammingError
        raise SqlRefused(str(e)) from e
    except sqlite3.DatabaseError as e:
        if "not authorized" in str(e).lower():
            raise SqlRefused("only read-only queries are allowed") from e
        raise
    finally:
        conn.set_progress_handler(None, 0)
        if own:
            conn.close()
    if len(rows) > MAX_ROWS:
        raise SqlRefused(f"more than {MAX_ROWS} rows")
    return cols, rows
