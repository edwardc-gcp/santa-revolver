from __future__ import annotations

import jinja2

from app.core.exceptions import BadRequestError


def render_receipt_preview(
    campaign_name: str,
    template_source: str,
    sample_email: str,
    sample_coupon_url: str,
) -> str:
    try:
        template = jinja2.Template(template_source)
        return template.render(
            campaign_name=campaign_name,
            email=sample_email,
            coupon_url=sample_coupon_url,
        )
    except jinja2.TemplateError as exc:
        raise BadRequestError(f"Invalid receipt template: {exc}") from exc
