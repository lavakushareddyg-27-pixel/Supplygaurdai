from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import Inventory, Product, PurchaseOrderItem, Supplier, SupplierProduct, SupplierQuotation
from backend.schemas.catalog import Input, ListQuery


SEARCH_FIELDS = {
    Supplier: ("name", "code", "contact_email"),
    Product: ("name", "sku", "unit_of_measure"),
    SupplierProduct: ("supplier_name", "supplier_code", "product_name", "product_sku", "supplier_sku"),
    SupplierQuotation: ("supplier_name", "supplier_code", "product_name", "product_sku", "supplier_sku",
                        "quote_number", "currency"),
}
CONFLICTS = {
    Supplier: "A supplier with this code already exists.",
    Product: "A product with this SKU already exists.",
    SupplierProduct: "This supplier already has this product or supplier SKU.",
    SupplierQuotation: "This quotation number already exists for this supplier product.",
}


def today():
    return datetime.now(UTC).date()


def catalog_rows(model):
    """One row per record, including stock across locations and related display fields."""
    stock = (
        select(func.sum(Inventory.on_hand - Inventory.reserved))
        .where(Inventory.product_id == Product.id, Inventory.is_active).scalar_subquery().label("available_quantity")
    )
    rows = select(*model.__table__.columns)
    states = [(model.is_active.is_(False), "inactive")]
    if model is Supplier:
        products = select(func.count()).select_from(SupplierProduct).where(
            SupplierProduct.supplier_id == Supplier.id, SupplierProduct.is_active
        )
        rows = rows.add_columns(products.scalar_subquery().label("product_count"))
    elif model is Product:
        suppliers = select(func.count()).select_from(SupplierProduct).where(
            SupplierProduct.product_id == Product.id, SupplierProduct.is_active
        )
        rows = rows.add_columns(stock, suppliers.scalar_subquery().label("supplier_count"))
    else:
        if model is SupplierQuotation:
            states.append((SupplierQuotation.valid_until < today(), "expired"))
            rows = rows.select_from(SupplierQuotation).join(
                SupplierProduct, SupplierProduct.id == SupplierQuotation.supplier_product_id
            ).add_columns(SupplierProduct.supplier_id, SupplierProduct.product_id,
                          SupplierProduct.supplier_sku, SupplierProduct.lead_time_days)
        else:
            rows = rows.select_from(SupplierProduct)
        rows = rows.join(Supplier, Supplier.id == SupplierProduct.supplier_id).join(
            Product, Product.id == SupplierProduct.product_id
        ).add_columns(
            Supplier.name.label("supplier_name"), Supplier.code.label("supplier_code"),
            Product.name.label("product_name"), Product.sku.label("product_sku"),
            Product.unit_of_measure, stock,
            func.coalesce(SupplierProduct.capacity, Supplier.capacity).label("effective_capacity"),
        )
    return rows.add_columns(case(*states, else_="active").label("status")).subquery()


def list_records(db: Session, model, query: ListQuery):
    rows = catalog_rows(model)
    if query.sort not in rows.c:
        raise HTTPException(422, "Choose a valid sort field.")
    conditions = []
    if query.status != "all":
        conditions.append(rows.c.status == query.status)
    if query.q:
        conditions.append(or_(*[
            func.lower(rows.c[field]).contains(query.q.lower(), autoescape=True)
            for field in SEARCH_FIELDS[model]
        ]))
    for field in ("supplier_id", "product_id", "supplier_product_id", "currency"):
        value = getattr(query, field, None)
        if value is not None:
            conditions.append(rows.c[field] == value)
    total = db.scalar(select(func.count()).select_from(rows).where(*conditions))
    column = rows.c[query.sort]
    ordering = column.desc() if query.direction == "desc" else column.asc()
    statement = (
        select(rows).where(*conditions).order_by(ordering.nulls_last(), rows.c.id)
        .offset((query.page - 1) * query.page_size).limit(query.page_size)
    )
    return {"items": db.execute(statement).mappings().all(), "total": total,
            "page": query.page, "page_size": query.page_size}


def get_record(db: Session, model, record_id: int):
    rows = catalog_rows(model)
    result = db.execute(select(rows).where(rows.c.id == record_id)).mappings().one_or_none()
    if result is None:
        raise HTTPException(404, "Record not found.")
    return result


def active_record(db: Session, model, record_id: int):
    row = db.get(model, record_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "The selected record does not exist.")
    if not row.is_active:
        raise HTTPException(409, "The selected record is inactive.")
    return row


def validate_capacity(db: Session, capacity: int | None, mapping_filter) -> None:
    if capacity is None:
        return
    larger_quote = (
        select(SupplierQuotation.id).join(SupplierProduct)
        .where(mapping_filter, SupplierQuotation.is_active,
               or_(SupplierQuotation.valid_until.is_(None), SupplierQuotation.valid_until >= today()),
               SupplierQuotation.minimum_quantity > capacity)
    )
    if db.scalar(larger_quote) is not None:
        raise HTTPException(409, "Capacity is below the minimum quantity of a current quotation.")


def validate_record(db: Session, record, changes: dict) -> None:
    if isinstance(record, Supplier):
        if record.id and record.capacity is not None:
            assigned = SupplierProduct.supplier_id == record.id
            if db.scalar(select(SupplierProduct.id).where(
                assigned, SupplierProduct.is_active, SupplierProduct.capacity > record.capacity
            )) is not None:
                raise HTTPException(409, "Reduce the linked product capacity before lowering supplier capacity.")
            validate_capacity(db, record.capacity, assigned)
    elif isinstance(record, Product):
        if record.id and "unit_of_measure" in changes:
            for table in (Inventory, PurchaseOrderItem, SupplierProduct):
                if db.scalar(select(table.id).where(table.product_id == record.id)) is not None:
                    raise HTTPException(409, "The unit is locked because the product has related records.")
    elif isinstance(record, SupplierProduct):
        supplier = active_record(db, Supplier, record.supplier_id)
        product = active_record(db, Product, record.product_id)
        if supplier.capacity and record.capacity and record.capacity > supplier.capacity:
            raise HTTPException(422, "Product capacity exceeds this supplier's per-order capacity.")
        if record.id:
            validate_capacity(db, record.capacity or supplier.capacity, SupplierProduct.id == record.id)
        record.is_synthetic = supplier.is_synthetic or product.is_synthetic
    else:
        mapping = active_record(db, SupplierProduct, record.supplier_product_id)
        supplier = active_record(db, Supplier, mapping.supplier_id)
        active_record(db, Product, mapping.product_id)
        capacity = mapping.capacity or supplier.capacity
        if capacity and record.minimum_quantity > capacity:
            raise HTTPException(422, "The minimum quantity exceeds the capacity for this product.")
        if record.quoted_on > today():
            raise HTTPException(422, "The quotation date cannot be in the future.")
        if record.valid_until and record.valid_until < max(today(), record.quoted_on):
            raise HTTPException(422, "Expiry must be today or later and on or after the quotation date.")
        record.is_synthetic = mapping.is_synthetic


def save_record(db: Session, model, payload: Input, record_id: int | None = None):
    if record_id is None:
        values = payload.model_dump()
        record = model(**values)
    else:
        record = active_record(db, model, record_id)
        values = {key: value for key, value in payload.model_dump(exclude_unset=True).items()
                  if getattr(record, key) != value}
        for key, value in values.items():
            setattr(record, key, value)
    with db.no_autoflush:
        # The previous schema accepted mixed-case codes. Preserve those rows and reserve their keys.
        for field in ("code", "sku"):
            if field in values:
                duplicate = select(model.id).where(
                    func.upper(func.trim(getattr(model, field))) == values[field], model.id != record_id
                )
                if db.scalar(duplicate) is not None:
                    raise HTTPException(409, CONFLICTS[model])
        validate_record(db, record, values)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, CONFLICTS[model]) from None
    return get_record(db, model, record.id)


def deactivate(db: Session, model, record_id: int) -> None:
    record = db.get(model, record_id, with_for_update=True)
    if record is None:
        raise HTTPException(404, "Record not found.")
    if not record.is_active:
        return
    record.is_active = False
    # Close dependent offers atomically while retaining inventory and order history.
    if model is not SupplierQuotation:
        if model is SupplierProduct:
            linked = SupplierQuotation.supplier_product_id == record_id
        else:
            parent = SupplierProduct.supplier_id if model is Supplier else SupplierProduct.product_id
            db.execute(update(SupplierProduct).where(parent == record_id, SupplierProduct.is_active)
                       .values(is_active=False))
            ids = select(SupplierProduct.id).where(parent == record_id)
            linked = SupplierQuotation.supplier_product_id.in_(ids)
        db.execute(update(SupplierQuotation).where(linked, SupplierQuotation.is_active)
                   .values(is_active=False))
    db.commit()
