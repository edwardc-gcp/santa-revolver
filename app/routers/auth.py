from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, status

from app.core.auth import get_current_user, get_db_conn
from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories import admin_repo
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UserProfile,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _build_user_profile(conn: sqlite3.Connection, row: dict) -> UserProfile:
    email = row["email"].strip().lower()
    settings = get_settings()
    is_screen_admin = (
        row["role"] == "admin"
        or admin_repo.is_admin_email(conn, email)
        or email in settings.admin_emails
    )
    return UserProfile(
        id=row["id"],
        email=email,
        display_name=row["display_name"],
        email_verified=bool(row["email_verified"]),
        role=row["role"],
        is_screen_admin=is_screen_admin,
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    req: RegisterRequest,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> AuthTokenResponse:
    email = req.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise BadRequestError("Please provide a valid email address.")

    if admin_repo.get_user_by_email(conn, email) is not None:
        raise ConflictError("An account with this email already exists.")

    display_name = req.display_name.strip() or email.split("@")[0]
    password_hash = hash_password(req.password)
    user_row = admin_repo.create_user(
        conn,
        email=email,
        password_hash=password_hash,
        display_name=display_name,
        role="attendee",
        email_verified=True,
    )
    profile = _build_user_profile(conn, user_row)
    token = create_access_token(
        user_id=profile.id,
        email=profile.email,
        role=profile.role,
        email_verified=profile.email_verified,
    )
    return AuthTokenResponse(access_token=token, token_type="bearer", user=profile)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    req: LoginRequest,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> AuthTokenResponse:
    email = req.email.strip().lower()
    user_row = admin_repo.get_user_by_email(conn, email)
    if user_row is None or not verify_password(req.password, user_row["password_hash"]):
        raise UnauthorizedError("Invalid email or password.")

    profile = _build_user_profile(conn, user_row)
    token = create_access_token(
        user_id=profile.id,
        email=profile.email,
        role=profile.role,
        email_verified=profile.email_verified,
    )
    return AuthTokenResponse(access_token=token, token_type="bearer", user=profile)


@router.get("/me", response_model=UserProfile)
def get_me(user: UserProfile = Depends(get_current_user)) -> UserProfile:
    return user
