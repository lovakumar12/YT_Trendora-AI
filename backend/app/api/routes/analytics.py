"""Analytics endpoints for Creator, Audience, Topics, and Aspect Sentiment."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_owned_analysis
from app.db.models import Analysis
from app.db.session import get_db
from app.schemas.analytics import AnalyticsDashboardOut
from app.services.analytics_service import build_analytics_dashboard

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}", tags=["analytics"])


@router.get("/analytics", response_model=AnalyticsDashboardOut)
def get_analysis_analytics(
    analysis: Analysis = Depends(get_owned_analysis),
    db: Session = Depends(get_db),
):
    return build_analytics_dashboard(db, analysis)
