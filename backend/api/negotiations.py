"""Buyer-only negotiation drafts, with revalidation at generation and review."""
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from sqlalchemy import select, update

from backend.agents import negotiation
from backend.api.disruptions import Decision, Manager
from backend.api.procurement import Key, RequestPlan, compare
from backend.auth.routes import Database, check_origin
from backend.models import Negotiation, Product
from backend.rag import retrieval
from backend.schemas.catalog import Input, Quantity
from backend.services.disruptions import fingerprint
from backend.services.inventory import atomic


router = APIRouter(prefix="/api/v1/negotiations", tags=["Negotiations"], dependencies=[Depends(check_origin)])
STALE = "Sourcing evidence changed. Compare suppliers again before negotiating."
Identifier = Annotated[int, Path(gt=0, le=2147483647)]


class ProposalInput(Input):
    request: RequestPlan
    offer_signature: Key
    quote_id: Quantity
    units: Quantity


def evidence(db, body):
    result = compare(db, body.request)
    if result["offer_signature"] != body.offer_signature:
        raise HTTPException(409, STALE)
    offers = result["eligible"]
    selected = next((q for q in offers if q["quote_id"] == body.quote_id), None)
    if not selected:
        raise HTTPException(422, "Select an eligible quotation.")
    if not selected["minimum"] <= body.units <= min(body.request.quantity, selected["capacity"]):
        raise HTTPException(422, "Check the minimum, requested quantity and supplier capacity.")
    competitors = [q for q in offers if q["supplier_id"] != selected["supplier_id"]
                   and q["minimum"] <= body.units <= q["capacity"]]
    product = db.get(Product, body.request.product_id)
    sources = retrieval.retrieve(retrieval.library(db), retrieval.PURCHASING, selected["supplier_id"],
                                 product.is_synthetic)
    return dict(**body.model_dump(mode="json"), offer=selected, competitors=competitors,
                product=product.name, sku=product.sku, unit=product.unit_of_measure,
                synthetic=product.is_synthetic, as_of=result["as_of"].isoformat(),
                **({"sources": sources} if sources else {}))


def lookup(db, proposal_id):
    row = db.get(Negotiation, proposal_id)
    if row is None:
        raise HTTPException(404, "Proposal not found.")
    return row


def validate_snapshot(db, row):
    body = ProposalInput.model_validate({k: row.evidence[k] for k in ProposalInput.model_fields})
    try:
        snapshot = evidence(db, body)
    except HTTPException as error:
        if error.status_code in (404, 409, 422):
            raise HTTPException(409, STALE) from None
        raise
    if fingerprint(snapshot) != row.fingerprint:
        raise HTTPException(409, STALE)


@router.get("")
def history(db: Database, user: Manager):
    rows = db.scalars(select(Negotiation).order_by(Negotiation.id.desc()).limit(100))
    return [dict(id=row.id, supplier=row.evidence["offer"]["supplier"], product=row.evidence["product"],
                 synthetic=row.evidence["synthetic"], decision=row.decision, created_at=row.created_at)
            for row in rows]


@router.get("/{proposal_id}")
def detail(proposal_id: Identifier, db: Database, user: Manager):
    row = lookup(db, proposal_id)
    try:
        validate_snapshot(db, row)
    except HTTPException as error:
        if error.status_code != 409:
            raise
        return {"current": False, "record": row}
    return {"current": True, "record": row}


@router.post("")
def generate(body: ProposalInput, db: Database, user: Manager, request: Request):
    snapshot = evidence(db, body)
    key = fingerprint(snapshot)
    previous = db.scalar(select(Negotiation).where(Negotiation.fingerprint == key))
    if previous:
        return previous
    db.rollback()
    proposal = negotiation.run(snapshot, request.app.state.settings)
    with atomic(db, "Proposal already saved. Refresh negotiations.", STALE):
        if fingerprint(evidence(db, body)) != key:
            raise HTTPException(409, STALE)
        row = Negotiation(fingerprint=key, evidence=snapshot, proposal=proposal, actor_id=user.id)
        db.add(row)
    return row


@router.post("/{proposal_id}/decision")
def decide(proposal_id: Identifier, body: Decision, db: Database, user: Manager):
    with atomic(db, conflict_message=STALE):
        row = lookup(db, proposal_id)
        validate_snapshot(db, row)
        result = db.execute(update(Negotiation).where(
            Negotiation.id == proposal_id, Negotiation.decision == "pending"
        ).values(decision=body.decision, reviewer_id=user.id, reviewed_at=datetime.now(UTC)))
        if result.rowcount != 1:
            raise HTTPException(409, "This proposal has already been reviewed.")
    return row
