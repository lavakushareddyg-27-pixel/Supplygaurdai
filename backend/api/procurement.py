from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select

from backend.api.disruptions import Manager, current
from backend.auth.routes import Database, check_origin
from backend.models import Inventory, Product, Supplier, SupplierProduct, SupplierQuotation
from backend.optimization.sourcing import SearchLimit, allocate
from backend.schemas.catalog import CurrencyCode, Input, Quantity
from backend.schemas.inventory import Warehouse
from backend.schemas.orders import OrderCreate
from backend.services import inventory, orders
from backend.services.disruptions import fingerprint


router = APIRouter(prefix="/api/v1/procurement", tags=["Procurement"], dependencies=[Depends(check_origin)])
Key = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


class RequestPlan(Input):
    product_id: Quantity
    quantity: Quantity
    currency: CurrencyCode
    objective: Literal["cost", "fastest"] = "cost"
    deadline: date | None = None
    exclude_supplier_id: Quantity | None = None
    case: Key | None = None


class DraftRequest(Input):
    request: RequestPlan
    signature: Key
    warehouse_code: Warehouse
    reference: str = Field(pattern="^[a-zA-Z0-9_-]{1,40}$")


def source(db, key):
    if not key:
        return {}
    case = current(db, key)
    if case["source"] == "orders":
        order = orders.read(db, case["source_id"])
        return dict(title=order.order_number, supplier_id=order.supplier_id, currency=order.currency,
                    warehouse=order.warehouse_code,
                    quantities={line.product_id: line.quantity - line.received_quantity for line in order.items
                                if line.quantity > line.received_quantity})
    balance = db.get(Inventory, case["source_id"])
    return dict(title=case["title"], warehouse=balance.warehouse_code, quantities={balance.product_id: None})


@router.get("")
def options(db: Database, user: Manager, case: Annotated[str | None, Query(pattern="^[a-f0-9]{64}$")] = None):
    context = source(db, case)
    products = select(Product).where(Product.is_active).order_by(Product.name, Product.id)
    if context:
        products = products.where(Product.id.in_(context["quantities"].keys()))
    return dict(context=context, today=inventory.today(),
                products=[dict(id=p.id, name=p.name, sku=p.sku, synthetic=p.is_synthetic,
                               unit=p.unit_of_measure) for p in db.scalars(products)],
                suppliers=[dict(id=s.id, name=s.name, synthetic=s.is_synthetic)
                           for s in db.scalars(select(Supplier).order_by(Supplier.name))])


def compare(db, body):
    day = inventory.today()
    context = source(db, body.case)
    product = db.get(Product, body.product_id)
    if not product or not product.is_active:
        raise HTTPException(422, "Select an active product.")
    if context and product.id not in context["quantities"]:
        raise HTTPException(409, "Select a product from this disruption.")
    if context.get("supplier_id"):
        if body.quantity > context["quantities"][product.id]:
            raise HTTPException(422, "Quantity exceeds the outstanding order line.")
        if body.exclude_supplier_id != context["supplier_id"]:
            raise HTTPException(422, "Exclude the original supplier for replacement sourcing.")
    if body.deadline and body.deadline < day:
        raise HTTPException(422, "Choose a delivery deadline today or later.")

    query = (select(Supplier, SupplierProduct, SupplierQuotation)
             .join(SupplierProduct, SupplierProduct.supplier_id == Supplier.id)
             .outerjoin(SupplierQuotation, SupplierQuotation.supplier_product_id == SupplierProduct.id)
             .where(SupplierProduct.product_id == product.id)
             .order_by(Supplier.id, SupplierQuotation.id))
    eligible, rejected = [], []
    for supplier, link, quote in db.execute(query):
        reasons = []
        if supplier.id == body.exclude_supplier_id:
            reasons.append("Original or excluded supplier")
        if not supplier.is_active or not link.is_active:
            reasons.append("Inactive supplier or mapping")
        if supplier.is_synthetic != product.is_synthetic or link.is_synthetic != product.is_synthetic:
            reasons.append("Different data source")
        capacity = min((v for v in (supplier.capacity, link.capacity) if v is not None), default=None)
        if capacity is None:
            reasons.append("Capacity missing")
        days = link.lead_time_days
        if days is None:
            reasons.append("Lead time missing")
        elif days > ((body.deadline or date.max) - day).days:
            reasons.append("Lead time exceeds delivery window")
        if quote is None:
            reasons.append("No quotation")
        else:
            if not quote.is_active or quote.is_synthetic != product.is_synthetic:
                reasons.append("Inactive or incompatible quote")
            if quote.quoted_on > day:
                reasons.append("Quotation not yet valid")
            if quote.valid_until and quote.valid_until < day:
                reasons.append("Quotation expired")
            if quote.currency != body.currency:
                reasons.append("Currency mismatch")
            if quote.unit_price <= 0:
                reasons.append("Invalid price")
            if quote.minimum_quantity > min(body.quantity, capacity or body.quantity):
                reasons.append("Minimum exceeds quantity or capacity")
        if reasons:
            rejected.append(dict(supplier=supplier.name, quote=quote.quote_number if quote else None,
                                 reasons=reasons))
            continue
        eligible.append(dict(supplier_id=supplier.id, supplier=supplier.name, quote_id=quote.id,
                             quote=quote.quote_number, minimum=quote.minimum_quantity, capacity=capacity,
                             price=format(quote.unit_price, ".4f"), days=days,
                             expires=quote.valid_until.isoformat() if quote.valid_until else None,
                             arrival=(day + timedelta(days=days)).isoformat()))
    eligible.sort(key=lambda o: (Decimal(o["price"]), o["days"], o["quote_id"]))
    try:
        plan = allocate(eligible, body.quantity, body.objective)
    except SearchLimit:
        raise HTTPException(422, "Too many price combinations. Narrow the delivery window.") from None
    signature = fingerprint([day.isoformat(), body.model_dump(mode="json"), plan, product.is_synthetic])
    # Negotiations also depend on competing quotes outside the selected allocation.
    offer_signature = fingerprint([signature, eligible, product.name, product.sku, product.unit_of_measure])
    return dict(plan=plan, signature=signature, offer_signature=offer_signature,
                eligible=eligible, rejected=rejected, as_of=day)


@router.post("/optimize")
def optimize(db: Database, user: Manager, body: RequestPlan):
    return compare(db, body)


@router.post("/drafts", status_code=201)
def drafts(db: Database, user: Manager, body: DraftRequest):
    created = []
    with inventory.atomic(db, "That reference is in use. Check Orders before retrying.", orders.STALE):
        result = compare(db, body.request)
        if not result["plan"] or result["signature"] != body.signature:
            raise HTTPException(409, "The plan changed. Compare suppliers again.")
        lines = sorted(result["plan"]["lines"], key=lambda line: line["supplier_id"])
        for index, line in enumerate(lines, 1):
            draft = OrderCreate(
                order_number=f"{body.reference}-{index}", supplier_id=line["supplier_id"],
                currency=body.request.currency, warehouse_code=body.warehouse_code,
                ordered_on=result["as_of"], expected_delivery=line["arrival"],
                items=[dict(product_id=body.request.product_id, quantity=line["units"],
                            quotation_id=line["quote_id"], unit_price=line["price"])],
            )
            order = orders.stage_draft(db, draft, user.id)
            created.append(dict(id=order.id, order_number=order.order_number))
    return created
