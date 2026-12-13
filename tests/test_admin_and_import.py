from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import cli


def test_list_and_get_public_campaigns(client: TestClient) -> None:
    listed = client.get("/api/v1/campaigns")
    assert listed.status_code == 200
    slugs = [c["slug"] for c in listed.json()]
    assert "cloud-day-ai-pro" in slugs

    detail = client.get("/api/v1/campaigns/cloud-day-ai-pro")
    assert detail.status_code == 200
    body = detail.json()
    assert body["slug"] == "cloud-day-ai-pro"
    assert body["name"] == "Google AI Pro Trial Redeem"
    assert body["allowed_email_domain"] == "gmail.com"
    assert body["step_seconds"] == 30
    assert "active_available" not in body


def test_create_campaign_and_stats_accuracy(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    seeded_stats = client.get(
        "/api/v1/campaigns/cloud-day-ai-pro/stats",
        headers=organizer_headers,
    )
    assert seeded_stats.status_code == 200
    s = seeded_stats.json()
    assert s["total_vouchers"] == 110
    assert s["active_total"] == 90
    assert s["active_claimed"] == 0
    assert s["active_available"] == 90
    assert s["reserved_total"] == 20
    assert s["reserved_claimed"] == 0
    assert s["reserved_available"] == 20
    assert s["total_claimed_attendees"] == 0

    created = client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={
            "slug": "taipei-dev-night",
            "name": "台北雲端開發者之夜",
            "logo_emoji": "🎉",
            "subtitle": "掃描現場大螢幕領取專屬兌換券",
            "allowed_email_domain": "gmail.com",
            "step_seconds": 30,
        },
    )
    assert created.status_code == 201
    assert created.json()["name"] == "台北雲端開發者之夜"

    new_stats = client.get(
        "/api/v1/campaigns/taipei-dev-night/stats",
        headers=organizer_headers,
    )
    assert new_stats.status_code == 200
    ns = new_stats.json()
    assert ns["total_vouchers"] == 0
    assert ns["active_available"] == 0
    assert ns["reserved_available"] == 0


def test_create_campaign_forbidden_for_attendee(
    client: TestClient,
    alice_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/campaigns",
        headers=alice_headers,
        json={"slug": "unauthorized-event", "name": "Nope"},
    )
    assert resp.status_code == 403


def test_bulk_voucher_import_active_reserved_split_and_idempotent_reimport(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={"slug": "import-demo", "name": "Import Demo"},
    )

    urls = [
        "https://one.google.com/redeem/imp-001",
        "https://one.google.com/redeem/imp-002",
        "https://one.google.com/redeem/imp-003",
        "https://one.google.com/redeem/imp-004",
        "https://one.google.com/redeem/imp-005",
    ]
    first = client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={"campaign_slug": "import-demo", "urls": urls, "active_limit": 3},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["imported_total"] == 5
    assert body["active_count"] == 3
    assert body["reserved_count"] == 2

    # Re-importing the exact same URLs should remain idempotent (no duplicate vouchers)
    second = client.post(
        "/api/v1/admin/vouchers/import",
        headers=organizer_headers,
        json={"campaign_slug": "import-demo", "urls": urls, "active_limit": 3},
    )
    assert second.status_code == 200

    stats = client.get(
        "/api/v1/campaigns/import-demo/stats",
        headers=organizer_headers,
    ).json()
    assert stats["total_vouchers"] == 5
    assert stats["active_total"] == 3
    assert stats["reserved_total"] == 2


def test_voucher_search_by_query_status_and_sort(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    reserved = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "status": "reserved"},
        headers=organizer_headers,
    )
    assert reserved.status_code == 200
    reserved_items = reserved.json()
    assert len(reserved_items) == 20
    assert all(item["status"] == "reserved" for item in reserved_items)

    queried = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "q": "VCH-0005"},
        headers=organizer_headers,
    )
    assert queried.status_code == 200
    q_items = queried.json()
    assert len(q_items) == 1
    assert q_items[0]["code"] == "VCH-0005"

    sorted_resp = client.get(
        "/api/v1/admin/vouchers",
        params={"campaign_slug": "cloud-day-ai-pro", "sort_by": "code"},
        headers=organizer_headers,
    )
    assert sorted_resp.status_code == 200
    codes = [item["code"] for item in sorted_resp.json()]
    assert codes == sorted(codes)


def test_admin_claims_search_by_email(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    bob_headers: dict[str, str],
) -> None:
    screen = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=organizer_headers,
    ).json()

    assert (
        client.post(
            "/api/v1/claims",
            headers=alice_headers,
            json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/claims",
            headers=bob_headers,
            json={"campaign_slug": "cloud-day-ai-pro", "passcode": screen["passcode"]},
        ).status_code
        == 200
    )

    all_claims = client.get(
        "/api/v1/admin/claims",
        params={"campaign_slug": "cloud-day-ai-pro"},
        headers=organizer_headers,
    )
    assert all_claims.status_code == 200
    assert len(all_claims.json()) == 2

    filtered = client.get(
        "/api/v1/admin/claims",
        params={"campaign_slug": "cloud-day-ai-pro", "email": "alice"},
        headers=organizer_headers,
    )
    assert filtered.status_code == 200
    rows = filtered.json()
    assert len(rows) == 1
    assert rows[0]["email"] == "alice@gmail.com"


def test_screen_admin_list_add_and_remove(
    client: TestClient,
    organizer_headers: dict[str, str],
) -> None:
    initial = client.get("/api/v1/admin/users", headers=organizer_headers)
    assert initial.status_code == 200
    initial_emails = {entry["email"] for entry in initial.json()}
    assert "organizer@gmail.com" in initial_emails
    assert "stage@gmail.com" in initial_emails

    added = client.post(
        "/api/v1/admin/users",
        headers=organizer_headers,
        json={"email": "mc@gmail.com", "role": "screen_admin"},
    )
    assert added.status_code == 201
    assert added.json()["email"] == "mc@gmail.com"
    assert added.json()["role"] == "screen_admin"

    after_add = client.get("/api/v1/admin/users", headers=organizer_headers)
    assert "mc@gmail.com" in {entry["email"] for entry in after_add.json()}

    removed = client.delete(
        "/api/v1/admin/users/mc@gmail.com",
        headers=organizer_headers,
    )
    assert removed.status_code == 200
    assert removed.json()["deleted"] is True

    after_remove = client.get("/api/v1/admin/users", headers=organizer_headers)
    assert "mc@gmail.com" not in {entry["email"] for entry in after_remove.json()}


def test_export_claims_csv_and_download(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    screen = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=organizer_headers,
    ).json()
    claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert claim.status_code == 200

    export = client.post(
        "/api/v1/exports",
        headers=organizer_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "format": "csv"},
    )
    assert export.status_code == 200
    exp_body = export.json()
    assert exp_body["row_count"] == 1
    assert exp_body["filename"].endswith(".csv")

    downloaded = client.get(
        "/api/v1/exports/download",
        params={"filename": exp_body["filename"]},
        headers=organizer_headers,
    )
    assert downloaded.status_code == 200
    rows = list(csv.DictReader(io.StringIO(downloaded.text)))
    assert len(rows) == 1
    assert rows[0]["email"] == "alice@gmail.com"
    assert rows[0]["coupon_url"] == claim.json()["coupon_url"]


def test_export_claims_json_and_download(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
) -> None:
    screen = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=organizer_headers,
    ).json()
    claim = client.post(
        "/api/v1/claims",
        headers=alice_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
    )
    assert claim.status_code == 200

    export = client.post(
        "/api/v1/exports",
        headers=organizer_headers,
        json={"campaign_slug": "cloud-day-ai-pro", "format": "json"},
    )
    assert export.status_code == 200
    exp_body = export.json()
    assert exp_body["row_count"] == 1
    assert exp_body["filename"].endswith(".json")

    downloaded = client.get(
        "/api/v1/exports/download",
        params={"filename": exp_body["filename"]},
        headers=organizer_headers,
    )
    assert downloaded.status_code == 200
    payload = json.loads(downloaded.text)
    assert len(payload) == 1
    assert payload[0]["email"] == "alice@gmail.com"
    assert payload[0]["coupon_url"] == claim.json()["coupon_url"]


def test_cli_stats_release_reset_and_token(
    client: TestClient,
    organizer_headers: dict[str, str],
    alice_headers: dict[str, str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Have Alice claim a voucher so reset has an active claim to recycle
    screen = client.get(
        "/api/v1/screen/cloud-day-ai-pro/token",
        headers=organizer_headers,
    ).json()
    assert (
        client.post(
            "/api/v1/claims",
            headers=alice_headers,
            json={"campaign_slug": "cloud-day-ai-pro", "token": screen["token"]},
        ).status_code
        == 200
    )

    rc_stats = cli.main(["stats", "--campaign", "cloud-day-ai-pro"])
    assert rc_stats == 0
    stats_out = capsys.readouterr().out
    assert "cloud-day-ai-pro" in stats_out
    assert "Total Vouchers: 110" in stats_out

    rc_release = cli.main(["release", "5", "--campaign", "cloud-day-ai-pro"])
    assert rc_release == 0
    release_out = capsys.readouterr().out
    assert "Released 5" in release_out
    assert "Reserved: 15" in release_out

    rc_reset = cli.main(
        ["reset", "alice@gmail.com", "--campaign", "cloud-day-ai-pro"]
    )
    assert rc_reset == 0
    reset_out = capsys.readouterr().out
    assert "alice@gmail.com" in reset_out
    assert "Recycled vouchers: 1" in reset_out

    rc_token = cli.main(["token", "--campaign", "cloud-day-ai-pro"])
    assert rc_token == 0
    token_out = capsys.readouterr().out
    assert "?token=" in token_out
    assert "Passcode:" in token_out


def test_cli_admin_list_and_import_csv(
    client: TestClient,
    organizer_headers: dict[str, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc_list = cli.main(["admin", "list"])
    assert rc_list == 0
    list_out = capsys.readouterr().out
    assert "organizer@gmail.com" in list_out
    assert "stage@gmail.com" in list_out

    client.post(
        "/api/v1/campaigns",
        headers=organizer_headers,
        json={"slug": "cli-import", "name": "CLI Import Event"},
    )
    csv_file = tmp_path / "batch.csv"
    csv_file.write_text(
        "url\n"
        "https://one.google.com/redeem/cli-001\n"
        "https://one.google.com/redeem/cli-002\n"
        "https://one.google.com/redeem/cli-003\n",
        encoding="utf-8",
    )

    rc_import = cli.main(
        [
            "import-csv",
            str(csv_file),
            "--campaign",
            "cli-import",
            "--active",
            "2",
        ]
    )
    assert rc_import == 0
    import_out = capsys.readouterr().out
    assert "Imported 3 voucher(s)" in import_out
    assert "Active: 2, Reserved: 1" in import_out
