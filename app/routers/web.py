from __future__ import annotations

from pathlib import Path
import sqlite3

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.auth import get_db_conn
from app.core.config import get_settings
from app.repositories import campaign_repo

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["web"], include_in_schema=False)


def _fallback_campaign(slug: str) -> dict:
    return {
        "id": 0,
        "slug": slug,
        "name": "Santa Revolver",
        "logo_emoji": "🎁",
        "subtitle": "Scan the live on-site QR code with your phone to claim your exclusive voucher.",
        "official_url": "https://cloud.google.com",
        "footer_text": "© 2026 Santa Revolver | On-Site Dynamic Verification · One Claim Per Account",
        "allowed_email_domain": "gmail.com",
        "step_seconds": 30,
        "screen_timeout_minutes": 15,
        "low_stock_threshold_pct": 10,
        "receipt_template": "",
        "status": "active",
    }


def _resolve_campaign(conn: sqlite3.Connection, slug: str | None) -> tuple[str, dict]:
    resolved_slug = slug or get_settings().default_campaign_slug
    campaign = campaign_repo.get_campaign_by_slug(conn, resolved_slug)
    if campaign is None and slug is None:
        all_campaigns = campaign_repo.list_campaigns(conn)
        if all_campaigns:
            campaign = all_campaigns[0]
            resolved_slug = campaign["slug"]
    if campaign is None:
        campaign = _fallback_campaign(resolved_slug)
    return resolved_slug, campaign


@router.get("/", response_class=HTMLResponse)
def index_page(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> HTMLResponse:
    slug, campaign = _resolve_campaign(conn, None)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"campaign_slug": slug, "campaign": campaign},
    )


@router.get("/c/{slug}", response_class=HTMLResponse)
def campaign_page(
    slug: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> HTMLResponse:
    resolved_slug, campaign = _resolve_campaign(conn, slug)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"campaign_slug": resolved_slug, "campaign": campaign},
    )


@router.get("/screen", response_class=HTMLResponse)
def screen_default_page(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> HTMLResponse:
    slug, campaign = _resolve_campaign(conn, None)
    return templates.TemplateResponse(
        request=request,
        name="screen.html",
        context={"campaign_slug": slug, "campaign": campaign},
    )


@router.get("/screen/{slug}", response_class=HTMLResponse)
def screen_campaign_page(
    slug: str,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> HTMLResponse:
    resolved_slug, campaign = _resolve_campaign(conn, slug)
    return templates.TemplateResponse(
        request=request,
        name="screen.html",
        context={"campaign_slug": resolved_slug, "campaign": campaign},
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_page(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> HTMLResponse:
    slug, campaign = _resolve_campaign(conn, None)
    campaigns = campaign_repo.list_campaigns(conn)
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "campaign_slug": slug,
            "campaign": campaign,
            "campaigns": campaigns,
        },
    )
