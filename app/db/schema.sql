PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    email_verified INTEGER NOT NULL DEFAULT 1,
    role TEXT NOT NULL DEFAULT 'attendee',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    logo_emoji TEXT NOT NULL DEFAULT '🎁',
    subtitle TEXT NOT NULL DEFAULT 'Scan the live on-site QR code with your phone to claim your exclusive voucher.',
    official_url TEXT NOT NULL DEFAULT 'https://cloud.google.com',
    footer_text TEXT NOT NULL DEFAULT '© 2026 Santa Revolver | On-Site Dynamic Verification · One Claim Per Account',
    allowed_email_domain TEXT NOT NULL DEFAULT 'gmail.com',
    step_seconds INTEGER NOT NULL DEFAULT 30,
    screen_timeout_minutes INTEGER NOT NULL DEFAULT 15,
    low_stock_threshold_pct INTEGER NOT NULL DEFAULT 10,
    receipt_template TEXT NOT NULL DEFAULT '<div class="receipt"><h3>Claim Confirmed</h3><p>Campaign: {{ campaign_name }}</p><p>Attendee: {{ email }}</p><p>Redeem Link: <a href="{{ coupon_url }}">{{ coupon_url }}</a></p></div>',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vouchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    coupon_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    assigned_to TEXT,
    assigned_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(campaign_id, code)
);

CREATE INDEX IF NOT EXISTS idx_vouchers_campaign_status ON vouchers(campaign_id, status, assigned_to);

CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    voucher_id INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    coupon_url TEXT NOT NULL,
    claimed_at TEXT NOT NULL,
    UNIQUE(campaign_id, email)
);

CREATE INDEX IF NOT EXISTS idx_claims_campaign_email ON claims(campaign_id, email);

CREATE TABLE IF NOT EXISTS admins (
    email TEXT PRIMARY KEY,
    role TEXT NOT NULL DEFAULT 'screen_admin',
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhooks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'low_stock',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhook_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    webhook_id INTEGER NOT NULL REFERENCES webhooks(id) ON DELETE CASCADE,
    status_code INTEGER,
    response_body TEXT NOT NULL DEFAULT '',
    delivered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS internal_secrets (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
