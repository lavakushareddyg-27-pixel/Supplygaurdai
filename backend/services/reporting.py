"""Read-only operational projections shared by the dashboard and report exports."""
from collections import Counter, defaultdict
from datetime import UTC
from decimal import Decimal

from sqlalchemy import select

from backend.models import DisruptionReview, Inventory, Negotiation, PurchaseOrder, Supplier
from backend.services import disruptions, inventory, orders


def origin(synthetic):
    return "Synthetic" if synthetic else "Operational"


def timestamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def inventory_rows(db):
    query = inventory.STOCK.where(Inventory.is_active).order_by(Inventory.id)
    for row in db.execute(query).mappings():
        yield {"SKU": row.sku, "Product": row.product_name, "Warehouse": row.warehouse_code,
               "Risk": row.risk.title(), "Available": row.available, "Reserved": row.reserved,
               "On hand": row.on_hand, "Unit": row.unit_of_measure, "Source": origin(row.is_synthetic)}


def supplier_rows(db):
    for row in db.scalars(select(Supplier).order_by(Supplier.code)):
        yield {"Code": row.code, "Supplier": row.name, "Status": "Active" if row.is_active else "Inactive",
               "Capacity": row.capacity, "Source": origin(row.is_synthetic)}


def order_rows(db):
    query = orders.order_query().where(~PurchaseOrder.is_archived).order_by(PurchaseOrder.id.desc())
    for record in db.scalars(query):
        row = orders.view(record)
        schedule = None
        if row["status"] in orders.OPEN:
            schedule = "Overdue" if row["overdue"] else "Scheduled" if row["expected_delivery"] else "No due date"
        yield {"Order": row["order_number"], "Supplier": row["supplier"],
               "Status": row["status"].replace("_", " ").capitalize(), "Schedule": schedule,
               "Total": row["total"], "Currency": row["currency"], "Ordered": row["ordered_on"],
               "Due": row["expected_delivery"], "Delivered": row["actual_delivery"],
               "Source": origin(row["is_synthetic"])}


def disruption_rows(db):
    decisions = dict(db.execute(select(DisruptionReview.fingerprint, DisruptionReview.decision)).all())
    for case in disruptions.detect(db):
        yield {"Signal": case["kind"], "Priority": case["priority"], "Reference": case["title"],
               "Location / supplier": case["location"],
               "Review": decisions.get(disruptions.fingerprint(case), "Unreviewed").capitalize(),
               "Source": origin(case["synthetic"])}


def negotiation_rows(db):
    for row in db.scalars(select(Negotiation).order_by(Negotiation.id.desc())):
        facts = row.evidence
        yield {"Draft": row.id, "Created (UTC)": timestamp(row.created_at), "Decision": row.decision.capitalize(),
               "Supplier": facts["offer"]["supplier"], "Product": facts["product"], "Units": facts["units"],
               "Source": origin(facts["synthetic"])}


def activity_rows(db):
    for row in db.scalars(select(DisruptionReview).order_by(DisruptionReview.id.desc())):
        for step in row.analysis["steps"]:
            yield {"Recorded (UTC)": timestamp(row.created_at), "Workflow": "Disruption review",
                   "Record": row.id, "Agent": step["agent"], "Provider": step["provider"],
                   "Source": origin(row.evidence["synthetic"])}
    for row in db.scalars(select(Negotiation).order_by(Negotiation.id.desc())):
        yield {"Recorded (UTC)": timestamp(row.created_at), "Workflow": "Negotiation",
               "Record": row.id, "Agent": "Negotiation", "Provider": row.proposal["provider"],
               "Source": origin(row.evidence["synthetic"])}


REPORTS = {
    "inventory": (inventory_rows, "Risk"),
    "suppliers": (supplier_rows, "Status"),
    "orders": (order_rows, "Status"),
    "disruptions": (disruption_rows, "Signal"),
    "negotiations": (negotiation_rows, "Decision"),
    "agent-activity": (activity_rows, "Provider"),
}


def records(db, section, source, analyst):
    generate, _ = REPORTS[section]
    rows = [r for r in generate(db) if source == "all" or r["Source"].lower() == source]
    if section == "negotiations" and analyst:
        counts = Counter((r["Decision"], r["Source"]) for r in rows)
        return [{"Decision": key, "Drafts": n, "Source": label} for (key, label), n in counts.items()]
    if section == "agent-activity":
        rows.sort(key=lambda row: row["Recorded (UTC)"], reverse=True)
    return rows


def summary(db, source):
    panels = {}
    amounts = defaultdict(Decimal)
    schedule = Counter()
    for section, (_, field) in REPORTS.items():
        rows = records(db, section, source, False)
        panels[section] = dict(total=len(rows), synthetic=sum(r["Source"] == "Synthetic" for r in rows),
                               counts=Counter(r[field] for r in rows))
        if section == "orders":
            for row in rows:
                if row["Schedule"]:
                    schedule[row["Schedule"]] += 1
                    amounts[row["Currency"]] += Decimal(row["Total"])
    return dict(panels=panels, schedule=schedule, open_values={k: format(v, ".4f") for k, v in amounts.items()})
