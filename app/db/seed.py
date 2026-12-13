from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.core.security import hash_password
from app.db.database import atomic_transaction

DEMO_USERS: tuple[tuple[str, str, str, int, str], ...] = (
    ("organizer@gmail.com", "organizer-demo-pass", "Event Organizer", 1, "admin"),
    ("stage@gmail.com", "stage-demo-pass", "Stage Operator", 1, "screen_admin"),
    ("alice@gmail.com", "attendee-demo-pass", "Alice Chen", 1, "attendee"),
    ("bob@gmail.com", "attendee-demo-pass", "Bob Lin", 1, "attendee"),
    ("unverified@gmail.com", "attendee-demo-pass", "Pending User", 0, "attendee"),
)

DEMO_ADMINS: tuple[tuple[str, str], ...] = (
    ("organizer@gmail.com", "admin"),
    ("stage@gmail.com", "screen_admin"),
)

DEFAULT_CAMPAIGN_SLUG = "cloud-day-ai-pro"
DEFAULT_CAMPAIGN_NAME = "Google AI Pro Trial Redeem"
DEFAULT_WEBHOOK_NAME = "Ops Low-Stock Alert"
DEFAULT_WEBHOOK_URL = "https://example.invalid/hooks/santa-alerts"

_demo_password_hashes: dict[str, str] = {}


def _get_demo_password_hash(email: str, password: str) -> str:
    cached = _demo_password_hashes.get(email)
    if cached is None:
        cached = hash_password(password)
        _demo_password_hashes[email] = cached
    return cached


def seed_demo_data(conn: sqlite3.Connection) -> None:
    """Idempotently populate demo accounts, campaign, voucher pool, and webhook."""
    now_iso = datetime.now(timezone.utc).isoformat()

    with atomic_transaction(conn):
        for email, password, display_name, email_verified, role in DEMO_USERS:
            existing = conn.execute(
                "SELECT 1 FROM users WHERE lower(email) = ?",
                (email.lower(),),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO users
                        (email, password_hash, display_name, email_verified, role, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        email.lower(),
                        _get_demo_password_hash(email.lower(), password),
                        display_name,
                        email_verified,
                        role,
                        now_iso,
                    ),
                )

        for email, role in DEMO_ADMINS:
            conn.execute(
                """
                INSERT OR IGNORE INTO admins (email, role, added_at)
                VALUES (?, ?, ?)
                """,
                (email.lower(), role, now_iso),
            )

        conn.execute(
            """
            INSERT OR IGNORE INTO campaigns (
                slug,
                name,
                logo_emoji,
                allowed_email_domain,
                step_seconds,
                screen_timeout_minutes,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                DEFAULT_CAMPAIGN_SLUG,
                DEFAULT_CAMPAIGN_NAME,
                "🎁",
                "gmail.com",
                30,
                15,
                now_iso,
            ),
        )

        campaign_row = conn.execute(
            "SELECT id FROM campaigns WHERE slug = ?",
            (DEFAULT_CAMPAIGN_SLUG,),
        ).fetchone()
        if campaign_row is None:
            return
        campaign_id = int(campaign_row["id"])

        voucher_rows = [
            (
                campaign_id,
                f"VCH-{idx:04d}",
                f"https://one.google.com/redeem/demo-vch-{idx:04d}",
                "active" if idx <= 90 else "reserved",
                now_iso,
            )
            for idx in range(1, 111)
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO vouchers
                (campaign_id, code, coupon_url, status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            voucher_rows,
        )

        webhook_exists = conn.execute(
            "SELECT 1 FROM webhooks WHERE campaign_id = ? AND name = ?",
            (campaign_id, DEFAULT_WEBHOOK_NAME),
        ).fetchone()
        if webhook_exists is None:
            conn.execute(
                """
                INSERT INTO webhooks
                    (campaign_id, name, url, event_type, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    campaign_id,
                    DEFAULT_WEBHOOK_NAME,
                    DEFAULT_WEBHOOK_URL,
                    "low_stock",
                    0,
                    now_iso,
                ),
            )
