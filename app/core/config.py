from __future__ import annotations

import os
from dataclasses import dataclass, field


def _parse_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in {"false", "0"}


def _parse_email_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip().lower() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    db_path: str = "data/santa_revolver.db"
    export_dir: str = "data/exports"
    jwt_secret: str = "santa-revolver-dev-jwt-key-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    totp_secret: str = ""
    step_seconds: int = 30
    admin_emails: list[str] = field(default_factory=list)
    auto_seed: bool = True
    default_campaign_slug: str = "cloud-day-ai-pro"


def get_settings() -> Settings:
    """Load runtime settings dynamically from the current environment."""
    return Settings(
        db_path=os.getenv("SANTA_DB_PATH", "data/santa_revolver.db"),
        export_dir=os.getenv("SANTA_EXPORT_DIR", "data/exports"),
        jwt_secret=os.getenv("SANTA_JWT_SECRET", "santa-revolver-dev-jwt-key-2026"),
        jwt_algorithm=os.getenv("SANTA_JWT_ALGORITHM", "HS256"),
        jwt_expire_minutes=int(os.getenv("SANTA_JWT_EXPIRE_MINUTES", "480")),
        totp_secret=os.getenv("TOTP_SECRET", ""),
        step_seconds=int(os.getenv("SANTA_STEP_SECONDS", "30")),
        admin_emails=_parse_email_list(os.getenv("ADMIN_EMAILS", "")),
        auto_seed=_parse_bool(os.getenv("SANTA_AUTO_SEED"), default=True),
        default_campaign_slug=os.getenv("SANTA_DEFAULT_CAMPAIGN", "cloud-day-ai-pro"),
    )
