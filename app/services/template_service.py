from __future__ import annotations

from typing import Any

import jinja2
from jinja2.sandbox import ImmutableSandboxedEnvironment

from app.core.exceptions import BadRequestError


class _ReceiptSandboxedEnvironment(ImmutableSandboxedEnvironment):
    def unsafe_undefined(self, obj: Any, attribute: str) -> Any:
        raise jinja2.exceptions.SecurityError(
            f"Access to attribute {attribute!r} on {type(obj).__name__!r} is not allowed."
        )


_SANDBOX_ENV = _ReceiptSandboxedEnvironment(autoescape=True)
_SANDBOX_ENV.globals.clear()


def render_receipt_preview(
    campaign_name: str,
    template_source: str,
    sample_email: str,
    sample_coupon_url: str,
) -> str:
    try:
        template = _SANDBOX_ENV.from_string(template_source)
        return template.render(
            campaign_name=campaign_name,
            email=sample_email,
            coupon_url=sample_coupon_url,
        )
    except (jinja2.exceptions.SecurityError, jinja2.TemplateError) as exc:
        raise BadRequestError(f"Invalid receipt template: {exc}") from exc
