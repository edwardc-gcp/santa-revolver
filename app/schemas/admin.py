from pydantic import BaseModel, Field


class VoucherItem(BaseModel):
    id: int
    campaign_id: int
    code: str
    coupon_url: str
    status: str
    assigned_to: str | None
    assigned_at: str | None


class VoucherImportRequest(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    urls: list[str] = Field(..., min_length=1)
    active_limit: int = Field(default=90, ge=0, le=10000)


class VoucherImportResponse(BaseModel):
    campaign_slug: str
    imported_total: int
    active_count: int
    reserved_count: int


class ResetAttendeeRequest(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    email: str = Field(..., min_length=3, max_length=254)


class ResetAttendeeResponse(BaseModel):
    campaign_slug: str
    email: str
    released_vouchers: int


class AdminEntry(BaseModel):
    email: str
    role: str
    added_at: str


class AdminAddRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    role: str = Field(default="screen_admin", max_length=32)


class ExportCreateRequest(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    format: str = Field(default="csv", pattern=r"^(csv|json)$")


class ExportCreateResponse(BaseModel):
    filename: str
    row_count: int
    download_url: str
