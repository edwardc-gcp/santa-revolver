from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.core.exceptions import BadRequestError
from app.db.database import atomic_transaction, commit_if_needed

_ALLOWED_SORT_COLUMNS: dict[str, str] = {
    "id": "id",
    "code": "code",
    "status": "status",
    "assigned_to": "assigned_to",
    "assigned_at": "assigned_at",
    "created_at": "created_at",
}


def upsert_vouchers(
    conn: sqlite3.Connection,
    campaign_id: int,
    items: list[tuple[str, str, str]],
) -> tuple[int, int]:
    """Insert or update campaign vouchers, returning (active_count, reserved_count)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    by_code: dict[str, str] = {}

    with atomic_transaction(conn):
        for code, coupon_url, status in items:
            normalized_code = code.strip()
            normalized_url = coupon_url.strip()
            normalized_status = status.strip().lower()
            conn.execute(
                """
                INSERT INTO vouchers (campaign_id, code, coupon_url, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(campaign_id, code) DO UPDATE SET
                    coupon_url = excluded.coupon_url,
                    status = CASE
                        WHEN vouchers.assigned_to IS NULL THEN excluded.status
                        ELSE vouchers.status
                    END
                """,
                (campaign_id, normalized_code, normalized_url, normalized_status, now_iso),
            )
            by_code[normalized_code] = normalized_status

    active_count = sum(1 for st in by_code.values() if st == "active")
    reserved_count = sum(1 for st in by_code.values() if st != "active")
    return active_count, reserved_count


def claim_next_available_voucher(
    conn: sqlite3.Connection,
    campaign_id: int,
    email: str,
    claimed_at: str,
) -> dict | None:
    """Atomically allocate the next unassigned active voucher for an attendee."""
    normalized_email = email.strip().lower()

    with atomic_transaction(conn):
        row = conn.execute(
            """
            SELECT id, campaign_id, code, coupon_url, status, assigned_to, assigned_at, created_at
            FROM vouchers
            WHERE campaign_id = ?
              AND status = 'active'
              AND assigned_to IS NULL
            ORDER BY id ASC
            LIMIT 1
            """,
            (campaign_id,),
        ).fetchone()
        if row is None:
            return None

        cursor = conn.execute(
            """
            UPDATE vouchers
            SET assigned_to = ?, assigned_at = ?
            WHERE id = ? AND assigned_to IS NULL
            """,
            (normalized_email, claimed_at, int(row["id"])),
        )
        if cursor.rowcount == 0:
            return None

        updated = conn.execute(
            """
            SELECT id, campaign_id, code, coupon_url, status, assigned_to, assigned_at, created_at
            FROM vouchers
            WHERE id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        return dict(updated) if updated is not None else None


def release_reserved_vouchers(
    conn: sqlite3.Connection,
    campaign_id: int,
    count: int,
) -> int:
    """Promote up to `count` unassigned reserved vouchers into the active pool."""
    if count <= 0:
        return 0

    with atomic_transaction(conn):
        cursor = conn.execute(
            """
            UPDATE vouchers
            SET status = 'active'
            WHERE id IN (
                SELECT id
                FROM vouchers
                WHERE campaign_id = ?
                  AND status = 'reserved'
                  AND assigned_to IS NULL
                ORDER BY id ASC
                LIMIT ?
            )
            """,
            (campaign_id, int(count)),
        )
        return int(cursor.rowcount)


def release_vouchers_for_email(
    conn: sqlite3.Connection,
    campaign_id: int,
    email: str,
) -> int:
    """Recycle any vouchers assigned to the given attendee back to the active pool."""
    normalized_email = email.strip().lower()
    cursor = conn.execute(
        """
        UPDATE vouchers
        SET assigned_to = NULL, assigned_at = NULL, status = 'active'
        WHERE campaign_id = ? AND lower(assigned_to) = ?
        """,
        (campaign_id, normalized_email),
    )
    commit_if_needed(conn)
    return int(cursor.rowcount)


def search_vouchers(
    conn: sqlite3.Connection,
    campaign_id: int,
    query: str = "",
    status: str = "",
    sort_by: str = "id",
) -> list[dict]:
    """Query vouchers in a campaign with optional text search, status filter, and sort."""
    sort_key = (sort_by or "id").strip().lower()
    order_column = _ALLOWED_SORT_COLUMNS.get(sort_key)
    if order_column is None:
        raise BadRequestError(
            f"Unsupported sort column: '{sort_by}'.",
            code="invalid_sort_by",
        )

    conditions = ["campaign_id = ?"]
    params: list[object] = [int(campaign_id)]

    if status:
        conditions.append("status = ?")
        params.append(status.strip().lower())
    if query:
        pattern = f"%{query}%"
        conditions.append(
            "(code LIKE ? OR coupon_url LIKE ? OR COALESCE(assigned_to, '') LIKE ?)"
        )
        params.extend([pattern, pattern, pattern])

    sql = (
        "SELECT id, campaign_id, code, coupon_url, status, assigned_to, assigned_at, created_at "
        f"FROM vouchers WHERE {' AND '.join(conditions)} "
        f"ORDER BY {order_column} ASC"
    )
    rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]
