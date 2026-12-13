from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import math
import secrets
import sqlite3
import time

from app.core.config import get_settings
from app.db.database import atomic_transaction
from app.repositories import admin_repo
from app.schemas.claim import ScreenTokenResponse

TOTP_SECRET_KEY = "totp_base_secret"


def get_base_totp_secret(conn: sqlite3.Connection | None = None) -> str:
    settings = get_settings()
    if settings.totp_secret:
        return settings.totp_secret

    if conn is None:
        raise RuntimeError(
            "TOTP_SECRET environment variable or database connection is required."
        )

    stored = admin_repo.get_internal_secret(conn, TOTP_SECRET_KEY)
    if stored:
        return stored

    with atomic_transaction(conn):
        stored = admin_repo.get_internal_secret(conn, TOTP_SECRET_KEY)
        if stored:
            return stored
        generated = secrets.token_hex(32)
        admin_repo.set_internal_secret(conn, TOTP_SECRET_KEY, generated)
        return generated


def get_hourly_window(timestamp_sec: float) -> str:
    dt = datetime.fromtimestamp(timestamp_sec, tz=timezone.utc)
    return dt.strftime("%Y%m%d-%H")


def get_hourly_secret(base_secret: str, timestamp_sec: float) -> str:
    return f"{base_secret}_{get_hourly_window(timestamp_sec)}"


def get_tokens_for_step(
    base_secret: str, step: int, step_seconds: int = 30
) -> tuple[str, str]:
    step_ts = step * step_seconds
    hourly_secret = get_hourly_secret(base_secret, step_ts)
    digest = hmac.new(
        hourly_secret.encode("utf-8"),
        str(step).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    token = digest[:16]
    passcode = f"{int(digest[:8], 16) % 1_000_000:06d}"
    return token, passcode


def verify_totp(
    conn: sqlite3.Connection | None,
    input_token: str | None,
    input_passcode: str | None,
    step_seconds: int = 30,
    now_ts: float | None = None,
) -> bool:
    normalized_token = input_token.strip().lower() if input_token else ""
    normalized_passcode = (
        input_passcode.strip().replace(" ", "") if input_passcode else ""
    )
    if not normalized_token and not normalized_passcode:
        return False

    base_secret = get_base_totp_secret(conn)
    ts = time.time() if now_ts is None else now_ts
    current_step = int(ts // step_seconds)

    for step in (current_step, current_step - 1, current_step + 1):
        token, passcode = get_tokens_for_step(base_secret, step, step_seconds)
        if normalized_token and hmac.compare_digest(normalized_token, token.lower()):
            return True
        if normalized_passcode and hmac.compare_digest(normalized_passcode, passcode):
            return True

    return False


def get_current_screen_token(
    conn: sqlite3.Connection | None,
    campaign_slug: str,
    admin_email: str,
    step_seconds: int = 30,
    now_ts: float | None = None,
) -> ScreenTokenResponse:
    base_secret = get_base_totp_secret(conn)
    ts = time.time() if now_ts is None else now_ts
    step = int(ts // step_seconds)
    elapsed = ts - (step * step_seconds)
    remaining_seconds = max(1, min(step_seconds, math.ceil(step_seconds - elapsed)))
    token, passcode = get_tokens_for_step(base_secret, step, step_seconds)
    hourly_window = get_hourly_window(step * step_seconds)

    return ScreenTokenResponse(
        campaign_slug=campaign_slug,
        token=token,
        passcode=passcode,
        remaining_seconds=remaining_seconds,
        step_seconds=step_seconds,
        hourly_window_utc=hourly_window,
        admin_email=admin_email,
    )
