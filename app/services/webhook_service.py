from __future__ import annotations

from datetime import datetime, timezone
import sqlite3

import httpx

from app.core.exceptions import NotFoundError
from app.repositories import webhook_repo
from app.schemas.webhook import WebhookCreate, WebhookItem, WebhookTestResponse
from app.services import campaign_service


def _to_webhook_item(row: dict) -> WebhookItem:
    return WebhookItem(
        id=row["id"],
        campaign_id=row["campaign_id"],
        name=row["name"],
        url=row["url"],
        event_type=row["event_type"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
    )


def list_webhooks(conn: sqlite3.Connection, campaign_slug: str) -> list[WebhookItem]:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    rows = webhook_repo.list_webhooks(conn, campaign["id"])
    return [_to_webhook_item(row) for row in rows]


def create_webhook(conn: sqlite3.Connection, req: WebhookCreate) -> WebhookItem:
    campaign = campaign_service.get_campaign_or_404(conn, req.campaign_slug)
    row = webhook_repo.create_webhook(
        conn,
        campaign_id=campaign["id"],
        name=req.name,
        url=req.url,
        event_type=req.event_type,
        enabled=req.enabled,
    )
    return _to_webhook_item(row)


def delete_webhook(conn: sqlite3.Connection, webhook_id: int) -> None:
    deleted = webhook_repo.delete_webhook(conn, webhook_id)
    if not deleted:
        raise NotFoundError(f"Webhook {webhook_id} not found.")


def send_test_webhook(url: str, message: str) -> WebhookTestResponse:
    payload = {
        "event": "test",
        "service": "santa-revolver",
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.post(url, json=payload)
        return WebhookTestResponse(
            url=url,
            status_code=response.status_code,
            ok=200 <= response.status_code < 300,
            response_preview=(response.text or "")[:300],
        )
    except httpx.HTTPError as exc:
        return WebhookTestResponse(
            url=url,
            status_code=None,
            ok=False,
            response_preview=str(exc)[:300],
        )


def notify_low_stock(
    conn: sqlite3.Connection, campaign: dict, stats: dict
) -> None:
    webhooks = webhook_repo.list_webhooks(conn, campaign["id"])
    targets = [
        wh
        for wh in webhooks
        if wh.get("enabled") and wh.get("event_type") == "low_stock"
    ]
    if not targets:
        return

    payload = {
        "event": "low_stock",
        "campaign_slug": campaign["slug"],
        "campaign_name": campaign["name"],
        "active_available": stats.get("active_available", 0),
        "active_total": stats.get("active_total", 0),
        "reserved_available": stats.get("reserved_available", 0),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    with httpx.Client(timeout=5.0) as client:
        for wh in targets:
            try:
                response = client.post(wh["url"], json=payload)
                webhook_repo.record_delivery(
                    conn,
                    webhook_id=wh["id"],
                    status_code=response.status_code,
                    response_body=(response.text or "")[:500],
                )
            except httpx.HTTPError as exc:
                webhook_repo.record_delivery(
                    conn,
                    webhook_id=wh["id"],
                    status_code=None,
                    response_body=str(exc)[:500],
                )
