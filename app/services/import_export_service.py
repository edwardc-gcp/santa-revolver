from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.db.database import atomic_transaction
from app.repositories import claim_repo, voucher_repo
from app.schemas.admin import ExportCreateResponse, VoucherImportResponse
from app.services import campaign_service


def derive_voucher_code(url: str, index: int) -> str:
    parsed = urlparse(url.strip())
    segments = [seg for seg in parsed.path.split("/") if seg]
    if segments:
        return segments[-1]
    return f"VCH-{index:04d}"


def extract_voucher_urls(raw_items: list[str]) -> list[str]:
    urls: list[str] = []
    for entry in raw_items:
        for line in str(entry).splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            for row in csv.reader([stripped]):
                for cell in row:
                    candidate = cell.strip()
                    if candidate.startswith(("http://", "https://")):
                        urls.append(candidate)
                        break
    return urls


def load_urls_from_file(path: str | Path) -> list[str]:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Voucher CSV file not found: {file_path}")
    content = file_path.read_text(encoding="utf-8")
    return extract_voucher_urls(content.splitlines())


def import_vouchers(
    conn: sqlite3.Connection,
    campaign_slug: str,
    urls: list[str],
    active_limit: int = 90,
) -> VoucherImportResponse:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    cleaned_urls = extract_voucher_urls(urls)
    if not cleaned_urls:
        raise BadRequestError("No valid voucher URLs found to import.")

    items: list[tuple[str, str, str]] = []
    seen_codes: set[str] = set()
    for idx, url in enumerate(cleaned_urls, start=1):
        code = derive_voucher_code(url, idx)
        if code in seen_codes:
            continue
        seen_codes.add(code)
        status = "active" if len(items) < active_limit else "reserved"
        items.append((code, url, status))

    with atomic_transaction(conn):
        active_count, reserved_count = voucher_repo.upsert_vouchers(
            conn, campaign["id"], items
        )

    return VoucherImportResponse(
        campaign_slug=campaign["slug"],
        imported_total=active_count + reserved_count,
        active_count=active_count,
        reserved_count=reserved_count,
    )


def export_claims(
    conn: sqlite3.Connection, campaign_slug: str, fmt: str = "csv"
) -> ExportCreateResponse:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    claims = claim_repo.search_claims(conn, campaign["id"])

    rows = [
        {
            "id": row["id"],
            "campaign_slug": row.get("campaign_slug") or campaign["slug"],
            "voucher_id": row["voucher_id"],
            "email": row["email"],
            "coupon_url": row["coupon_url"],
            "claimed_at": row["claimed_at"],
        }
        for row in claims
    ]

    settings = get_settings()
    os.makedirs(settings.export_dir, exist_ok=True)
    ext = "json" if fmt == "json" else "csv"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"claims_{campaign['slug']}_{timestamp}.{ext}"
    filepath = os.path.join(settings.export_dir, filename)

    if ext == "json":
        with open(filepath, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=2, ensure_ascii=False)
    else:
        fieldnames = [
            "id",
            "campaign_slug",
            "voucher_id",
            "email",
            "coupon_url",
            "claimed_at",
        ]
        with open(filepath, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    return ExportCreateResponse(
        filename=filename,
        row_count=len(rows),
        download_url=f"/api/v1/exports/download?filename={filename}",
    )


def resolve_export_path(filename: str) -> str:
    if (
        not filename
        or "/" in filename
        or "\\" in filename
        or ".." in filename
        or "\x00" in filename
    ):
        raise BadRequestError("Invalid export filename.")

    settings = get_settings()
    export_root = Path(settings.export_dir).resolve()
    target = (export_root / filename).resolve()
    if not target.is_relative_to(export_root) or target == export_root:
        raise BadRequestError("Export path outside permitted export directory.")
    return str(target)
