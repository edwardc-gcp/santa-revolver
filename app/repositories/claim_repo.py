from __future__ import annotations

import sqlite3

from app.core.exceptions import ConflictError
from app.db.database import commit_if_needed


def get_claim_by_id(conn: sqlite3.Connection, claim_id: int) -> dict | None:
    """Load a single claim record joined with its campaign slug."""
    row = conn.execute(
        """
        SELECT c.id, c.campaign_id, camp.slug AS campaign_slug,
               c.voucher_id, c.email, c.coupon_url, c.claimed_at
        FROM claims c
        JOIN campaigns camp ON camp.id = c.campaign_id
        WHERE c.id = ?
        """,
        (claim_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def get_claim_by_campaign_and_email(
    conn: sqlite3.Connection,
    campaign_id: int,
    email: str,
) -> dict | None:
    """Look up an attendee's existing claim within a campaign."""
    row = conn.execute(
        """
        SELECT c.id, c.campaign_id, camp.slug AS campaign_slug,
               c.voucher_id, c.email, c.coupon_url, c.claimed_at
        FROM claims c
        JOIN campaigns camp ON camp.id = c.campaign_id
        WHERE c.campaign_id = ? AND lower(c.email) = ?
        """,
        (campaign_id, email.strip().lower()),
    ).fetchone()
    return dict(row) if row is not None else None


def create_claim(
    conn: sqlite3.Connection,
    campaign_id: int,
    voucher_id: int,
    email: str,
    coupon_url: str,
    claimed_at: str,
) -> dict:
    """Record a new voucher claim for an attendee and return the persisted detail."""
    normalized_email = email.strip().lower()
    try:
        cursor = conn.execute(
            """
            INSERT INTO claims (campaign_id, voucher_id, email, coupon_url, claimed_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (campaign_id, voucher_id, normalized_email, coupon_url, claimed_at),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(
            "This account has already claimed a voucher for this campaign.",
            code="already_claimed",
        ) from exc

    commit_if_needed(conn)
    claim = get_claim_by_id(conn, int(cursor.lastrowid))
    assert claim is not None
    return claim


def delete_claim_by_campaign_and_email(
    conn: sqlite3.Connection,
    campaign_id: int,
    email: str,
) -> int:
    """Remove an attendee's claim record for a campaign and return deleted count."""
    cursor = conn.execute(
        "DELETE FROM claims WHERE campaign_id = ? AND lower(email) = ?",
        (campaign_id, email.strip().lower()),
    )
    commit_if_needed(conn)
    return int(cursor.rowcount)


def search_claims(
    conn: sqlite3.Connection,
    campaign_id: int,
    email_filter: str = "",
) -> list[dict]:
    """List campaign claims with optional attendee email substring filtering."""
    params: list[object] = [int(campaign_id)]
    sql = (
        "SELECT c.id, c.campaign_id, camp.slug AS campaign_slug, "
        "c.voucher_id, c.email, c.coupon_url, c.claimed_at "
        "FROM claims c "
        "JOIN campaigns camp ON camp.id = c.campaign_id "
        "WHERE c.campaign_id = ?"
    )
    if email_filter:
        sql += " AND c.email LIKE ?"
        params.append(f"%{email_filter}%")
    sql += " ORDER BY c.id DESC"
    rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]
