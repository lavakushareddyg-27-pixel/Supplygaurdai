from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import joinedload, selectinload

from backend.models import (
    Inventory, InventoryTransaction, OrderReceipt, OrderReceiptItem, OrderStatusEvent,
    Product, PurchaseOrder as Order, PurchaseOrderItem as Item, Supplier, SupplierProduct, SupplierQuotation,
)
from backend.schemas.inventory import InventoryCreate, MovementCreate
from backend.services.inventory import atomic, change_stock_in_transaction, create_stock_in_transaction, today


OPEN = ("confirmed", "shipped", "partially_delivered")
TRANSITIONS = {"draft": ("confirmed", "cancelled"), "confirmed": ("shipped", "cancelled")}
STALE = "This order changed. Refresh it before trying again."


def fail(message, code=422):
    raise HTTPException(code, message)


def total(lines):
    return format(sum((line.quantity * line.unit_price for line in lines), Decimal("0")), ".4f")


def line_view(item):
    return dict(id=item.id, line_number=item.line_number, product_id=item.product_id,
                product_name=item.product.name, sku=item.product.sku, quotation_id=item.quotation_id,
                quantity=item.quantity, received_quantity=item.received_quantity,
                unit_price=format(item.unit_price, ".4f"), subtotal=total([item]))


def view(order):
    return dict(
        id=order.id, order_number=order.order_number, supplier_id=order.supplier_id, supplier=order.supplier.name,
        currency=order.currency, ordered_on=order.ordered_on, expected_delivery=order.expected_delivery,
        actual_delivery=order.actual_delivery, warehouse_code=order.warehouse_code,
        status=order.workflow_status, version=order.version, is_synthetic=order.is_synthetic,
        is_archived=order.is_archived, total=total(order.items), item_count=len(order.items),
        overdue=bool(order.workflow_status in OPEN and order.expected_delivery and order.expected_delivery < today()),
    )


def order_query():
    return select(Order).options(joinedload(Order.supplier), selectinload(Order.items))


def read(db, order_id):
    order = db.scalar(order_query().where(Order.id == order_id))
    if order is None:
        fail("Purchase order not found.", 404)
    return order


def list_orders(db, query):
    columns = {
        "order_number": Order.order_number, "supplier": Supplier.name, "ordered_on": Order.ordered_on,
        "expected_delivery": Order.expected_delivery, "status": Order.workflow_status,
    }
    stmt = order_query().join(Supplier, Order.supplier_id == Supplier.id).where(Order.is_archived == query.archived)
    if query.status:
        stmt = stmt.where(Order.workflow_status == query.status)
    if query.supplier_id:
        stmt = stmt.where(Order.supplier_id == query.supplier_id)
    if query.overdue is not None:
        overdue = Order.workflow_status.in_(OPEN) & Order.expected_delivery.is_not(None) & (Order.expected_delivery < today())
        stmt = stmt.where(overdue if query.overdue else ~overdue)
    if query.q:
        match = lambda column: func.lower(column).contains(query.q.lower(), autoescape=True)
        stmt = stmt.where(or_(match(Order.order_number), match(Supplier.name), match(Order.warehouse_code),
                              Order.items.any(Item.product.has(or_(match(Product.name), match(Product.sku))))))
    count = db.scalar(select(func.count()).select_from(stmt.subquery()))
    column = columns[query.sort]
    direction = column.desc() if query.direction == "desc" else column.asc()
    rows = db.scalars(stmt.order_by(direction.nulls_last(), Order.id)
                      .offset((query.page - 1) * query.page_size).limit(query.page_size))
    return dict(items=[view(row) for row in rows], total=count, page=query.page, page_size=query.page_size)


def details(db, order_id):
    order = read(db, order_id)
    events = db.scalars(select(OrderStatusEvent).where(OrderStatusEvent.order_id == order_id)
                        .order_by(OrderStatusEvent.id.desc()))
    receipts = db.scalars(select(OrderReceipt).where(OrderReceipt.order_id == order_id)
                          .order_by(OrderReceipt.id.desc())).all()
    lines = db.scalars(select(OrderReceiptItem).join(OrderReceipt)
                       .where(OrderReceipt.order_id == order_id).order_by(OrderReceiptItem.id)).all()
    by_receipt = {}
    for line in lines:
        by_receipt.setdefault(line.receipt_id, []).append(dict(
            item_id=line.item_id, quantity=line.quantity, inventory_transaction_id=line.inventory_transaction_id))
    return dict(
        **view(order), items=[line_view(line) for line in order.items],
        status_history=[dict(id=e.id, status=e.status, actor_id=e.actor_id, note=e.note, created_at=e.created_at)
                        for e in events],
        receipts=[dict(id=r.id, reference=r.reference, delivered_on=r.delivered_on, actor_id=r.actor_id,
                       warehouse_code=r.warehouse_code, items=by_receipt.get(r.id, [])) for r in receipts],
    )


def lock_order(db, order_id, version):
    # Reserve the document version before any line, status, or stock changes.
    changed = db.scalar(update(Order).where(Order.id == order_id, Order.version == version, ~Order.is_archived)
                        .values(version=Order.version + 1).returning(Order.id))
    order = read(db, order_id)
    if changed is None:
        fail("This order is archived." if order.is_archived else STALE, 409)
    return order


def event(db, order, actor, note=None):
    db.add(OrderStatusEvent(order_id=order.id, status=order.workflow_status, actor_id=actor, note=note))


def schedule(order):
    if order.ordered_on > today():
        fail("The order date cannot be in the future.")
    if order.expected_delivery is None or order.expected_delivery < order.ordered_on:
        fail("Set a delivery date on or after the order date.")
    if not order.warehouse_code:
        fail("Set the receiving warehouse.")


def validate_order(db, order, items):
    schedule(order)
    supplier = db.get(Supplier, order.supplier_id, with_for_update=True)
    if supplier is None or not supplier.is_active:
        fail("Select an active supplier.")
    if len(items) > 100 or len({line.product_id for line in items}) != len(items):
        fail("Use up to 100 lines with one line per product.")
    if supplier.capacity is not None and sum(line.quantity for line in items) > supplier.capacity:
        fail("The order exceeds the supplier's per-order capacity.")
    synthetic = supplier.is_synthetic
    product_sources = set()
    for line in sorted(items, key=lambda row: row.product_id):
        product = db.get(Product, line.product_id, with_for_update=True)
        if product is None or not product.is_active:
            fail("Select an active product.")
        product_sources.add(product.is_synthetic)
        link = db.scalar(select(SupplierProduct).where(
            SupplierProduct.supplier_id == supplier.id, SupplierProduct.product_id == product.id,
            SupplierProduct.is_active).with_for_update())
        if link is None:
            fail(f"{product.sku} has no active link to this supplier.")
        if link.capacity is not None and line.quantity > link.capacity:
            fail(f"{product.sku} exceeds its supplier-product capacity.")
        if link.lead_time_days is not None and (order.expected_delivery - order.ordered_on).days < link.lead_time_days:
            fail(f"The delivery date does not meet the lead time for {product.sku}.")
        if line.quotation_id:
            quote = db.get(SupplierQuotation, line.quotation_id, with_for_update=True)
            if (quote is None or not quote.is_active or quote.supplier_product_id != link.id
                    or quote.quoted_on > order.ordered_on
                    or (quote.valid_until is not None and quote.valid_until < today())):
                fail(f"Select a current compatible quotation for {product.sku}.")
            if quote.currency != order.currency or quote.unit_price != line.unit_price:
                fail("The quotation price and currency must match the order line.")
            if line.quantity < quote.minimum_quantity:
                fail(f"{product.sku} falls below the quoted minimum quantity.")
    if False in product_sources and (synthetic or True in product_sources):
        fail("Keep synthetic and operational order lines separate.")
    order.is_synthetic = synthetic or True in product_sources


def require_draft(order):
    if order.workflow_status != "draft":
        fail("Only draft orders can be edited.", 409)


def stage_draft(db, body, actor):
    order = Order(**body.model_dump(exclude={"items"}), created_by_id=actor, workflow_status="draft")
    order.items = [Item(**line.model_dump(), line_number=number) for number, line in enumerate(body.items, 1)]
    with db.no_autoflush:
        validate_order(db, order, order.items)
    db.add(order)
    db.flush()
    event(db, order, actor)
    return order


def create_order(db, body, actor):
    with atomic(db, "The order number already exists or conflicts with another write.", STALE):
        order = stage_draft(db, body, actor)
    return details(db, order.id)


def edit_order(db, order_id, body):
    values = body.model_dump(exclude_unset=True, exclude={"expected_version"})
    with atomic(db, "Duplicate order number or conflicting write.", STALE):
        order = lock_order(db, order_id, body.expected_version)
        if order.workflow_status == "draft":
            for field, value in values.items():
                setattr(order, field, value)
            with db.no_autoflush:
                validate_order(db, order, order.items)
        elif (order.workflow_status in ("confirmed", "shipped") and not order.warehouse_code
              and values.keys() == {"warehouse_code", "expected_delivery"}):
            order.warehouse_code = values["warehouse_code"]
            order.expected_delivery = values["expected_delivery"]
            schedule(order)
        else:
            require_draft(order)
    db.expire_all()
    return details(db, order_id)


def find_line(order, item_id):
    item = next((line for line in order.items if line.id == item_id), None)
    if item is None:
        fail("Order line not found.", 404)
    return item


def edit_line(db, order_id, version, item_id=None, payload=None):
    with atomic(db, "Conflicting order line change.", STALE):
        order = lock_order(db, order_id, version)
        require_draft(order)
        if item_id is None:
            item = Item(**payload.model_dump(exclude={"expected_version"}),
                        line_number=max((line.line_number for line in order.items), default=0) + 1)
            order.items.append(item)
        else:
            item = find_line(order, item_id)
            if payload is None:
                order.items.remove(item)
            else:
                for field, value in payload.model_dump(exclude_unset=True, exclude={"expected_version"}).items():
                    setattr(item, field, value)
        if payload is not None:
            with db.no_autoflush:
                validate_order(db, order, order.items)
        else:
            order.is_synthetic = order.supplier.is_synthetic or any(line.product.is_synthetic for line in order.items)
        db.flush()
        result = line_view(item) if payload is not None else None
    return result


def transition(db, order_id, body, actor):
    with atomic(db, "Conflicting order status change.", STALE):
        order = lock_order(db, order_id, body.expected_version)
        if body.status not in TRANSITIONS.get(order.workflow_status, ()):
            fail("This order status transition is not allowed.", 409)
        if body.status == "confirmed":
            if not order.items:
                fail("Add at least one order line before confirmation.")
            validate_order(db, order, order.items)
        if body.status == "shipped":
            schedule(order)
        order.workflow_status = body.status
        event(db, order, actor)
    db.expire_all()
    return details(db, order_id)


def archive(db, order_id, version, actor):
    with atomic(db, "Conflicting order archive.", STALE):
        order = lock_order(db, order_id, version)
        if order.workflow_status not in ("draft", "cancelled"):
            fail("Only draft or cancelled orders can be archived.", 409)
        order.is_archived = True
        event(db, order, actor, "Archived")


def post_stock(db, order, item, quantity, actor, reference):
    product = db.get(Product, item.product_id, with_for_update=True)
    if order.is_synthetic != product.is_synthetic:
        fail("This receipt would mix synthetic and operational stock.")
    balances = db.scalars(select(Inventory).where(
        Inventory.product_id == item.product_id,
        func.upper(func.trim(Inventory.warehouse_code)) == order.warehouse_code)).all()
    if len(balances) > 1:
        fail("Multiple stock rows match this warehouse. Resolve the warehouse codes first.", 409)
    if not balances:
        balance = create_stock_in_transaction(db, InventoryCreate(
            product_id=item.product_id, warehouse_code=order.warehouse_code), actor)
        stock_id, version, synthetic = balance.id, balance.version, balance.is_synthetic
    else:
        stock_id, version, synthetic = balances[0].id, balances[0].version, balances[0].is_synthetic
    if synthetic != order.is_synthetic:
        fail("This receipt would mix synthetic and operational stock.")
    stock = change_stock_in_transaction(db, stock_id, actor, version, MovementCreate(
        expected_version=version, kind="receipt", quantity=quantity,
        note=f"Order {order.order_number} · Receipt {reference}"))
    return db.scalar(select(InventoryTransaction.id).where(
        InventoryTransaction.inventory_id == stock.id, InventoryTransaction.version == stock.version))


def receive(db, order_id, body, actor):
    with atomic(db, "Duplicate receipt or conflicting stock change.", STALE):
        order = lock_order(db, order_id, body.expected_version)
        if db.scalar(select(OrderReceipt.id).where(
            OrderReceipt.order_id == order_id, OrderReceipt.reference == body.reference)):
            fail("This receipt reference is already recorded for the order.", 409)
        if order.workflow_status not in ("shipped", "partially_delivered"):
            fail("Only shipped or partially delivered orders can receive stock.", 409)
        if not order.warehouse_code or not order.ordered_on <= body.delivered_on <= today():
            fail("Set a destination warehouse and use a delivery date between the order date and today.")
        pending = []
        for line in body.items:
            item = find_line(order, line.item_id)
            if line.quantity > item.quantity - item.received_quantity:
                fail(f"Line {item.line_number} exceeds the outstanding quantity.")
            pending.append((item, line.quantity))
        receipt = OrderReceipt(order_id=order_id, actor_id=actor, reference=body.reference,
                               delivered_on=body.delivered_on, warehouse_code=order.warehouse_code)
        db.add(receipt)
        db.flush()
        for item, quantity in sorted(pending, key=lambda row: row[0].product_id):
            transaction_id = post_stock(db, order, item, quantity, actor, body.reference)
            item.received_quantity += quantity
            db.add(OrderReceiptItem(receipt_id=receipt.id, item_id=item.id, quantity=quantity,
                                    inventory_transaction_id=transaction_id))
        status = "delivered" if all(line.received_quantity == line.quantity for line in order.items) else "partially_delivered"
        if status == "delivered":
            order.actual_delivery = db.scalar(select(func.max(OrderReceipt.delivered_on))
                                              .where(OrderReceipt.order_id == order_id))
        if status != order.workflow_status:
            order.workflow_status = status
            event(db, order, actor)
    db.expire_all()
    return details(db, order_id)
