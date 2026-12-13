from __future__ import annotations

from datetime import datetime, timezone
import sqlite3

from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    PoolExhaustedError,
)
from app.db.database import atomic_transaction
from app.repositories import campaign_repo, claim_repo, voucher_repo
from app.schemas.admin import ResetAttendeeResponse
from app.schemas.auth import UserProfile
from app.schemas.claim import ClaimDetail, ClaimRequest, ClaimResponse
from app.services import campaign_service, totp_service, webhook_service


def _to_claim_detail(row: dict, fallback_slug: str = "") -> ClaimDetail:
    return ClaimDetail(
        id=row["id"],
        campaign_slug=row.get("campaign_slug") or row.get("slug") or fallback_slug,
        voucher_id=row["voucher_id"],
        email=row["email"],
        coupon_url=row["coupon_url"],
        claimed_at=row["claimed_at"],
    )


def claim_voucher(
    conn: sqlite3.Connection, user: UserProfile, req: ClaimRequest
) -> ClaimResponse:
    if not user.email_verified:
        raise ForbiddenError(
            "Email address must be verified before claiming a voucher.",
            code="email_unverified",
        )

    campaign = campaign_service.get_campaign_or_404(conn, req.campaign_slug)
    if campaign.get("status") != "active":
        raise BadRequestError(f"Campaign '{campaign['slug']}' is not currently active.")

    email = user.email.strip().lower()
    allowed_domain = (
        (campaign.get("allowed_email_domain") or "").strip().lower().lstrip("@")
    )
    if allowed_domain and not email.endswith(f"@{allowed_domain}"):
        raise ForbiddenError(
            f"This campaign requires an @{allowed_domain} email account."
        )

    existing = claim_repo.get_claim_by_campaign_and_email(conn, campaign["id"], email)
    if existing is not None:
        return ClaimResponse(
            claim_id=existing["id"],
            campaign_slug=campaign["slug"],
            email=existing["email"],
            coupon_url=existing["coupon_url"],
            already_redeemed=True,
            claimed_at=existing["claimed_at"],
        )

    if not (req.token and req.token.strip()) and not (
        req.passcode and req.passcode.strip()
    ):
        raise BadRequestError(
            "Missing on-site verification token or 6-digit passcode."
        )

    step_seconds = campaign.get("step_seconds") or get_settings().step_seconds
    if not totp_service.verify_totp(
        conn, req.token, req.passcode, step_seconds=step_seconds
    ):
        raise BadRequestError(
            "Verification code is invalid or expired. Please scan the live screen QR code again."
        )

    already_redeemed = False
    with atomic_transaction(conn):
        existing_in_tx = claim_repo.get_claim_by_campaign_and_email(
            conn, campaign["id"], email
        )
        if existing_in_tx is not None:
            claim = existing_in_tx
            already_redeemed = True
        else:
            claimed_at = datetime.now(timezone.utc).isoformat()
            voucher = voucher_repo.claim_next_available_voucher(
                conn, campaign["id"], email, claimed_at
            )
            if voucher is None:
                raise PoolExhaustedError(
                    "All currently available vouchers have been claimed."
                )
            claim = claim_repo.create_claim(
                conn,
                campaign_id=campaign["id"],
                voucher_id=voucher["id"],
                email=email,
                coupon_url=voucher["coupon_url"],
                claimed_at=claimed_at,
            )

    if not already_redeemed:
        stats = campaign_repo.get_campaign_stats(conn, campaign["id"])
        active_total = stats.get("active_total", 0)
        active_available = stats.get("active_available", 0)
        threshold_pct = campaign.get("low_stock_threshold_pct", 10)
        if active_total > 0 and (active_available * 100 / active_total) <= threshold_pct:
            webhook_service.notify_low_stock(conn, campaign, stats)

    return ClaimResponse(
        claim_id=claim["id"],
        campaign_slug=campaign["slug"],
        email=claim["email"],
        coupon_url=claim["coupon_url"],
        already_redeemed=already_redeemed,
        claimed_at=claim["claimed_at"],
    )


def get_my_claim(
    conn: sqlite3.Connection, user: UserProfile, campaign_slug: str
) -> ClaimDetail | None:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    email = user.email.strip().lower()
    row = claim_repo.get_claim_by_campaign_and_email(conn, campaign["id"], email)
    if row is None:
        return None
    return _to_claim_detail(row, campaign["slug"])


def get_claim_by_id(conn: sqlite3.Connection, claim_id: int) -> ClaimDetail:
    row = claim_repo.get_claim_by_id(conn, claim_id)
    if row is None:
        raise NotFoundError(f"Claim {claim_id} not found.")
    return _to_claim_detail(row)


def reset_attendee_claim(
    conn: sqlite3.Connection, campaign_slug: str, email: str
) -> ResetAttendeeResponse:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    target_email = email.strip().lower()
    with atomic_transaction(conn):
        released = voucher_repo.release_vouchers_for_email(
            conn, campaign["id"], target_email
        )
        claim_repo.delete_claim_by_campaign_and_email(
            conn, campaign["id"], target_email
        )

    return ResetAttendeeResponse(
        campaign_slug=campaign["slug"],
        email=target_email,
        released_vouchers=released,
    )
