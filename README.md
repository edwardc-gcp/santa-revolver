# Santa Revolver

Self-hosted, on-site dynamic TOTP QR voucher and event giveaway platform built with FastAPI, SQLite, and Cloud Run.

Santa Revolver prevents remote link sharing at live developer events, conferences, and workshops by rotating a stage QR code and 6-digit backup passcode every 30 seconds while backing voucher allocation with atomic SQLite transactions and split active/reserved inventory pools.

## Features

- **30-Second Dynamic TOTP QR & Backup Passcode**: Stage projection (`/screen`) rotates an HMAC-SHA256 QR token and 6-digit passcode every 30 seconds with hourly UTC secret derivation and a ±1 time-step tolerance window.
- **Active / Reserved Dual Voucher Pools**: Split imported vouchers into an active pool and a reserved buffer (for example, 90 active + 20 reserved). Release reserved vouchers into the active pool in one click or via CLI without exposing remaining inventory to attendees.
- **Atomic One-Per-Attendee Claims**: SQLite `BEGIN IMMEDIATE` transactions guarantee race-free voucher assignment and idempotent re-claims for attendees who refresh or revisit the claim page.
- **Multi-Campaign Branding**: Host multiple events from one instance with per-campaign slugs (`/c/{slug}`, `/screen/{slug}`), custom emojis, titles, subtitles, footers, and allowed email domain rules — supporting English, Chinese, or any UTF-8 copy.
- **Organizer Admin Console & CLI**: Web ops dashboard (`/admin`) and command-line tool (`python -m app.cli`) for live pool gauges, bulk URL/CSV import, voucher/claim search, attendee reset & voucher recycling, screen admin whitelist management, low-stock webhooks, CSV/JSON exports, and receipt template previews.
- **Cloud Run Ready**: Zero external backend dependencies; ships with a non-root Python 3.12 container ready for single-command deployment to Google Cloud Run.

## Architecture

```text
                    +-------------------------------------------+
                    |        FastAPI Application (app/main)     |
                    |                                           |
  Attendee Phone -->|  GET / , /c/{slug}       (Mobile Claim)   |
  Stage Display  -->|  GET /screen, /screen/{slug} (30s TOTP)   |
  Organizer Desk -->|  GET /admin              (Ops Console)    |
                    |                                           |
                    |  /api/v1/{auth,campaigns,screen,claims,   |
                    |           admin,webhooks,exports}         |
                    +---------------------+---------------------+
                                          |
                                          v
                    +-------------------------------------------+
                    |   Services + Repositories + SQLite DB     |
                    |   - Hourly-rotated HMAC-SHA256 TOTP       |
                    |   - BEGIN IMMEDIATE atomic claims         |
                    |   - Active / Reserved voucher pools       |
                    |   - Low-stock webhook & CSV/JSON exports  |
                    +-------------------------------------------+
```

### Repository Layout

```text
santa-revolver/
├── app/
│   ├── core/          # Settings, JWT/password helpers, auth dependencies, exceptions
│   ├── db/            # SQLite connection, schema.sql, idempotent demo seed
│   ├── repositories/  # Campaign, voucher, claim, admin, and webhook data access
│   ├── schemas/       # Pydantic v2 request/response models
│   ├── services/      # TOTP, claim, campaign, import/export, webhook, template logic
│   ├── routers/       # REST API (/api/v1/*) and HTML page routes
│   ├── templates/     # Jinja2 pages (index.html, screen.html, admin.html)
│   ├── static/        # Stylesheet and vanilla JS clients
│   ├── cli.py         # Organizer Admin CLI
│   └── main.py        # FastAPI application factory & lifespan hooks
├── tests/             # Fast, deterministic pytest behavioral suite
├── Dockerfile         # Non-root Python 3.12 Cloud Run container
├── pyproject.toml     # Dependencies and package metadata
└── LICENSE            # Apache License 2.0
```

## Quick Start

### 1. Install Dependencies

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Run Locally

```bash
uvicorn app.main:app --reload --port 8080
```

On first startup (`SANTA_AUTO_SEED=true` by default), Santa Revolver initializes `data/santa_revolver.db` and seeds the `cloud-day-ai-pro` demo campaign with 110 vouchers (90 active, 20 reserved).

Open the three views in your browser:

- **Attendee Claim Page**: http://127.0.0.1:8080/
- **Stage Projection Screen**: http://127.0.0.1:8080/screen
- **Admin Ops Console**: http://127.0.0.1:8080/admin
- **Health Check**: http://127.0.0.1:8080/healthz

### Demo Accounts

| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| Organizer (`admin`) | `organizer@gmail.com` | `organizer-demo-pass` | Full Admin Console, Stage Screen, Campaign & Pool Management |
| Stage Operator (`screen_admin`) | `stage@gmail.com` | `stage-demo-pass` | Stage QR Projection (`/screen`) & Campaign Stats |
| Attendee (`attendee`) | `alice@gmail.com` | `attendee-demo-pass` | Scan QR / Enter 6-Digit Passcode to Claim |
| Attendee (`attendee`) | `bob@gmail.com` | `attendee-demo-pass` | Scan QR / Enter 6-Digit Passcode to Claim |

### 3. Run the Test Suite

```bash
pytest
```

## Configuration

| Environment Variable | Default | Description |
| :--- | :--- | :--- |
| `SANTA_DB_PATH` | `data/santa_revolver.db` | Path to the SQLite database file |
| `SANTA_EXPORT_DIR` | `data/exports` | Directory where CSV/JSON claim exports are written |
| `SANTA_JWT_SECRET` | *(dev default)* | Secret used to sign Bearer JWT access tokens |
| `SANTA_JWT_EXPIRE_MINUTES` | `480` | JWT token lifetime in minutes |
| `TOTP_SECRET` | *(generated / fallback)* | Base HMAC secret for hourly-rotated 30s QR codes |
| `SANTA_STEP_SECONDS` | `30` | Default QR & passcode rotation interval in seconds |
| `ADMIN_EMAILS` | *(empty)* | Comma-separated extra screen-admin email addresses |
| `SANTA_AUTO_SEED` | `true` | Seed demo users and sample campaign on empty DB (`false` for production) |
| `SANTA_DEFAULT_CAMPAIGN` | `cloud-day-ai-pro` | Default campaign slug served at `/` and `/screen` |

## Multi-Campaign Branding

Organizers can create additional campaigns via `POST /api/v1/campaigns` in any language without redeploying:

```bash
curl -X POST http://127.0.0.1:8080/api/v1/campaigns \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "slug": "taipei-cloud-night",
    "name": "台北雲端開發者之夜 AI 試用券",
    "logo_emoji": "🎉",
    "subtitle": "請掃描現場大螢幕動態 QR Code 領取專屬兌換連結。",
    "footer_text": "© 2026 Taipei Cloud Community · 現場動態驗證 · 每帳號限領一次",
    "allowed_email_domain": "gmail.com",
    "step_seconds": 30
  }'
```

Attendees then open `/c/taipei-cloud-night` while stage operators project `/screen/taipei-cloud-night`.

## Admin CLI Reference

Run operational commands directly against the configured database using `python -m app.cli` (or the installed `santa-revolver` entry point):

```bash
# Inspect active/reserved voucher counts and claim totals
python -m app.cli stats --campaign cloud-day-ai-pro

# Release 10 reserved vouchers into the active pool
python -m app.cli release 10 --campaign cloud-day-ai-pro

# Reset an attendee's claim and recycle their voucher back into the active pool
python -m app.cli reset alice@gmail.com --campaign cloud-day-ai-pro

# Print the current live 30-second QR token and 6-digit backup passcode
python -m app.cli token --campaign cloud-day-ai-pro

# Bulk-import voucher URLs from a CSV/text file (first 90 active, remainder reserved)
python -m app.cli import-csv vouchers.csv --campaign cloud-day-ai-pro --active 90

# Manage stage screen administrators
python -m app.cli admin list
python -m app.cli admin add mc@gmail.com
python -m app.cli admin remove mc@gmail.com
```

## Deploy to Google Cloud Run

Deploy directly from source in one command:

```bash
gcloud run deploy santa-revolver \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --max-instances 1 \
  --set-env-vars "SANTA_AUTO_SEED=false,SANTA_JWT_SECRET=$(openssl rand -hex 32),TOTP_SECRET=$(openssl rand -hex 32)"
```

> **Note**: Because Santa Revolver uses a local SQLite database by default, keep `--max-instances 1` (or mount a persistent Cloud Storage FUSE / Filestore volume at `/app/data`) so all stage screens and attendee claims share one consistent voucher pool.

## Branch Guide (`main` vs `hardened`)

- **`hardened`**: Production-hardened deployment branch recommended for live conferences, workshops, and Google Cloud Run deployments. Includes defense-in-depth input validation, strict authorization checks, outbound webhook protections, sandboxed receipt template rendering, and an expanded security regression test suite (`tests/test_security_hardening.py`).
- **`main`**: Initial v2 baseline release showcasing the core FastAPI + SQLite architecture, dynamic 30-second TOTP QR flow, and behavioral test suite.

## Use as a GitHub Template Repository

This repository (`edwardc-gcp/santa-revolver`) is structured as a ready-to-clone GitHub Template:

1. Click **Use this template** -> **Create a new repository** on GitHub.
2. Clone your new repository and import your event's real voucher URLs via `/admin` or `python -m app.cli import-csv`.
3. Set `SANTA_AUTO_SEED=false`, `SANTA_JWT_SECRET`, and `TOTP_SECRET` in your Cloud Run service environment variables.
4. Open `/screen/<your-slug>` on the venue projector and let attendees scan to redeem!

## License

Licensed under the [Apache License 2.0](LICENSE).
