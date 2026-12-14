from statistics import median

from sqlalchemy import select

from backend.llm import groq
from backend.models import PurchaseOrder
from backend.rag import retrieval
from backend.services import orders
from backend.services.inventory import today


def review(db, order_id, version, settings):
    order = orders.read(db, order_id)
    if order.version != version:
        orders.fail(orders.STALE, 409)
    if order.is_archived or order.workflow_status not in ("draft", *orders.OPEN):
        orders.fail("Only active drafts and open orders can be reviewed.", 409)

    prior = db.execute(select(PurchaseOrder.ordered_on, PurchaseOrder.actual_delivery).where(
        PurchaseOrder.supplier_id == order.supplier_id,
        PurchaseOrder.is_synthetic == order.is_synthetic,
        PurchaseOrder.workflow_status == "delivered",
        PurchaseOrder.actual_delivery < order.ordered_on,
        PurchaseOrder.actual_delivery >= PurchaseOrder.ordered_on,
        ~PurchaseOrder.is_archived,
    ))
    durations = [(end - start).days for start, end in prior]
    typical = median(durations) if len(durations) >= 3 else None
    due = order.expected_delivery
    window = (due - order.ordered_on).days if due else None
    remaining = (due - today()).days if due else None
    flags = []
    if due is None:
        flags.append("Delivery date missing")
    elif remaining < 0:
        flags.append("Draft date has passed" if order.workflow_status == "draft" else "Delivery overdue")
    elif remaining == 0:
        flags.append("Scheduled for today")
    if typical is not None and window is not None and window < typical:
        flags.append("Delivery window shorter than supplier median")

    facts = dict(status=order.workflow_status, synthetic=order.is_synthetic, flags=flags,
                 days_until_due=remaining, planned_days=window, prior_orders=len(durations),
                 supplier_median_days=typical)
    sources = retrieval.retrieve(retrieval.library(db), retrieval.DELIVERY + " " + " ".join(flags),
                                 order.supplier_id, order.is_synthetic)
    # Release the database connection before waiting for the external service.
    db.close()
    note = groq.explain(settings, {**facts, **retrieval.context(sources)}) if settings.provider_key else None
    return {**facts, "sources": sources, "advice": note, "provider": "groq" if note else (
        "unavailable" if settings.provider_key else "disabled"
    )}
