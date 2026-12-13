from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from app.core.auth import get_db_conn, require_screen_admin
from app.core.config import get_settings
from app.schemas.auth import UserProfile
from app.schemas.claim import ScreenTokenResponse
from app.services import campaign_service, totp_service

router = APIRouter(prefix="/api/v1/screen", tags=["screen"])


@router.get("/{slug}/token", response_model=ScreenTokenResponse)
def get_screen_token(
    slug: str,
    user: UserProfile = Depends(require_screen_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ScreenTokenResponse:
    campaign = campaign_service.get_campaign_or_404(conn, slug)
    step_seconds = campaign.get("step_seconds") or get_settings().step_seconds
    return totp_service.get_current_screen_token(
        conn=conn,
        campaign_slug=campaign["slug"],
        admin_email=user.email,
        step_seconds=step_seconds,
    )
