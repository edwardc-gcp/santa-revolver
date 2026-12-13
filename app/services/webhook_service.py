from __future__ import annotations

from datetime import datetime, timezone
import ipaddress
import socket
import sqlite3
from urllib.parse import urlparse

import httpx

from app.core.exceptions import BadRequestError, NotFoundError
from app.repositories import webhook_repo
from app.schemas.webhook import WebhookCreate, WebhookItem, WebhookTestResponse
from app.services import campaign_service

BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal")


def _ensure_public_ip(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> None:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    ):
        raise BadRequestError(
            "Webhook URL target resolves to a restricted network address."
        )


def validate_webhook_url(url: str, *, require_dns: bool = True) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise BadRequestError(
            "Webhook URL must use http or https with a valid hostname."
        )

    hostname = parsed.hostname.strip().lower().rstrip(".")
    if not hostname or hostname == "localhost" or hostname.endswith(BLOCKED_HOST_SUFFIXES):
        raise BadRequestError("Webhook hostname is not permitted.")

    try:
        parsed_port = parsed.port
    except ValueError as exc:
        raise BadRequestError("Webhook URL contains an invalid port.") from exc

    if parsed_port is not None and not (1 <= parsed_port <= 65535):
        raise BadRequestError("Webhook URL contains an invalid port.")

    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        _ensure_public_ip(literal_ip)
        return candidate

    port = parsed_port or (443 if parsed.scheme == "https" else 80)
    try:
        addrinfo = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        if require_dns:
            raise BadRequestError(
                f"Unable to resolve webhook hostname '{hostname}'."
            ) from exc
        return candidate

    if not addrinfo:
        if require_dns:
            raise BadRequestError(f"Unable to resolve webhook hostname '{hostname}'.")
        return candidate

    for entry in addrinfo:
        sockaddr = entry[4]
        raw_ip = str(sockaddr[0]).split("%")[0]
        try:
            resolved_ip = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise BadRequestError("Webhook hostname resolved to an invalid IP.") from exc
        _ensure_public_ip(resolved_ip)

    return candidate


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
    validated_url = validate_webhook_url(req.url, require_dns=True)
    campaign = campaign_service.get_campaign_or_404(conn, req.campaign_slug)
    row = webhook_repo.create_webhook(
        conn,
        campaign_id=campaign["id"],
        name=req.name,
        url=validated_url,
        event_type=req.event_type,
        enabled=req.enabled,
    )
    return _to_webhook_item(row)


def delete_webhook(conn: sqlite3.Connection, webhook_id: int) -> None:
    deleted = webhook_repo.delete_webhook(conn, webhook_id)
    if not deleted:
        raise NotFoundError(f"Webhook {webhook_id} not found.")


def send_test_webhook(url: str, message: str) -> WebhookTestResponse:
    validated_url = validate_webhook_url(url, require_dns=True)
    payload = {
        "event": "test",
        "service": "santa-revolver",
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with httpx.Client(timeout=5.0, follow_redirects=False) as client:
            response = client.post(validated_url, json=payload)
        return WebhookTestResponse(
            url=validated_url,
            status_code=response.status_code,
            ok=200 <= response.status_code < 300,
            response_preview=(response.text or "")[:300],
        )
    except httpx.HTTPError as exc:
        return WebhookTestResponse(
            url=validated_url,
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

    with httpx.Client(timeout=5.0, follow_redirects=False) as client:
        for wh in targets:
            try:
                validated_url = validate_webhook_url(wh["url"], require_dns=True)
                response = client.post(validated_url, json=payload)
                webhook_repo.record_delivery(
                    conn,
                    webhook_id=wh["id"],
                    status_code=response.status_code,
                    response_body=(response.text or "")[:500],
                )
            except (BadRequestError, httpx.HTTPError) as exc:
                webhook_repo.record_delivery(
                    conn,
                    webhook_id=wh["id"],
                    status_code=None,
                    response_body=str(exc)[:500],
                )
