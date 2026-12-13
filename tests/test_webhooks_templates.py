from __future__ import annotations

import socket

from fastapi.testclient import TestClient
import httpx
import pytest


def _mock_public_dns(monkeypatch: pytest.MonkeyPatch, hostname: str) -> None:
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == hostname:
            return [
                (
                    socket.AF_INET,
                    socket.SOCK_STREAM,
                    6,
                    "",
                    ("93.184.216.34", int(port or 443)),
                )
            ]
        return real_getaddrinfo(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


def test_webhook_create_list_and_delete(
    client: TestClient,
    organizer_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_public_dns(monkeypatch, "hooks.example.com")
    created = client.post(
        "/api/v1/webhooks",
        headers=organizer_headers,
        json={
            "campaign_slug": "cloud-day-ai-pro",
            "name": "Stage Slack Alert",
            "url": "https://hooks.example.com/services/stage-alert",
            "event_type": "low_stock",
            "enabled": True,
        },
    )
    assert created.status_code == 201
    hook = created.json()
    assert hook["name"] == "Stage Slack Alert"
    assert hook["enabled"] is True

    listed = client.get(
        "/api/v1/webhooks",
        params={"campaign_slug": "cloud-day-ai-pro"},
        headers=organizer_headers,
    )
    assert listed.status_code == 200
    ids = [item["id"] for item in listed.json()]
    assert hook["id"] in ids

    deleted = client.delete(
        f"/api/v1/webhooks/{hook['id']}",
        headers=organizer_headers,
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    listed_after = client.get(
        "/api/v1/webhooks",
        params={"campaign_slug": "cloud-day-ai-pro"},
        headers=organizer_headers,
    )
    assert hook["id"] not in [item["id"] for item in listed_after.json()]


def test_webhook_test_endpoint_with_mocked_http(
    client: TestClient,
    organizer_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_public_dns(monkeypatch, "hooks.example.com")
    recorded_calls: list[dict] = []
    real_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if isinstance(self, TestClient):
            return real_post(self, url, *args, **kwargs)
        recorded_calls.append({"url": str(url), "json": kwargs.get("json")})
        return httpx.Response(
            200,
            text='{"received": true}',
            request=httpx.Request("POST", str(url)),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    resp = client.post(
        "/api/v1/webhooks/test",
        headers=organizer_headers,
        json={
            "url": "https://hooks.example.com/test",
            "message": "Stage check ping",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["status_code"] == 200
    assert body["url"] == "https://hooks.example.com/test"
    assert "received" in body["response_preview"]
    assert len(recorded_calls) == 1
    assert recorded_calls[0]["json"]["event"] == "test"
    assert recorded_calls[0]["json"]["message"] == "Stage check ping"


def test_webhook_test_handles_network_error_cleanly(
    client: TestClient,
    organizer_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_public_dns(monkeypatch, "hooks.example.com")
    real_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if isinstance(self, TestClient):
            return real_post(self, url, *args, **kwargs)
        raise httpx.ConnectError("simulated connection refused")

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    resp = client.post(
        "/api/v1/webhooks/test",
        headers=organizer_headers,
        json={
            "url": "https://hooks.example.com/unreachable",
            "message": "Ping",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["status_code"] is None
    assert "simulated connection refused" in body["response_preview"]


def test_low_stock_webhook_triggered_on_claim(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_public_dns(monkeypatch, "hooks.example.com")
    deliveries: list[dict] = []
    real_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if isinstance(self, TestClient):
            return real_post(self, url, *args, **kwargs)
        deliveries.append({"url": str(url), "json": kwargs.get("json")})
        return httpx.Response(
            200,
            text="ok",
            request=httpx.Request("POST", str(url)),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "low-stock-alert",
            "name": "Low Stock Alert Demo",
            "allowed_email_domain": "gmail.com",
            "low_stock_threshold_pct": 60,
        },
    )
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "low-stock-alert",
            "active_limit": 2,
            "urls": [
                "https://one.google.com/redeem/ls-001",
                "https://one.google.com/redeem/ls-002",
            ],
        },
    )
    client.post(
        "/api/v1/webhooks",
        headers=organizer_headers,
        json={
            "campaign_slug": "low-stock-alert",
            "name": "Ops Alert",
            "url": "https://hooks.example.com/low-stock",
            "event_type": "low_stock",
            "enabled": True,
        },
    )

    screen = client.get(
        "/api/v1/screen/low-stock-alert/token",
        headers=organizer_headers,
    ).json()
    claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "low-stock-alert", "token": screen["token"]},
    )
    assert claim.status_code == 200
    assert len(deliveries) == 1
    assert deliveries[0]["url"] == "https://hooks.example.com/low-stock"
    assert deliveries[0]["json"]["event"] == "low_stock"
    assert deliveries[0]["json"]["campaign_slug"] == "low-stock-alert"
    assert deliveries[0]["json"]["active_available"] == 1


def test_low_stock_webhook_failure_does_not_block_claim(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_public_dns(monkeypatch, "hooks.example.com")
    real_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if isinstance(self, TestClient):
            return real_post(self, url, *args, **kwargs)
        raise httpx.ConnectError("upstream timeout")

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "resilient-claim",
            "name": "Resilient Claim Demo",
            "allowed_email_domain": "gmail.com",
            "low_stock_threshold_pct": 60,
        },
    )
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "resilient-claim",
            "active_limit": 2,
            "urls": [
                "https://one.google.com/redeem/res-001",
                "https://one.google.com/redeem/res-002",
            ],
        },
    )
    client.post(
        "/api/v1/webhooks",
        headers=organizer_headers,
        json={
            "campaign_slug": "resilient-claim",
            "name": "Flaky Hook",
            "url": "https://hooks.example.com/flaky",
            "event_type": "low_stock",
            "enabled": True,
        },
    )

    screen = client.get(
        "/api/v1/screen/resilient-claim/token",
        headers=organizer_headers,
    ).json()
    claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "resilient-claim", "token": screen["token"]},
    )
    assert claim.status_code == 200
    assert claim.json()["coupon_url"] == "https://one.google.com/redeem/res-001"


def test_receipt_template_preview_renders_variables(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/exports/preview-receipt",
        headers=organizer_headers,
        json={
            "campaign_slug": "cloud-day-ai-pro",
            "template_source": (
                "<section><h2>{{ campaign_name }}</h2>"
                "<p>Winner: {{ email }}</p>"
                "<a href=\"{{ coupon_url }}\">Redeem</a></section>"
            ),
            "sample_email": "alice@gmail.com",
            "sample_coupon_url": "https://one.google.com/redeem/preview-42",
        },
    )
    assert resp.status_code == 200
    html = resp.json()["rendered_html"]
    assert "Google AI Pro Trial Redeem" in html
    assert "alice@gmail.com" in html
    assert "https://one.google.com/redeem/preview-42" in html


def test_receipt_template_preview_forbidden_for_attendee(
    client: TestClient,
    alice_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/exports/preview-receipt",
        headers=alice_headers,
        json={
            "campaign_slug": "cloud-day-ai-pro",
            "template_source": "<p>{{ campaign_name }}</p>",
        },
    )
    assert resp.status_code == 403


def test_web_pages_return_html(client: TestClient) -> None:
    for path in (
        "/",
        "/c/cloud-day-ai-pro",
        "/screen",
        "/screen/cloud-day-ai-pro",
        "/admin",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Unexpected status for {path}: {resp.status_code}"
        assert "text/html" in resp.headers.get("content-type", "")
        assert "<html" in resp.text.lower()
