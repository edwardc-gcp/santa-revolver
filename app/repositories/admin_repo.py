from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.core.exceptions import ConflictError
from app.db.database import commit_if_needed


def _row_to_user(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    data["email_verified"] = bool(data["email_verified"])
    return data


def get_user_by_email(conn: sqlite3.Connection, email: str) -> dict | None:
    """Find a user account by email address (case-insensitive)."""
    row = conn.execute(
        """
        SELECT id, email, password_hash, display_name, email_verified, role, created_at
        FROM users
        WHERE lower(email) = ?
        """,
        (email.strip().lower(),),
    ).fetchone()
    return _row_to_user(row)


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> dict | None:
    """Find a user account by primary key."""
    row = conn.execute(
        """
        SELECT id, email, password_hash, display_name, email_verified, role, created_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_to_user(row)


def create_user(
    conn: sqlite3.Connection,
    email: str,
    password_hash: str,
    display_name: str,
    role: str = "attendee",
    email_verified: bool = True,
) -> dict:
    """Insert a new user record and return it."""
    normalized_email = email.strip().lower()
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        cursor = conn.execute(
            """
            INSERT INTO users
                (email, password_hash, display_name, email_verified, role, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                normalized_email,
                password_hash,
                display_name,
                1 if email_verified else 0,
                role,
                now_iso,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(
            "An account with this email already exists.",
            code="email_exists",
        ) from exc

    commit_if_needed(conn)
    user = get_user_by_id(conn, int(cursor.lastrowid))
    assert user is not None
    return user


def list_admins(conn: sqlite3.Connection) -> list[dict]:
    """List all entries in the screen-admin whitelist."""
    rows = conn.execute(
        """
        SELECT email, role, added_at
        FROM admins
        ORDER BY added_at ASC, email ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def is_admin_email(conn: sqlite3.Connection, email: str) -> bool:
    """Return True if the email is present in the admins whitelist table."""
    row = conn.execute(
        "SELECT 1 FROM admins WHERE lower(email) = ? LIMIT 1",
        (email.strip().lower(),),
    ).fetchone()
    return row is not None


def add_admin(
    conn: sqlite3.Connection,
    email: str,
    role: str = "screen_admin",
) -> dict:
    """Add or update an email in the screen-admin whitelist."""
    normalized_email = email.strip().lower()
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO admins (email, role, added_at)
        VALUES (?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET role = excluded.role
        """,
        (normalized_email, role, now_iso),
    )
    commit_if_needed(conn)
    row = conn.execute(
        "SELECT email, role, added_at FROM admins WHERE email = ?",
        (normalized_email,),
    ).fetchone()
    assert row is not None
    return dict(row)


def remove_admin(conn: sqlite3.Connection, email: str) -> bool:
    """Remove an email from the screen-admin whitelist."""
    cursor = conn.execute(
        "DELETE FROM admins WHERE lower(email) = ?",
        (email.strip().lower(),),
    )
    commit_if_needed(conn)
    return cursor.rowcount > 0


def get_internal_secret(conn: sqlite3.Connection, key: str) -> str | None:
    """Fetch a stored internal configuration secret by key."""
    row = conn.execute(
        "SELECT value FROM internal_secrets WHERE key = ?",
        (key,),
    ).fetchone()
    return str(row["value"]) if row is not None else None


def set_internal_secret(conn: sqlite3.Connection, key: str, value: str) -> None:
    """Create or update an internal configuration secret."""
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO internal_secrets (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
        """,
        (key, value, now_iso),
    )
    commit_if_needed(conn)
