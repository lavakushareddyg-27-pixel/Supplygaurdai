"""Current operational signals. Historical SCMS rows never enter this query."""
from collections import defaultdict
from hashlib import sha256
import json

from sqlalchemy import select

from backend.models import Inventory, PurchaseOrder
from backend.rag import retrieval
from backend.services import inventory, orders


def fingerprint(evidence):
    return sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()


def detect(db):
    day = inventory.today()
    cases = []
    documents = retrieval.library(db)
    order_suppliers = {}
    incoming = defaultdict(list)
    active = orders.order_query().where(
        PurchaseOrder.workflow_status.in_(orders.OPEN), ~PurchaseOrder.is_archived
    ).order_by(PurchaseOrder.id)
    for order in db.scalars(active):
        due = order.expected_delivery
        outstanding = [line for line in order.items if line.quantity > line.received_quantity]
        if order.warehouse_code and due:
            for line in outstanding:
                key = (line.product_id, order.warehouse_code.upper(), order.is_synthetic)
                incoming[key].append((due, order.id, line.quantity - line.received_quantity))
        if due and due >= day and order.warehouse_code:
            continue
        late = bool(due and due < day)
        order_suppliers[order.id] = order.supplier_id
        gaps = []
        if not due:
            gaps.append("Delivery date missing")
        if not order.warehouse_code:
            gaps.append("Warehouse missing")
        cases.append(dict(
            source="orders", source_id=order.id, version=order.version,
            title=order.order_number, location=order.supplier.name, synthetic=order.is_synthetic,
            kind="Overdue delivery" if late else "Incomplete schedule",
            priority="High" if late else "Review", gaps=gaps,
            evidence=[f"Order #{order.id} · {order.workflow_status.replace('_', ' ')}",
                      f"{len(outstanding)} outstanding lines"] + ([f"Due {due.isoformat()}"] if due else []),
            facts=dict(days_overdue=(day - due).days if due else None,
                       outstanding_lines=len(outstanding), status=order.workflow_status),
        ))

    for row in db.execute(inventory.STOCK.where(Inventory.is_active)).mappings():
        stock = inventory.present(row, day)
        key = (stock.product_id, stock.warehouse_code.upper(), stock.is_synthetic)
        delivery = min((entry for entry in incoming[key] if entry[0] >= day), default=None)
        gap = bool(stock.estimated_stockout and delivery and stock.estimated_stockout < delivery[0])
        if not stock.low_stock and not gap:
            continue
        kinds = {"out": "Out of stock", "critical": "Safety stock reached", "low": "Reorder level reached"}
        evidence = [f"Inventory #{stock.id} · {stock.available} available · {stock.reserved} reserved"]
        gaps = []
        if stock.safety_stock is not None:
            evidence.append(f"Safety stock {stock.safety_stock}")
        if stock.reorder_level is not None:
            evidence.append(f"Reorder level {stock.reorder_level}")
        if stock.estimated_stockout:
            evidence.append(f"Estimated stockout {stock.estimated_stockout} · {stock.demand_source} demand")
        elif stock.daily_demand is None:
            gaps.append("Daily demand missing")
        else:
            evidence.append(f"Daily demand {stock.daily_demand} · {stock.demand_source}")
        if delivery:
            evidence.append(f"Next delivery · Order #{delivery[1]} · {delivery[2]} units due {delivery[0]}")
        else:
            gaps.append("No upcoming delivery recorded for this warehouse")
        cases.append(dict(
            source="inventory", source_id=stock.id, version=stock.version,
            title=stock.product_name, location=stock.warehouse_code, synthetic=stock.is_synthetic,
            kind=kinds.get(stock.risk, "Stockout before delivery"),
            priority="High" if gap or stock.risk in ("out", "critical") else "Review",
            evidence=evidence, gaps=gaps,
            facts=dict(stock_status=stock.risk, simulated_demand=stock.demand_source == "simulated",
                       stockout_before_delivery=gap, scheduled_inbound=bool(delivery)),
        ))
    for case in cases:
        is_order = case["source"] == "orders"
        query = retrieval.DELIVERY if is_order else "inventory stock stockout safety reorder procurement replenishment"
        supplier = order_suppliers.get(case["source_id"]) if is_order else None
        sources = retrieval.retrieve(documents, query + " " + case["kind"], supplier, case["synthetic"])
        if sources:
            case["sources"] = sources
    return sorted(cases, key=lambda case: (case["priority"], case["source"], case["source_id"]))
