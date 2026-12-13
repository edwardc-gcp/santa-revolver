from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user, get_db_conn, require_verified_user
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.schemas.auth import UserProfile
from app.schemas.claim import ClaimDetail, ClaimRequest, ClaimResponse
from app.services import claim_service

router = APIRouter(prefix="/api/v1/claims", tags=["claims"])


@router.post("", response_model=ClaimResponse)
def create_claim(
    req: ClaimRequest,
    user: UserProfile = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ClaimResponse:
    return claim_service.claim_voucher(conn, user, req)


@router.get("/me", response_model=ClaimDetail | None)
def get_my_claim(
    campaign_slug: str | None = Query(default=None),
    user: UserProfile = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ClaimDetail | None:
    slug = campaign_slug or get_settings().default_campaign_slug
    return claim_service.get_my_claim(conn, user, slug)


@router.get("/{claim_id}", response_model=ClaimDetail)
def get_claim(
    claim_id: int,
    user: UserProfile = Depends(require_verified_user),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ClaimDetail:
    claim = claim_service.get_claim_by_id(conn, claim_id)
    if claim.email.lower() != user.email.lower() and user.role != "admin":
        raise ForbiddenError("You do not have permission to view this claim.")
    return claim
