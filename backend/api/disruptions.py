from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from backend.agents import disruptions
from backend.auth.routes import CurrentUser, Database, SessionInfo, check_origin
from backend.models import DisruptionReview as Review, Role
from backend.services.disruptions import detect, fingerprint
from backend.services.inventory import atomic

router = APIRouter(prefix="/api/v1/disruptions", tags=["Disruptions"], dependencies=[Depends(check_origin)])
STALE = "Evidence changed. Refresh disruptions before proceeding."


class AnalysisRequest(BaseModel):
    fingerprint: str = Field(pattern="^[a-f0-9]{64}$")


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]


def require_manager(user: CurrentUser):
    if user.role not in (Role.ADMINISTRATOR, Role.PROCUREMENT_MANAGER):
        raise HTTPException(403, "Procurement manager or administrator access required.")
    return user


Manager = Annotated[SessionInfo, Depends(require_manager)]


def current(db, key):
    for case in detect(db):
        if fingerprint(case) == key:
            return case
    raise HTTPException(409, STALE)


def visible(case, review, user):
    if not case.get("sources") or user.role != Role.ANALYST:
        return case, review
    public = {key: value for key, value in case.items() if key != "sources"}
    if not review:
        return public, None
    return public, dict(id=review.id, fingerprint=review.fingerprint, decision=review.decision,
                        created_at=review.created_at, actor_id=review.actor_id, reviewer_id=review.reviewer_id,
                        reviewed_at=review.reviewed_at, evidence=public, analysis={"steps": []})


@router.get("")
def index(db: Database, user: CurrentUser):
    cases = {fingerprint(case): case for case in detect(db)}
    reviews = {row.fingerprint: row for row in db.scalars(
        select(Review).where(Review.fingerprint.in_(cases.keys())))}
    results = []
    for key, case in cases.items():
        evidence, review = visible(case, reviews.get(key), user)
        results.append({"fingerprint": key, **evidence, "review": review})
    return results


@router.get("/activity")
def activity(db: Database, user: CurrentUser):
    keys = {fingerprint(case) for case in detect(db)}
    rows = db.scalars(select(Review).order_by(Review.id.desc()).limit(100))
    return [{"current": row.fingerprint in keys, "review": visible(row.evidence, row, user)[1]} for row in rows]


@router.post("/analyze")
def analyze(body: AnalysisRequest, db: Database, user: Manager, request: Request):
    case = current(db, body.fingerprint)
    query = select(Review).where(Review.fingerprint == body.fingerprint)
    existing = db.scalar(query)
    if existing:
        return existing
    db.rollback()
    analysis = disruptions.run(case, request.app.state.settings)
    with atomic(db, "Analysis already saved. Refresh the list.", STALE):
        current(db, body.fingerprint)
        row = Review(actor_id=user.id, fingerprint=body.fingerprint, evidence=case, analysis=analysis)
        db.add(row)
    return row


@router.post("/{review_id}/decision")
def decide(review_id: int, body: Decision, db: Database, user: Manager):
    with atomic(db, conflict_message=STALE):
        row = db.get(Review, review_id)
        if row is None:
            raise HTTPException(404, "Review not found.")
        current(db, row.fingerprint)
        changed = db.execute(update(Review).where(Review.id == review_id, Review.decision == "pending")
                             .values(decision=body.decision, reviewed_at=datetime.now(UTC), reviewer_id=user.id))
        if changed.rowcount != 1:
            raise HTTPException(409, "A decision has already been recorded.")
    return row
