from __future__ import annotations

import sqlite3
from collections.abc import Iterator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.database import get_connection
from app.repositories.admin_repo import get_user_by_id, is_admin_email
from app.schemas.auth import UserProfile

_bearer_scheme = HTTPBearer(auto_error=False)


def get_db_conn() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency yielding a managed SQLite connection."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _hydrate_user_profile(conn: sqlite3.Connection, user: dict) -> UserProfile:
    settings = get_settings()
    normalized_email = user["email"].strip().lower()
    is_screen_admin = (
        user["role"] == "admin"
        or is_admin_email(conn, normalized_email)
        or normalized_email in settings.admin_emails
    )
    return UserProfile(
        id=int(user["id"]),
        email=user["email"],
        display_name=user["display_name"],
        email_verified=bool(user["email_verified"]),
        role=user["role"],
        is_screen_admin=is_screen_admin,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> UserProfile:
    """Resolve and return the authenticated user from the Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing bearer token.", code="missing_token")

    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if sub is None:
        raise UnauthorizedError("Token subject is missing.", code="invalid_token")

    try:
        user_id = int(sub)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token subject.", code="invalid_token") from exc

    user = get_user_by_id(conn, user_id)
    if user is None:
        raise UnauthorizedError("Authenticated user no longer exists.", code="user_not_found")

    return _hydrate_user_profile(conn, user)


def require_verified_user(user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Ensure the authenticated user has verified their email address."""
    if not user.email_verified:
        raise ForbiddenError(
            "Email address must be verified.",
            code="email_not_verified",
        )
    return user


def require_admin(user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Ensure the authenticated user has a verified email and admin privileges."""
    if not user.email_verified:
        raise ForbiddenError(
            "Email address must be verified.",
            code="email_not_verified",
        )
    if user.role != "admin":
        raise ForbiddenError("Administrator privileges required.", code="admin_required")
    return user


def require_screen_admin(user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Ensure the authenticated user has a verified email and stage screen privileges."""
    if not user.email_verified:
        raise ForbiddenError(
            "Email address must be verified.",
            code="email_not_verified",
        )
    if not user.is_screen_admin:
        raise ForbiddenError("Screen operator privileges required.", code="screen_admin_required")
    return user
