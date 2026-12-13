from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

from fastapi.testclient import TestClient
import httpx
import pytest

from app.db.database import get_connection, init_db
from app.services import totp_service
from tests.conftest import login_headers

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_voucher_search_blocks_sql_injection_and_invalid_sort(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    # Seed a second isolated campaign to verify cross-campaign leakage cannot happen.
    create = client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={"slug": "private-event", "name": "Private Event"},
    )
    assert create.status_code == 201
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "private-event",
            "active_limit": 1,
            "urls": ["https://one.google.com/redeem/private-secret-999"],
        },
    )

    sqli_query = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "q": "' OR '1'='1"},
        headers=organizer_headers,
    )
    assert sqli_query.status_code == 200
    assert sqli_query.json() == []

    sqli_status = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "status": "active' OR '1'='1"},
        headers=organizer_headers,
    )
    assert sqli_status.status_code == 200
    assert sqli_status.json() == []

    bad_sort = client.get(
        "/api/v1/admin/vouchers",
        params={
            "campaign_slug": "cloud-day-ai-pro",
            "sort_by": "id; DROP TABLE vouchers;--",
        },
        headers=organizer_headers,
    )
    assert bad_sort.status_code == 400

    # Confirm table remains intact after rejected sort attempt.
    valid = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "sort_by": "code"},
        headers=organizer_headers,
    )
    assert valid.status_code == 200
    assert len(valid.json()) == 110


def test_claims_search_blocks_sql_injection(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "other-event",
            "name": "Other Event",
            "allowed_email_domain": "gmail.com",
        },
    )
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "other-event",
            "active_limit": 2,
            "urls": ["https://one.google.com/redeem/other-001"],
        },
    )

    tok_default = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token", headers=organizer_headers
    ).json()["token"]
    tok_other = client.get(
        "/api/v1/screen/other-event/token", headers=organizer_headers
    ).json()["token"]

    assert (
        client.post(
            "/api/v1/claims",
            headers=alice_headers,
            json={"campaign_slug": "cloud-day-ai-pro", "token": tok_default},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/claims",
            headers=bob_headers,
            json={"campaign_slug": "other-event", "token": tok_other},
        ).status_code
        == 200
    )

    sqli_resp = client.get(
        "/api/v1/admin/claims",
        params={"campaign_slug": "cloud-day-ai-pro", "email": "' OR '1'='1"},
        headers=organizer_headers,
    )
    assert sqli_resp.status_code == 200
    assert sqli_resp.json() == []


def test_unverified_user_blocked_from_claims_and_screen_token(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    unverified_headers = login_headers(
        client, "unverified@gmail.com", "attendee-demo-pass"
    )

    # Profile inspection still reports email_verified=False.
    me = client.get("/api/v1/auth/me", headers=unverified_headers)
    assert me.status_code == 200
    assert me.json()["email_verified"] is False

    token = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token", headers=organizer_headers
    ).json()["token"]
    claim_resp = client.post(
        "/api/v1/claims",
        headers=unverified_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": token},
    )
    assert claim_resp.status_code == 403

    # Even if whitelisted in admins table, unverified accounts cannot access stage tokens.
    add_admin = client.post(
        "/api/v1/admin/users",
        headers=organizer_headers,
        json={"email": "unverified@gmail.com", "role": "screen_admin"},
    )
    assert add_admin.status_code == 201

    screen_resp = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=unverified_headers,
    )
    assert screen_resp.status_code == 403


def test_totp_generates_and_persists_random_secret_when_env_unset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TOTP_SECRET", raising=False)
    db_one = tmp_path / "totp_one.db"
    db_two = tmp_path / "totp_two.db"
    monkeypatch.setenv("SANTA_DB_PATH", str(db_one))
    init_db(str(db_one))

    fixed_ts = datetime(2026, 6, 15, 12, 30, 15, tzinfo=timezone.utc).timestamp()

    conn1 = get_connection(str(db_one))
    try:
        first = totp_service.get_current_screen_token(
            conn1,
            campaign_slug="cloud-day-ai-pro",
            admin_email="organizer@gmail.com",
            step_seconds=30,
            now_ts=fixed_ts,
        )
        second = totp_service.get_current_screen_token(
            conn1,
            campaign_slug="cloud-day-ai-pro",
            admin_email="organizer@gmail.com",
            step_seconds=30,
            now_ts=fixed_ts,
        )
        assert first.token == second.token
        assert first.passcode == second.passcode

        rows = conn1.execute(
            "SELECT key, value FROM internal_secrets"
        ).fetchall()
        assert len(rows) >= 1
        secret_one = rows[0]["value"]
        assert re.fullmatch(r"[0-9a-f]{64}", secret_one) is not None
        assert secret_one != "santa-revolver-default-totp-seed-2026"
    finally:
        conn1.close()

    # A second independent DB generates a distinct CSPRNG secret.
    monkeypatch.setenv("SANTA_DB_PATH", str(db_two))
    init_db(str(db_two))
    conn2 = get_connection(str(db_two))
    try:
        totp_service.get_current_screen_token(
            conn2,
            campaign_slug="cloud-day-ai-pro",
            admin_email="organizer@gmail.com",
            step_seconds=30,
            now_ts=fixed_ts,
        )
        secret_two = conn2.execute(
            "SELECT value FROM internal_secrets"
        ).fetchone()["value"]
        assert re.fullmatch(r"[0-9a-f]{64}", secret_two) is not None
        assert secret_two != secret_one
    finally:
        conn2.close()


def test_claim_detail_blocks_idor_allows_owner_and_admin(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    token = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token", headers=organizer_headers
    ).json()["token"]
    claimed = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": token},
    )
    assert claimed.status_code == 200
    claim_id = claimed.json()["claim_id"]

    bob_resp = client.get(f"/api/v1/claims/{claim_id}", headers=bob_headers)
    assert bob_resp.status_code == 403

    alice_resp = client.get(f"/api/v1/claims/{claim_id}", headers=alice_headers)
    assert alice_resp.status_code == 200
    assert alice_resp.json()["id"] == claim_id

    admin_resp = client.get(f"/api/v1/claims/{claim_id}", headers=organizer_headers)
    assert admin_resp.status_code == 200
    assert admin_resp.json()["id"] == claim_id


def test_release_reserved_pool_requires_admin_role(
    client: TestClient,
    organizer_headers: dict[str, str],
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    attendee_resp = client.post(
        "/api/v1/campaigns/cloud-day-ai-pro/release",
        headers=alice_headers,
        json={"count": 1},
    )
    assert attendee_resp.status_code == 403

    stage_resp = client.post(
        "/api/v1/campaigns/cloud-day-ai-pro/release",
        headers=stage_headers,
        json={"count": 1},
    )
    assert stage_resp.status_code == 403

    admin_resp = client.post(
        "/api/v1/campaigns/cloud-day-ai-pro/release",
        headers=organizer_headers,
        json={"count": 1},
    )
    assert admin_resp.status_code == 200
    assert admin_resp.json()["released"] == 1


def test_webhook_blocks_ssrf_targets(
    client: TestClient,
    organizer_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outbound_attempts: list[str] = []
    real_post = httpx.Client.post

    def guard_post(self, url, *args, **kwargs):
        if isinstance(self, TestClient):
            return real_post(self, url, *args, **kwargs)
        outbound_attempts.append(str(url))
        raise AssertionError(f"Blocked URL should never be requested: {url}")

    monkeypatch.setattr(httpx.Client, "post", guard_post)

    blocked_urls = [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8080/healthz",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/admin",
        "http://[::1]:8080/healthz",
        "file:///etc/passwd",
    ]
    for bad_url in blocked_urls:
        resp = client.post(
            "/api/v1/webhooks/test",
            headers=organizer_headers,
            json={"url": bad_url, "message": "ssrf check"},
        )
        assert resp.status_code == 400, f"Expected 400 for {bad_url}, got {resp.status_code}"

    create_blocked = client.post(
        "/api/v1/webhooks",
        headers=organizer_headers,
        json={
            "campaign_slug": "cloud-day-ai-pro",
            "name": "Metadata Endpoint",
            "url": "http://169.254.169.254/latest/meta-data/",
            "event_type": "low_stock",
            "enabled": True,
        },
    )
    assert create_blocked.status_code == 400
    assert outbound_attempts == []


def test_export_download_blocks_path_traversal(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    for malicious_name in (
        "../../etc/passwd",
        "../santa_revolver.db",
        "../santa_revolver_test.db",
        "/etc/passwd",
        "..\\santa_revolver.db",
    ):
        resp = client.get(
            "/api/v1/exports/download",
            params={"filename": malicious_name},
            headers=organizer_headers,
        )
        assert resp.status_code == 400, (
            f"Expected 400 for filename={malicious_name!r}, got {resp.status_code}"
        )


def test_receipt_preview_blocks_ssti_and_escapes_html(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    for payload in (
        "{{ ''.__class__.__mro__ }}",
        "{{ self.__init__.__globals__ }}",
    ):
        resp = client.post(
            "/api/v1/exports/preview-receipt",
            headers=organizer_headers,
            json={
                "campaign_slug": "cloud-day-ai-pro",
                "template_source": payload,
            },
        )
        assert resp.status_code == 400, (
            f"Expected 400 for template payload {payload!r}, got {resp.status_code}"
        )

    xss_resp = client.post(
        "/api/v1/exports/preview-receipt",
        headers=organizer_headers,
        json={
            "campaign_slug": "cloud-day-ai-pro",
            "template_source": "<p>Attendee: {{ email }}</p>",
            "sample_email": "<script>alert(1)</script>@gmail.com",
        },
    )
    assert xss_resp.status_code == 200
    rendered = xss_resp.json()["rendered_html"]
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_frontend_app_js_escapes_html_and_validates_url_schemes() -> None:
    app_js = (REPO_ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")

    has_escaping = ("escapeHtml" in app_js) or ("textContent" in app_js)
    assert has_escaping, "app/static/app.js must escape dynamic HTML or use textContent"

    has_url_check = bool(
        re.search(r"https?:", app_js)
        and (
            "new URL(" in app_js
            or "protocol" in app_js
            or "sanitizeUrl" in app_js
            or "safeUrl" in app_js
            or "isSafeUrl" in app_js
        )
    )
    assert has_url_check, (
        "app/static/app.js must validate http:/https: URL schemes before rendering links"
    )
