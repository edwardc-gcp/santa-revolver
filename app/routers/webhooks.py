from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import get_db_conn, require_admin
from app.core.config import get_settings
from app.schemas.auth import UserProfile
from app.schemas.webhook import (
    WebhookCreate,
    WebhookItem,
    WebhookTestRequest,
    WebhookTestResponse,
)
from app.services import webhook_service

router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])


@router.get("", response_model=list[WebhookItem])
def list_webhooks(
    campaign_slug: str | None = Query(default=None),
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> list[WebhookItem]:
    slug = campaign_slug or get_settings().default_campaign_slug
    return webhook_service.list_webhooks(conn, slug)


@router.post(
    "",
    response_model=WebhookItem,
    status_code=status.HTTP_201_CREATED,
)
def create_webhook(
    req: WebhookCreate,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> WebhookItem:
    return webhook_service.create_webhook(conn, req)


@router.post("/test", response_model=WebhookTestResponse)
def test_webhook(
    req: WebhookTestRequest,
    _: UserProfile = Depends(require_admin),
) -> WebhookTestResponse:
    return webhook_service.send_test_webhook(req.url, req.message)


@router.delete("/{webhook_id}")
def delete_webhook(
    webhook_id: int,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> dict[str, bool]:
    webhook_service.delete_webhook(conn, webhook_id)
    return {"deleted": True}
