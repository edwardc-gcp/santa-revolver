from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.db.database import commit_if_needed


def _row_to_webhook(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["enabled"] = bool(data["enabled"])
    return data


def list_webhooks(conn: sqlite3.Connection, campaign_id: int) -> list[dict]:
    """List all webhooks configured for a campaign."""
    rows = conn.execute(
        """
        SELECT id, campaign_id, name, url, event_type, enabled, created_at
        FROM webhooks
        WHERE campaign_id = ?
        ORDER BY id ASC
        """,
        (campaign_id,),
    ).fetchall()
    return [_row_to_webhook(row) for row in rows]


def create_webhook(
    conn: sqlite3.Connection,
    campaign_id: int,
    name: str,
    url: str,
    event_type: str,
    enabled: bool,
) -> dict:
    """Create a webhook configuration for a campaign and return it."""
    now_iso = datetime.now(timezone.utc).isoformat()
    cursor = conn.execute(
        """
        INSERT INTO webhooks (campaign_id, name, url, event_type, enabled, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (campaign_id, name, url, event_type, 1 if enabled else 0, now_iso),
    )
    commit_if_needed(conn)
    row = conn.execute(
        """
        SELECT id, campaign_id, name, url, event_type, enabled, created_at
        FROM webhooks
        WHERE id = ?
        """,
        (int(cursor.lastrowid),),
    ).fetchone()
    assert row is not None
    return _row_to_webhook(row)


def delete_webhook(conn: sqlite3.Connection, webhook_id: int) -> bool:
    """Delete a webhook by id and return whether a row was removed."""
    cursor = conn.execute("DELETE FROM webhooks WHERE id = ?", (webhook_id,))
    commit_if_needed(conn)
    return cursor.rowcount > 0


def record_delivery(
    conn: sqlite3.Connection,
    webhook_id: int,
    status_code: int | None,
    response_body: str,
) -> None:
    """Record a webhook delivery attempt and response snippet."""
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO webhook_deliveries
            (webhook_id, status_code, response_body, delivered_at)
        VALUES (?, ?, ?, ?)
        """,
        (webhook_id, status_code, (response_body or "")[:4000], now_iso),
    )
    commit_if_needed(conn)
