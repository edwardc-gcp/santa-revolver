from pydantic import BaseModel, Field


class ScreenTokenResponse(BaseModel):
    campaign_slug: str
    token: str
    passcode: str
    remaining_seconds: int
    step_seconds: int
    hourly_window_utc: str
    admin_email: str


class ClaimRequest(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    token: str | None = Field(default=None, max_length=64)
    passcode: str | None = Field(default=None, max_length=12)


class ClaimResponse(BaseModel):
    claim_id: int
    campaign_slug: str
    email: str
    coupon_url: str
    already_redeemed: bool
    claimed_at: str


class ClaimDetail(BaseModel):
    id: int
    campaign_slug: str
    voucher_id: int
    email: str
    coupon_url: str
    claimed_at: str
