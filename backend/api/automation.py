"""Bounded n8n operations and the authenticated manager inbox."""
from datetime import UTC, datetime
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.api.disruptions import Manager
from backend.auth.routes import Database, check_origin
from backend.llm import groq
from backend.models import DisruptionReview as Review, SignalIntake
from backend.services.disruptions import detect, fingerprint
from backend.services.inventory import atomic

router = APIRouter(prefix="/api/v1/automation", tags=["Automation"], dependencies=[Depends(check_origin)])


def process(db, operation):
    captured = notified = 0
    with atomic(db):
        keys = [fingerprint(case) for case in detect(db)]
        if operation in ("intake", "sync"):
            insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
            for key in keys:
                statement = insert(SignalIntake).values(fingerprint=key).on_conflict_do_nothing(
                    index_elements=["fingerprint"])
                captured += int(db.scalar(statement.returning(SignalIntake.fingerprint)) is not None)
        if operation in ("notify", "sync"):
            approved = select(Review).join(SignalIntake, SignalIntake.fingerprint == Review.fingerprint).where(
                Review.fingerprint.in_(keys), Review.decision == "approved", Review.reviewer_id.is_not(None),
                SignalIntake.notified_at.is_(None))
            for review in db.scalars(approved):
                change = update(SignalIntake).where(
                    SignalIntake.fingerprint == review.fingerprint, SignalIntake.notified_at.is_(None)
                ).values(review_id=review.id, notified_at=datetime.now(UTC))
                notified += db.execute(change).rowcount
    return dict(current=len(keys), captured=captured, notified=notified)


@router.post("/jobs/{operation}")
def job(operation: Literal["intake", "notify"], request: Request, db: Database):
    token = request.app.state.settings.automation_token
    if len(token) < 32:
        raise HTTPException(503, "Automation is disabled.")
    supplied = request.headers.get("authorization", "")
    if not compare_digest(supplied.encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, "Invalid automation credential.")
    result = process(db, operation)
    request.app.state.last_jobs[operation] = datetime.now(UTC)
    return result


@router.post("/sync")
def sync(db: Database, user: Manager):
    return process(db, "sync")


@router.post("/probe")
def check_provider(request: Request, user: Manager):
    return {"status": groq.probe(request.app.state.settings)}


@router.get("")
def inbox(request: Request, db: Database, user: Manager):
    settings = request.app.state.settings
    alerts = db.execute(select(SignalIntake, Review).join(Review, SignalIntake.review_id == Review.id)
                        .where(Review.decision == "approved")
                        .order_by(SignalIntake.notified_at.desc(), Review.id.desc()).limit(50))
    current = {fingerprint(case) for case in detect(db)}
    return dict(model=settings.groq_model, configured=bool(settings.provider_key),
                database=db.get_bind().dialect.name, last_jobs=request.app.state.last_jobs.copy(),
                jobs_enabled=len(settings.automation_token) >= 32, notifications=[
                    dict(id=row.review_id, title=review.evidence["title"], kind=review.evidence["kind"],
                         synthetic=review.evidence["synthetic"], current=row.fingerprint in current,
                         notified_at=row.notified_at, reviewer=review.reviewer_id)
                    for row, review in alerts
                ])
