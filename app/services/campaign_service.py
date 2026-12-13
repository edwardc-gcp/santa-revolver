from __future__ import annotations

import sqlite3

from app.core.exceptions import ConflictError, NotFoundError
from app.db.database import atomic_transaction
from app.repositories import campaign_repo, voucher_repo
from app.schemas.campaign import (
    CampaignCreate,
    CampaignPublic,
    CampaignStats,
    ReleasePoolResponse,
)


def list_campaigns(conn: sqlite3.Connection) -> list[CampaignPublic]:
    rows = campaign_repo.list_campaigns(conn)
    return [CampaignPublic.model_validate(row) for row in rows]


def get_campaign_or_404(conn: sqlite3.Connection, slug: str) -> dict:
    campaign = campaign_repo.get_campaign_by_slug(conn, slug)
    if campaign is None:
        raise NotFoundError(f"Campaign '{slug}' not found.")
    return campaign


def get_campaign_public(conn: sqlite3.Connection, slug: str) -> CampaignPublic:
    campaign = get_campaign_or_404(conn, slug)
    return CampaignPublic.model_validate(campaign)


def create_campaign(
    conn: sqlite3.Connection, payload: CampaignCreate
) -> CampaignPublic:
    existing = campaign_repo.get_campaign_by_slug(conn, payload.slug)
    if existing is not None:
        raise ConflictError(f"Campaign '{payload.slug}' already exists.")

    created = campaign_repo.create_campaign(conn, payload.model_dump())
    return CampaignPublic.model_validate(created)


def get_stats(conn: sqlite3.Connection, slug: str) -> CampaignStats:
    campaign = get_campaign_or_404(conn, slug)
    stats = campaign_repo.get_campaign_stats(conn, campaign["id"])
    return CampaignStats(
        campaign_slug=stats.get("campaign_slug", campaign["slug"]),
        campaign_name=stats.get("campaign_name", campaign["name"]),
        total_vouchers=stats.get("total_vouchers", 0),
        active_total=stats.get("active_total", 0),
        active_claimed=stats.get("active_claimed", 0),
        active_available=stats.get("active_available", 0),
        reserved_total=stats.get("reserved_total", 0),
        reserved_claimed=stats.get("reserved_claimed", 0),
        reserved_available=stats.get("reserved_available", 0),
        total_claimed_attendees=stats.get("total_claimed_attendees", 0),
    )


def release_reserved_pool(
    conn: sqlite3.Connection, slug: str, count: int
) -> ReleasePoolResponse:
    campaign = get_campaign_or_404(conn, slug)
    with atomic_transaction(conn):
        released = voucher_repo.release_reserved_vouchers(conn, campaign["id"], count)

    stats = campaign_repo.get_campaign_stats(conn, campaign["id"])
    return ReleasePoolResponse(
        campaign_slug=campaign["slug"],
        requested=count,
        released=released,
        active_available=stats.get("active_available", 0),
        reserved_available=stats.get("reserved_available", 0),
    )
