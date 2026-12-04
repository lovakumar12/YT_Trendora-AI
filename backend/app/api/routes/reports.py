"""Stateless PDF and CSV report generation & download endpoints."""

from typing import Literal
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_analysis
from app.db.models import Analysis, Report, User
from app.db.session import get_db
from app.schemas.analytics import ReportOut
from app.services.report_service import generate_csv_report, generate_pdf_report

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}/reports", tags=["reports"])


@router.get("", response_model=list[ReportOut])
def list_reports(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Report)
        .where(Report.analysis_id == analysis.id)
        .order_by(Report.created_at.desc())
    ).all()
    return [ReportOut.model_validate(r) for r in rows]


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    format: Literal["pdf", "csv"] = Query(default="pdf"),
    analysis: Analysis = Depends(get_owned_analysis),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if format == "csv":
        report = generate_csv_report(db, analysis, current_user.id)
    else:
        report = generate_pdf_report(db, analysis, current_user.id)
    return ReportOut.model_validate(report)


@router.get("/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    report = db.scalar(
        select(Report).where(Report.id == report_id, Report.analysis_id == analysis.id)
    )
    if report is None or report.content_bytes is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    return Response(
        content=report.content_bytes,
        media_type=report.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{report.filename}"',
        },
    )
