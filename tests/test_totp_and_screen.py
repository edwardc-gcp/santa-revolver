from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest

from app.services import totp_service


def test_healthz_endpoint(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "service": "santa-revolver",
        "version": "2.0.0",
    }


def test_register_login_and_me(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.attendee@gmail.com",
            "password": "strong-demo-password",
            "display_name": "New Attendee",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["token_type"] == "bearer"
    assert reg_body["access_token"]
    assert reg_body["user"]["email"] == "new.attendee@gmail.com"
    assert reg_body["user"]["display_name"] == "New Attendee"
    assert reg_body["user"]["role"] == "attendee"
    assert reg_body["user"]["is_screen_admin"] is False

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "new.attendee@gmail.com",
            "password": "strong-demo-password",
        },
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "new.attendee@gmail.com"
    assert me.json()["role"] == "attendee"


def test_login_rejects_wrong_password(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "alice@gmail.com",
            "password": "incorrect-password",
        },
    )
    assert resp.status_code == 401


def test_me_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_totp_hourly_secret_rotation_across_utc_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TOTP_SECRET", "pytest-deterministic-totp-secret-2026")
    ts_hour_10 = datetime(2026, 6, 15, 10, 59, 45, tzinfo=timezone.utc).timestamp()
    ts_hour_11 = datetime(2026, 6, 15, 11, 0, 15, tzinfo=timezone.utc).timestamp()
    ts_hour_11_later = datetime(
        2026, 6, 15, 11, 1, 15, tzinfo=timezone.utc
    ).timestamp()

    first = totp_service.get_current_screen_token(
        None,
        campaign_slug="cloud-day-ai-pro",
        admin_email="organizer@gmail.com",
        step_seconds=30,
        now_ts=ts_hour_10,
    )
    second = totp_service.get_current_screen_token(
        None,
        campaign_slug="cloud-day-ai-pro",
        admin_email="organizer@gmail.com",
        step_seconds=30,
        now_ts=ts_hour_11,
    )

    assert first.hourly_window_utc == "20260615-10"
    assert second.hourly_window_utc == "20260615-11"
    assert first.token != second.token
    assert len(first.token) == 16
    assert len(second.passcode) == 6
    assert second.passcode.isdigit()

    assert (
        totp_service.verify_totp(
            None, first.token, None, step_seconds=30, now_ts=ts_hour_11_later
        )
        is False
    )


def test_totp_step_window_tolerance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOTP_SECRET", "pytest-deterministic-totp-secret-2026")
    base_ts = datetime(2026, 6, 15, 14, 20, 15, tzinfo=timezone.utc).timestamp()
    live = totp_service.get_current_screen_token(
        None,
        campaign_slug="cloud-day-ai-pro",
        admin_email="stage@gmail.com",
        step_seconds=30,
        now_ts=base_ts,
    )

    # Current step (0), previous step (+30s clock), and next step (-30s clock)
    assert totp_service.verify_totp(None, live.token, None, 30, base_ts) is True
    assert totp_service.verify_totp(None, live.token, None, 30, base_ts + 30) is True
    assert totp_service.verify_totp(None, live.token, None, 30, base_ts - 30) is True

    spaced_passcode = f"{live.passcode[:3]} {live.passcode[3:]}"
    assert totp_service.verify_totp(None, None, spaced_passcode, 30, base_ts) is True
    assert totp_service.verify_totp(None, None, live.passcode, 30, base_ts + 30) is True
    assert totp_service.verify_totp(None, None, live.passcode, 30, base_ts - 30) is True


def test_totp_rejects_expired_and_invalid_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TOTP_SECRET", "pytest-deterministic-totp-secret-2026")
    base_ts = datetime(2026, 6, 15, 14, 20, 15, tzinfo=timezone.utc).timestamp()
    live = totp_service.get_current_screen_token(
        None,
        campaign_slug="cloud-day-ai-pro",
        admin_email="stage@gmail.com",
        step_seconds=30,
        now_ts=base_ts,
    )

    assert totp_service.verify_totp(None, live.token, None, 30, base_ts + 60) is False
    assert totp_service.verify_totp(None, live.token, None, 30, base_ts - 60) is False
    assert (
        totp_service.verify_totp(None, None, live.passcode, 30, base_ts + 90) is False
    )

    wrong_passcode = "000000" if live.passcode != "000000" else "999999"
    assert (
        totp_service.verify_totp(None, "0000000000000000", None, 30, base_ts) is False
    )
    assert totp_service.verify_totp(None, None, wrong_passcode, 30, base_ts) is False
    assert totp_service.verify_totp(None, None, None, 30, base_ts) is False


def test_screen_token_accessible_to_organizer_and_stage_admin(
    client: TestClient,
    organizer_headers: dict[str, str],
    stage_headers: dict[str, str],
) -> None:
    for headers, expected_email in (
        (organizer_headers, "organizer@gmail.com"),
        (stage_headers, "stage@gmail.com"),
    ):
        resp = client.get(
            "/api/v1/screen/cloud-day-ai-pro/token",
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["campaign_slug"] == "cloud-day-ai-pro"
        assert len(body["token"]) == 16
        assert len(body["passcode"]) == 6
        assert body["passcode"].isdigit()
        assert 1 <= body["remaining_seconds"] <= 30
        assert body["step_seconds"] == 30
        assert body["admin_email"] == expected_email


def test_screen_token_forbidden_for_regular_attendee(
    client: TestClient,
    alice_headers: dict[str, str],
) -> None:
    resp = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=alice_headers,
    )
    assert resp.status_code == 403


def test_screen_token_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/screen/cloud-day-ai-pro/token")
    assert resp.status_code == 401
