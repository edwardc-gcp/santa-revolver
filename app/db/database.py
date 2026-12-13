from __future__ import annotations

import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.config import get_settings

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_depth_lock = threading.Lock()
_atomic_depths: dict[int, int] = {}


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with row dicts and foreign keys."""
    resolved_path = db_path if db_path is not None else get_settings().db_path
    if resolved_path != ":memory:":
        parent = Path(resolved_path).parent
        if str(parent) and str(parent) != ".":
            parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(
        resolved_path,
        timeout=30.0,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str | None = None) -> None:
    """Initialize all database tables and indexes from schema.sql."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema_sql)
    finally:
        conn.close()


def is_in_atomic_transaction(conn: sqlite3.Connection) -> bool:
    """Return True if the connection is currently inside an atomic_transaction block."""
    with _depth_lock:
        return _atomic_depths.get(id(conn), 0) > 0


def commit_if_needed(conn: sqlite3.Connection) -> None:
    """Commit standalone writes when using a non-autocommit SQLite connection."""
    if conn.isolation_level is not None and not is_in_atomic_transaction(conn):
        conn.commit()


@contextmanager
def atomic_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute a block inside a BEGIN IMMEDIATE transaction (or nested savepoint)."""
    conn_id = id(conn)
    with _depth_lock:
        depth = _atomic_depths.get(conn_id, 0)
        _atomic_depths[conn_id] = depth + 1

    use_savepoint = depth > 0 or conn.in_transaction
    savepoint_name = f"sp_{uuid.uuid4().hex[:12]}" if use_savepoint else ""

    try:
        if use_savepoint:
            conn.execute(f"SAVEPOINT {savepoint_name}")
        else:
            conn.execute("BEGIN IMMEDIATE")
    except BaseException:
        with _depth_lock:
            remaining = _atomic_depths.get(conn_id, 1) - 1
            if remaining <= 0:
                _atomic_depths.pop(conn_id, None)
            else:
                _atomic_depths[conn_id] = remaining
        raise

    try:
        yield conn
    except BaseException:
        if use_savepoint:
            conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint_name}")
            conn.execute(f"RELEASE SAVEPOINT {savepoint_name}")
        elif conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    else:
        if use_savepoint:
            conn.execute(f"RELEASE SAVEPOINT {savepoint_name}")
        elif conn.in_transaction:
            conn.execute("COMMIT")
    finally:
        with _depth_lock:
            remaining = _atomic_depths.get(conn_id, 1) - 1
            if remaining <= 0:
                _atomic_depths.pop(conn_id, None)
            else:
                _atomic_depths[conn_id] = remaining
