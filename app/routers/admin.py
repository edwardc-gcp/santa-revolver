from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import get_db_conn, require_admin
from app.core.config import get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.repositories import admin_repo, claim_repo, voucher_repo
from app.schemas.admin import (
    AdminAddRequest,
    AdminEntry,
    ResetAttendeeRequest,
    ResetAttendeeResponse,
    VoucherImportRequest,
    VoucherImportResponse,
    VoucherItem,
)
from app.schemas.auth import UserProfile
from app.schemas.claim import ClaimDetail
from app.services import campaign_service, claim_service, import_export_service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/vouchers", response_model=list[VoucherItem])
def list_vouchers(
    campaign_slug: str | None = Query(default=None),
    q: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    sort_by: str = Query(default="id"),
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> list[VoucherItem]:
    slug = campaign_slug or get_settings().default_campaign_slug
    campaign = campaign_service.get_campaign_or_404(conn, slug)
    rows = voucher_repo.search_vouchers(
        conn,
        campaign["id"],
        query=q,
        status=status_filter,
        sort_by=sort_by,
    )
    return [VoucherItem.model_validate(row) for row in rows]


@router.post("/vouchers/import", response_model=VoucherImportResponse)
def import_vouchers(
    req: VoucherImportRequest,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> VoucherImportResponse:
    return import_export_service.import_vouchers(
        conn,
        campaign_slug=req.campaign_slug,
        urls=req.urls,
        active_limit=req.active_limit,
    )


@router.get("/claims", response_model=list[ClaimDetail])
def list_claims(
    campaign_slug: str | None = Query(default=None),
    email: str = Query(default=""),
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> list[ClaimDetail]:
    slug = campaign_slug or get_settings().default_campaign_slug
    campaign = campaign_service.get_campaign_or_404(conn, slug)
    rows = claim_repo.search_claims(conn, campaign["id"], email_filter=email)
    return [
        ClaimDetail(
            id=row["id"],
            campaign_slug=row.get("campaign_slug") or row.get("slug") or campaign["slug"],
            voucher_id=row["voucher_id"],
            email=row["email"],
            coupon_url=row["coupon_url"],
            claimed_at=row["claimed_at"],
        )
        for row in rows
    ]


@router.post("/reset", response_model=ResetAttendeeResponse)
def reset_attendee(
    req: ResetAttendeeRequest,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ResetAttendeeResponse:
    return claim_service.reset_attendee_claim(conn, req.campaign_slug, req.email)


@router.get("/users", response_model=list[AdminEntry])
def list_admin_users(
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> list[AdminEntry]:
    rows = admin_repo.list_admins(conn)
    return [AdminEntry.model_validate(row) for row in rows]


@router.post(
    "/users",
    response_model=AdminEntry,
    status_code=status.HTTP_201_CREATED,
)
def add_admin_user(
    req: AdminAddRequest,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> AdminEntry:
    email = req.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise BadRequestError("Please provide a valid email address.")
    row = admin_repo.add_admin(conn, email, role=req.role)
    return AdminEntry.model_validate(row)


@router.delete("/users/{email}")
def remove_admin_user(
    email: str,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> dict[str, object]:
    target_email = email.strip().lower()
    deleted = admin_repo.remove_admin(conn, target_email)
    if not deleted:
        raise NotFoundError(f"Admin '{target_email}' not found.")
    return {"deleted": True, "email": target_email}
