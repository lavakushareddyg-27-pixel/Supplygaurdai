from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response

from backend.auth.routes import CurrentUser, Database, check_origin
from backend.models import Role
from backend.services import reporting

router = APIRouter(prefix="/api/v1", tags=["Reporting"], dependencies=[Depends(check_origin)])
Source = Literal["all", "synthetic", "operational"]
Section = Literal["inventory", "suppliers", "orders", "disruptions", "negotiations", "agent-activity"]


@router.get("/analytics")
def analytics(db: Database, user: CurrentUser, response: Response, source: Source = "all"):
    response.headers["Cache-Control"] = "private, no-store"
    return dict(generated_at=datetime.now(UTC), **reporting.summary(db, source))


@router.get("/reports")
def report(section: Section, db: Database, user: CurrentUser, response: Response, source: Source = "all"):
    response.headers["Cache-Control"] = "private, no-store"
    aggregated = section == "negotiations" and user.role == Role.ANALYST
    rows = reporting.records(db, section, source, aggregated)
    return dict(generated_at=datetime.now(UTC), aggregated=aggregated, rows=rows)
