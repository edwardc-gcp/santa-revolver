from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.core.exceptions import ConflictError, NotFoundError
from app.db.database import commit_if_needed

DEFAULT_SUBTITLE = (
    "Scan the live on-site QR code with your phone to claim your exclusive voucher."
)
DEFAULT_OFFICIAL_URL = "https://cloud.google.com"
DEFAULT_FOOTER_TEXT = (
    "© 2026 Santa Revolver | On-Site Dynamic Verification · One Claim Per Account"
)
DEFAULT_RECEIPT_TEMPLATE = (
    '<div class="receipt"><h3>Claim Confirmed</h3>'
    "<p>Campaign: {{ campaign_name }}</p>"
    "<p>Attendee: {{ email }}</p>"
    '<p>Redeem Link: <a href="{{ coupon_url }}">{{ coupon_url }}</a></p></div>'
)


def list_campaigns(conn: sqlite3.Connection) -> list[dict]:
    """Return all configured campaigns ordered by creation id."""
    rows = conn.execute(
        """
        SELECT id, slug, name, logo_emoji, subtitle, official_url, footer_text,
               allowed_email_domain, step_seconds, screen_timeout_minutes,
               low_stock_threshold_pct, receipt_template, status, created_at
        FROM campaigns
        ORDER BY id ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def get_campaign_by_slug(conn: sqlite3.Connection, slug: str) -> dict | None:
    """Look up a single campaign by its unique slug."""
    row = conn.execute(
        """
        SELECT id, slug, name, logo_emoji, subtitle, official_url, footer_text,
               allowed_email_domain, step_seconds, screen_timeout_minutes,
               low_stock_threshold_pct, receipt_template, status, created_at
        FROM campaigns
        WHERE slug = ?
        """,
        (slug.strip(),),
    ).fetchone()
    return dict(row) if row is not None else None


def get_campaign_by_id(conn: sqlite3.Connection, campaign_id: int) -> dict | None:
    """Look up a single campaign by primary key."""
    row = conn.execute(
        """
        SELECT id, slug, name, logo_emoji, subtitle, official_url, footer_text,
               allowed_email_domain, step_seconds, screen_timeout_minutes,
               low_stock_threshold_pct, receipt_template, status, created_at
        FROM campaigns
        WHERE id = ?
        """,
        (campaign_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def create_campaign(conn: sqlite3.Connection, data: dict) -> dict:
    """Create a new campaign record and return it."""
    now_iso = datetime.now(timezone.utc).isoformat()
    slug = str(data["slug"]).strip().lower()
    try:
        cursor = conn.execute(
            """
            INSERT INTO campaigns (
                slug,
                name,
                logo_emoji,
                subtitle,
                official_url,
                footer_text,
                allowed_email_domain,
                step_seconds,
                screen_timeout_minutes,
                low_stock_threshold_pct,
                receipt_template,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                data["name"],
                data.get("logo_emoji", "🎁"),
                data.get("subtitle", DEFAULT_SUBTITLE),
                data.get("official_url", DEFAULT_OFFICIAL_URL),
                data.get("footer_text", DEFAULT_FOOTER_TEXT),
                data.get("allowed_email_domain", "gmail.com"),
                int(data.get("step_seconds", 30)),
                int(data.get("screen_timeout_minutes", 15)),
                int(data.get("low_stock_threshold_pct", 10)),
                data.get("receipt_template", DEFAULT_RECEIPT_TEMPLATE),
                data.get("status", "active"),
                data.get("created_at", now_iso),
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(
            f"Campaign '{slug}' already exists.",
            code="campaign_exists",
        ) from exc

    commit_if_needed(conn)
    created = get_campaign_by_id(conn, int(cursor.lastrowid))
    if created is None:
        raise NotFoundError(f"Campaign '{slug}' could not be loaded after creation.")
    return created


def get_campaign_stats(conn: sqlite3.Connection, campaign_id: int) -> dict:
    """Compute live active, reserved, and attendee claim totals for a campaign."""
    campaign = get_campaign_by_id(conn, campaign_id)
    if campaign is None:
        raise NotFoundError(f"Campaign {campaign_id} was not found.", code="campaign_not_found")

    voucher_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_vouchers,
            COALESCE(SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END), 0) AS active_total,
            COALESCE(SUM(CASE WHEN status = 'active' AND assigned_to IS NOT NULL THEN 1 ELSE 0 END), 0) AS active_claimed,
            COALESCE(SUM(CASE WHEN status = 'active' AND assigned_to IS NULL THEN 1 ELSE 0 END), 0) AS active_available,
            COALESCE(SUM(CASE WHEN status = 'reserved' THEN 1 ELSE 0 END), 0) AS reserved_total,
            COALESCE(SUM(CASE WHEN status = 'reserved' AND assigned_to IS NOT NULL THEN 1 ELSE 0 END), 0) AS reserved_claimed,
            COALESCE(SUM(CASE WHEN status = 'reserved' AND assigned_to IS NULL THEN 1 ELSE 0 END), 0) AS reserved_available
        FROM vouchers
        WHERE campaign_id = ?
        """,
        (campaign_id,),
    ).fetchone()

    claims_row = conn.execute(
        "SELECT COUNT(*) AS total_claimed_attendees FROM claims WHERE campaign_id = ?",
        (campaign_id,),
    ).fetchone()

    return {
        "campaign_slug": campaign["slug"],
        "campaign_name": campaign["name"],
        "total_vouchers": int(voucher_row["total_vouchers"]),
        "active_total": int(voucher_row["active_total"]),
        "active_claimed": int(voucher_row["active_claimed"]),
        "active_available": int(voucher_row["active_available"]),
        "reserved_total": int(voucher_row["reserved_total"]),
        "reserved_claimed": int(voucher_row["reserved_claimed"]),
        "reserved_available": int(voucher_row["reserved_available"]),
        "total_claimed_attendees": int(claims_row["total_claimed_attendees"]),
    }
