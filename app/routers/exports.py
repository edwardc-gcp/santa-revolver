from __future__ import annotations

import os
import sqlite3

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.core.auth import get_db_conn, require_admin
from app.core.exceptions import NotFoundError
from app.schemas.admin import ExportCreateRequest, ExportCreateResponse
from app.schemas.auth import UserProfile
from app.schemas.webhook import TemplatePreviewRequest, TemplatePreviewResponse
from app.services import campaign_service, import_export_service, template_service

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])


@router.post("", response_model=ExportCreateResponse)
def create_export(
    req: ExportCreateRequest,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> ExportCreateResponse:
    return import_export_service.export_claims(conn, req.campaign_slug, fmt=req.format)


@router.get("/download")
def download_export(
    filename: str = Query(..., min_length=1),
    _: UserProfile = Depends(require_admin),
) -> FileResponse:
    filepath = import_export_service.resolve_export_path(filename)
    if not os.path.isfile(filepath):
        raise NotFoundError(f"Export file '{filename}' not found.")

    if filepath.endswith(".json"):
        media_type = "application/json"
    elif filepath.endswith(".csv"):
        media_type = "text/csv"
    else:
        media_type = "application/octet-stream"

    return FileResponse(
        path=filepath,
        filename=os.path.basename(filepath),
        media_type=media_type,
    )


@router.post("/preview-receipt", response_model=TemplatePreviewResponse)
def preview_receipt(
    req: TemplatePreviewRequest,
    _: UserProfile = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db_conn),
) -> TemplatePreviewResponse:
    campaign = campaign_service.get_campaign_or_404(conn, req.campaign_slug)
    rendered = template_service.render_receipt_preview(
        campaign_name=campaign["name"],
        template_source=req.template_source,
        sample_email=req.sample_email,
        sample_coupon_url=req.sample_coupon_url,
    )
    return TemplatePreviewResponse(rendered_html=rendered)
