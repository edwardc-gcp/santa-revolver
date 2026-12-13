from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, status

from app.core.auth import (
    get_current_user,
    get_db_conn,
    require_admin,
    require_screen_admin,
)
from app.schemas.auth import UserProfile
from app.schemas.campaign import (
    CampaignCreate,
    CampaignPublic,
    CampaignStats,
    ReleasePoolRequest,
    ReleasePoolResponse,
)
from app.services import campaign_service

router = APIRouter(prefix="/api/v1/campaigns", tags=["campaigns"])


@router.get("", response_model=list[CampaignPublic])
def list_campaigns(
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> list[CampaignPublic]:
    return campaign_service.list_campaigns(conn)


@router.get("/{slug}", response_model=CampaignPublic)
def get_campaign(
    slug: str,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> CampaignPublic:
    return campaign_service.get_campaign_public(conn, slug)


@router.post(
    "",
    response_model=CampaignPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_campaign(
    req: CampaignCreate,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> CampaignPublic:
    return campaign_service.create_campaign(conn, req)


@router.get("/{slug}/stats", response_model=CampaignStats)
def get_campaign_stats(
    slug: str,
    _: UserProfile = Depends(require_screen_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> CampaignStats:
    return campaign_service.get_stats(conn, slug)


@router.post("/{slug}/release", response_model=ReleasePoolResponse)
def release_reserved_pool(
    slug: str,
    req: ReleasePoolRequest,
    _: UserProfile = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ReleasePoolResponse:
    return campaign_service.release_reserved_pool(conn, slug, req.count)
