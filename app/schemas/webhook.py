from pydantic import BaseModel, Field


class WebhookCreate(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=1, max_length=100)
    url: str = Field(..., min_length=8, max_length=500)
    event_type: str = Field(default="low_stock", max_length=40)
    enabled: bool = True


class WebhookItem(BaseModel):
    id: int
    campaign_id: int
    name: str
    url: str
    event_type: str
    enabled: bool
    created_at: str


class WebhookTestRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=500)
    message: str = Field(default="Santa Revolver test notification", max_length=300)


class WebhookTestResponse(BaseModel):
    url: str
    status_code: int | None
    ok: bool
    response_preview: str


class TemplatePreviewRequest(BaseModel):
    campaign_slug: str = Field(..., min_length=2, max_length=64)
    template_source: str = Field(..., min_length=1, max_length=4000)
    sample_email: str = Field(default="attendee@gmail.com", max_length=254)
    sample_coupon_url: str = Field(
        default="https://one.google.com/redeem/demo-sample", max_length=500
    )


class TemplatePreviewResponse(BaseModel):
    rendered_html: str
