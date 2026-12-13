from pydantic import BaseModel, Field


class CampaignPublic(BaseModel):
    id: int
    slug: str
    name: str
    logo_emoji: str
    subtitle: str
    official_url: str
    footer_text: str
    allowed_email_domain: str
    step_seconds: int
    screen_timeout_minutes: int
    status: str


class CampaignCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(..., min_length=2, max_length=120)
    logo_emoji: str = Field(default="🎁", max_length=16)
    subtitle: str = Field(
        default="Scan the live on-site QR code with your phone to claim your exclusive voucher.",
        max_length=300,
    )
    official_url: str = Field(default="https://cloud.google.com", max_length=300)
    footer_text: str = Field(
        default="© 2026 Santa Revolver | On-Site Dynamic Verification · One Claim Per Account",
        max_length=200,
    )
    allowed_email_domain: str = Field(default="gmail.com", max_length=120)
    step_seconds: int = Field(default=30, ge=10, le=300)
    screen_timeout_minutes: int = Field(default=15, ge=1, le=120)
    low_stock_threshold_pct: int = Field(default=10, ge=1, le=90)


class CampaignStats(BaseModel):
    campaign_slug: str
    campaign_name: str
    total_vouchers: int
    active_total: int
    active_claimed: int
    active_available: int
    reserved_total: int
    reserved_claimed: int
    reserved_available: int
    total_claimed_attendees: int


class ReleasePoolRequest(BaseModel):
    count: int = Field(..., ge=1, le=1000)


class ReleasePoolResponse(BaseModel):
    campaign_slug: str
    requested: int
    released: int
    active_available: int
    reserved_available: int
