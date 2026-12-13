from __future__ import annotations

from fastapi.testclient import TestClient


def _fetch_screen_token(
    client: TestClient,
    headers: dict[str, str],
    slug: str = "cloud-day-ai-pro",
) -> dict:
    resp = client.get(f"/api/v1/screen/{slug}/token", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_claim_with_qr_token_succeeds(
    client: TestClient,
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    screen = _fetch_screen_token(client, stage_headers)
    resp = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["campaign_slug"] == "cloud-day-ai-pro"
    assert body["email"] == "alice@gmail.com"
    assert body["already_redeemed"] is False
    assert body["coupon_url"].startswith("https://one.google.com/redeem/")
    assert body["claim_id"] > 0


def test_claim_with_six_digit_passcode_succeeds(
    client: TestClient,
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    screen = _fetch_screen_token(client, stage_headers)

    alice_resp = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    bob_resp = client.post(
        "/api/v1/claims",
        headers=bob_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "passcode": screen["passcode"]},
    )
    assert alice_resp.status_code == 200
    assert bob_resp.status_code == 200
    assert bob_resp.json()["email"] == "bob@gmail.com"
    assert bob_resp.json()["already_redeemed"] is False
    assert bob_resp.json()["coupon_url"] != alice_resp.json()["coupon_url"]


def test_claim_rejects_invalid_totp(
    client: TestClient,
    alice_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": "deadbeefdeadbeef"},
    )
    assert resp.status_code == 400


def test_idempotent_repeat_claim_returns_same_voucher_without_fresh_totp(
    client: TestClient,
    organizer_headers: dict[str, str],
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    screen = _fetch_screen_token(client, stage_headers)
    first = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["already_redeemed"] is False

    # Repeat claim without providing any token or passcode
    repeat = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro"},
    )
    assert repeat.status_code == 200
    repeat_body = repeat.json()
    assert repeat_body["already_redeemed"] is True
    assert repeat_body["claim_id"] == first_body["claim_id"]
    assert repeat_body["coupon_url"] == first_body["coupon_url"]

    stats = client.get(
        "/api/v1/campaigns/cloud-day-ai-pro/stats",
        headers=organizer_headers,
    )
    assert stats.status_code == 200
    assert stats.json()["active_claimed"] == 1
    assert stats.json()["total_claimed_attendees"] == 1


def test_get_my_claim_before_and_after_redeeming(
    client: TestClient,
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    before = client.get(
        "/api/v1/claims/me",
        params={"campaign_slug": "cloud-day-ai-pro"},
        headers=alice_headers,
    )
    assert before.status_code == 200
    assert before.json() is None

    screen = _fetch_screen_token(client, stage_headers)
    claimed = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert claimed.status_code == 200

    after = client.get(
        "/api/v1/claims/me",
        params={"campaign_slug": "cloud-day-ai-pro"},
        headers=alice_headers,
    )
    assert after.status_code == 200
    detail = after.json()
    assert detail["id"] == claimed.json()["claim_id"]
    assert detail["email"] == "alice@gmail.com"
    assert detail["coupon_url"] == claimed.json()["coupon_url"]


def test_get_claim_by_id_for_own_claim(
    client: TestClient,
    stage_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    screen = _fetch_screen_token(client, stage_headers)
    claimed = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert claimed.status_code == 200
    claim_id = claimed.json()["claim_id"]

    detail_resp = client.get(
        f"/api/v1/claims/{claim_id}",
        headers=alice_headers,
    )
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == claim_id
    assert detail["campaign_slug"] == "cloud-day-ai-pro"
    assert detail["email"] == "alice@gmail.com"
    assert detail["coupon_url"] == claimed.json()["coupon_url"]


def test_claim_rejects_disallowed_email_domain(
    client: TestClient,
    stage_headers: dict[str, str],
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "guest@example.com",
            "password": "guest-password-123",
            "display_name": "External Guest",
        },
    )
    assert reg.status_code == 201
    guest_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    screen = _fetch_screen_token(client, stage_headers)
    resp = client.post(
        "/api/v1/claims",
        headers=guest_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert resp.status_code == 403


def test_pool_exhaustion_returns_410_without_touching_reserved(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    create = client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "mini-pool",
            "name": "Mini Pool Event",
            "allowed_email_domain": "gmail.com",
        },
    )
    assert create.status_code == 201

    imported = client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "mini-pool",
            "active_limit": 1,
            "urls": [
                "https://one.google.com/redeem/mini-001",
                "https://one.google.com/redeem/mini-002",
                "https://one.google.com/redeem/mini-003",
            ],
        },
    )
    assert imported.status_code == 200
    assert imported.json()["active_count"] == 1
    assert imported.json()["reserved_count"] == 2

    screen = _fetch_screen_token(client, organizer_headers, slug="mini-pool")
    alice_claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "mini-pool", "token": screen["token"]},
    )
    assert alice_claim.status_code == 200

    bob_claim = client.post(
        "/api/v1/claims",
        headers=bob_headers,
        json={"campaign_slug": "mini-pool", "token": screen["token"]},
    )
    assert bob_claim.status_code == 410

    stats = client.get(
        "/api/v1/campaigns/mini-pool/stats",
        headers=organizer_headers,
    ).json()
    assert stats["active_available"] == 0
    assert stats["active_claimed"] == 1
    assert stats["reserved_available"] == 2
    assert stats["reserved_claimed"] == 0


def test_release_reserved_vouchers_into_active_pool(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "reserve-release",
            "name": "Reserve Release Event",
            "allowed_email_domain": "gmail.com",
        },
    )
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "reserve-release",
            "active_limit": 1,
            "urls": [
                "https://one.google.com/redeem/rel-001",
                "https://one.google.com/redeem/rel-002",
                "https://one.google.com/redeem/rel-003",
            ],
        },
    )

    screen = _fetch_screen_token(client, organizer_headers, slug="reserve-release")
    assert (
        client.post(
            "/api/v1/claims",
            headers=alice_headers,
            json={"campaign_slug": "reserve-release", "token": screen["token"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/claims",
            headers=bob_headers,
            json={"campaign_slug": "reserve-release", "token": screen["token"]},
        ).status_code
        == 410
    )

    release = client.post(
        "/api/v1/campaigns/reserve-release/release",
        headers=organizer_headers,
        json={"count": 1},
    )
    assert release.status_code == 200
    rel_body = release.json()
    assert rel_body["released"] == 1
    assert rel_body["active_available"] == 1
    assert rel_body["reserved_available"] == 1

    bob_retry = client.post(
        "/api/v1/claims",
        headers=bob_headers,
        json={"campaign_slug": "reserve-release", "passcode": screen["passcode"]},
    )
    assert bob_retry.status_code == 200
    assert bob_retry.json()["coupon_url"] == "https://one.google.com/redeem/rel-002"


def test_admin_reset_recycles_voucher_back_to_active_pool(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "recycle-demo",
            "name": "Recycle Demo",
            "allowed_email_domain": "gmail.com",
        },
    )
    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "recycle-demo",
            "active_limit": 1,
            "urls": ["https://one.google.com/redeem/recycle-only-one"],
        },
    )

    screen = _fetch_screen_token(client, organizer_headers, slug="recycle-demo")
    alice_claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "recycle-demo", "token": screen["token"]},
    )
    assert alice_claim.status_code == 200

    reset = client.post(
        "/api/v1/admin/reset",
        headers=organizer_headers,
        json={"campaign_slug": "recycle-demo", "email": "alice@gmail.com"},
    )
    assert reset.status_code == 200
    assert reset.json()["released_vouchers"] == 1

    alice_me = client.get(
        "/api/v1/claims/me",
        params={"campaign_slug": "recycle-demo"},
        headers=alice_headers,
    )
    assert alice_me.status_code == 200
    assert alice_me.json() is None

    bob_claim = client.post(
        "/api/v1/claims",
        headers=bob_headers,
        json={"campaign_slug": "recycle-demo", "token": screen["token"]},
    )
    assert bob_claim.status_code == 200
    assert (
        bob_claim.json()["coupon_url"]
        == "https://one.google.com/redeem/recycle-only-one"
    )


def test_multi_campaign_isolation(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    create = client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "summit-workshop",
            "name": "Summit Workshop Perks",
            "allowed_email_domain": "gmail.com",
        },
    )
    assert create.status_code == 201

    client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={
            "campaign_slug": "summit-workshop",
            "active_limit": 2,
            "urls": [
                "https://one.google.com/redeem/summit-a",
                "https://one.google.com/redeem/summit-b",
            ],
        },
    )

    token_default = _fetch_screen_token(
        client, organizer_headers, slug="cloud-day-ai-pro"
    )
    token_summit = _fetch_screen_token(
        client, organizer_headers, slug="summit-workshop"
    )

    c1 = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": token_default["token"]},
    )
    c2 = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "summit-workshop", "token": token_summit["token"]},
    )
    assert c1.status_code == 200
    assert c2.status_code == 200
    assert c1.json()["coupon_url"] != c2.json()["coupon_url"]
    assert c2.json()["coupon_url"] == "https://one.google.com/redeem/summit-a"

    stats_default = client.get(
        "/api/v1/campaigns/cloud-day-ai-pro/stats",
        headers=organizer_headers,
    ).json()
    stats_summit = client.get(
        "/api/v1/campaigns/summit-workshop/stats",
        headers=organizer_headers,
    ).json()
    assert stats_default["active_claimed"] == 1
    assert stats_default["active_available"] == 89
    assert stats_summit["active_claimed"] == 1
    assert stats_summit["active_available"] == 1
