from __future__ import annotations

import argparse
import sqlite3
import sys

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.database import get_connection, init_db
from app.db.seed import seed_demo_data
from app.repositories import admin_repo, campaign_repo
from app.services import (
    campaign_service,
    claim_service,
    import_export_service,
    totp_service,
)


def _open_db() -> sqlite3.Connection:
    settings = get_settings()
    init_db()
    conn = get_connection()
    if settings.auto_seed and not campaign_repo.list_campaigns(conn):
        seed_demo_data(conn)
    return conn


def _cmd_stats(conn: sqlite3.Connection, campaign_slug: str) -> int:
    stats = campaign_service.get_stats(conn, campaign_slug)
    active_pct = (
        round((stats.active_claimed / stats.active_total) * 100)
        if stats.active_total > 0
        else 0
    )
    print("======================================================")
    print(f"Santa Revolver Live Stats — {stats.campaign_name} ({stats.campaign_slug})")
    print("======================================================")
    print(f"Total Vouchers: {stats.total_vouchers}")
    print(f"Active Pool:    {stats.active_total}")
    print(f"  - Claimed:    {stats.active_claimed} ({active_pct}%)")
    print(f"  - Available:  {stats.active_available}")
    print(f"Reserved Pool:  {stats.reserved_total}")
    print(f"  - Available:  {stats.reserved_available}")
    print(f"  - Claimed:    {stats.reserved_claimed}")
    print(f"Total Claimed Attendees: {stats.total_claimed_attendees}")
    print("======================================================")
    return 0


def _cmd_release(conn: sqlite3.Connection, campaign_slug: str, count: int) -> int:
    if count <= 0:
        print("Error: release count must be a positive integer.", file=sys.stderr)
        return 1
    result = campaign_service.release_reserved_pool(conn, campaign_slug, count)
    print(
        f"Released {result.released} of {result.requested} requested voucher(s) "
        f"for campaign '{result.campaign_slug}'."
    )
    print(
        f"Updated availability — Active: {result.active_available}, "
        f"Reserved: {result.reserved_available}"
    )
    return 0


def _cmd_reset(conn: sqlite3.Connection, campaign_slug: str, email: str) -> int:
    result = claim_service.reset_attendee_claim(conn, campaign_slug, email)
    print(
        f"Reset attendee '{result.email}' for campaign '{result.campaign_slug}'. "
        f"Recycled vouchers: {result.released_vouchers}"
    )
    return 0


def _cmd_token(conn: sqlite3.Connection, campaign_slug: str) -> int:
    campaign = campaign_service.get_campaign_or_404(conn, campaign_slug)
    step_seconds = campaign.get("step_seconds") or get_settings().step_seconds
    resp = totp_service.get_current_screen_token(
        conn=conn,
        campaign_slug=campaign["slug"],
        admin_email="cli",
        step_seconds=step_seconds,
    )
    print(f"Campaign:       {resp.campaign_slug}")
    print(f"UTC Window:     {resp.hourly_window_utc}")
    print(f"Token Query:    ?token={resp.token}")
    print(f"Passcode:       {resp.passcode}")
    print(f"Remaining:      {resp.remaining_seconds}s / {resp.step_seconds}s")
    return 0


def _cmd_import_csv(
    conn: sqlite3.Connection,
    campaign_slug: str,
    csv_path: str,
    active_limit: int,
) -> int:
    urls = import_export_service.load_urls_from_file(csv_path)
    result = import_export_service.import_vouchers(
        conn, campaign_slug, urls, active_limit=active_limit
    )
    print(
        f"Imported {result.imported_total} voucher(s) into '{result.campaign_slug}' "
        f"(Active: {result.active_count}, Reserved: {result.reserved_count})."
    )
    return 0


def _cmd_admin(
    conn: sqlite3.Connection,
    action: str,
    email: str | None,
    role: str,
) -> int:
    if action == "list":
        admins = admin_repo.list_admins(conn)
        if not admins:
            print("No screen admins registered in database.")
            return 0
        print(f"Registered Admins ({len(admins)}):")
        for entry in admins:
            print(f"  - {entry['email']} ({entry['role']}, added {entry['added_at']})")
        return 0

    if not email or "@" not in email:
        print(f"Error: a valid email is required for 'admin {action}'.", file=sys.stderr)
        return 1

    normalized = email.strip().lower()
    if action == "add":
        entry = admin_repo.add_admin(conn, normalized, role=role)
        print(f"Added admin '{entry['email']}' with role '{entry['role']}'.")
        return 0

    if action == "remove":
        deleted = admin_repo.remove_admin(conn, normalized)
        if not deleted:
            print(f"Admin '{normalized}' was not found.", file=sys.stderr)
            return 1
        print(f"Removed admin '{normalized}'.")
        return 0

    print(f"Unknown admin action: {action}", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="santa-revolver",
        description="Santa Revolver v2 Admin Operations CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_stats = subparsers.add_parser("stats", help="Show live voucher pool statistics")
    p_stats.add_argument(
        "--campaign", default=settings.default_campaign_slug, help="Campaign slug"
    )

    p_release = subparsers.add_parser(
        "release", help="Release reserved vouchers into the active pool"
    )
    p_release.add_argument("count", type=int, help="Number of vouchers to release")
    p_release.add_argument(
        "--campaign", default=settings.default_campaign_slug, help="Campaign slug"
    )

    p_reset = subparsers.add_parser(
        "reset", help="Reset an attendee claim and recycle their voucher"
    )
    p_reset.add_argument("email", help="Attendee email address")
    p_reset.add_argument(
        "--campaign", default=settings.default_campaign_slug, help="Campaign slug"
    )

    p_token = subparsers.add_parser(
        "token", help="Display current 30-second TOTP token and 6-digit passcode"
    )
    p_token.add_argument(
        "--campaign", default=settings.default_campaign_slug, help="Campaign slug"
    )

    p_import = subparsers.add_parser(
        "import-csv", help="Import voucher URLs from a CSV or newline-delimited file"
    )
    p_import.add_argument("path", help="Path to CSV or text file of voucher URLs")
    p_import.add_argument(
        "--campaign", default=settings.default_campaign_slug, help="Campaign slug"
    )
    p_import.add_argument(
        "--active",
        type=int,
        default=90,
        help="Maximum vouchers placed in the active pool (remainder reserved)",
    )

    p_admin = subparsers.add_parser(
        "admin", help="Manage screen/organizer admin whitelist"
    )
    p_admin.add_argument("action", choices=["list", "add", "remove"])
    p_admin.add_argument("email", nargs="?", default=None, help="Admin email address")
    p_admin.add_argument(
        "--role", default="screen_admin", help="Admin role for 'add'"
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    conn = _open_db()
    try:
        if args.command == "stats":
            return _cmd_stats(conn, args.campaign)
        if args.command == "release":
            return _cmd_release(conn, args.campaign, args.count)
        if args.command == "reset":
            return _cmd_reset(conn, args.campaign, args.email)
        if args.command == "token":
            return _cmd_token(conn, args.campaign)
        if args.command == "import-csv":
            return _cmd_import_csv(conn, args.campaign, args.path, args.active)
        if args.command == "admin":
            return _cmd_admin(conn, args.action, args.email, args.role)
        parser.print_help()
        return 1
    except (AppError, FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
