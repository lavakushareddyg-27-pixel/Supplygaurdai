from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import sqlite3

from fastapi import HTTPException
from sqlalchemy import case, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.models import Inventory, InventoryTransaction, Product, User
from backend.schemas.inventory import (
    MAX_UNITS, HistoryQuery, InventoryCreate, InventoryQuery, InventoryUpdate, InventoryView,
    MovementCreate, Search, TransactionView,
)


CONFLICT = "This balance changed. Refresh the inventory and review it before trying again."
SNAPSHOT = ("version", "on_hand", "reserved", "daily_demand", "demand_source", "safety_stock", "reorder_level")
AVAILABLE = Inventory.on_hand - Inventory.reserved
RISK = case(
    (Inventory.is_active.is_(False), "archived"),
    (AVAILABLE == 0, "out"),
    (AVAILABLE <= Inventory.safety_stock, "critical"),
    (AVAILABLE <= Inventory.reorder_level, "low"),
    (Inventory.safety_stock.is_(None) & Inventory.reorder_level.is_(None), "unassessed"),
    else_="healthy",
)
LOW = ("critical", "low", "out")
IDENTITY = (Product.name.label("product_name"), Product.sku, Product.unit_of_measure)
STOCK = select(*Inventory.__table__.columns, *IDENTITY, AVAILABLE.label("available"),
               RISK.label("risk")).join(Product, Product.id == Inventory.product_id)


def today() -> date:
    return datetime.now(UTC).date()


def projection(available: int, demand: Decimal | None, as_of: date):
    if not demand:
        return None, None
    days = Decimal(available) / demand
    # Calculate the calendar date from the unrounded ratio, even for fractional demand.
    offset = int(days.to_integral_value(rounding=ROUND_CEILING))
    stockout = as_of + timedelta(days=offset) if offset <= (date.max - as_of).days else None
    return days.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), stockout


def present(row, as_of: date) -> InventoryView:
    days, stockout = projection(row.available, row.daily_demand, as_of) if row.is_active else (None, None)
    return InventoryView(**row, coverage_days=days, estimated_stockout=stockout, low_stock=row.risk in LOW)


def get_stock(db: Session, stock_id: int) -> InventoryView:
    row = db.execute(STOCK.where(Inventory.id == stock_id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Inventory record not found.")
    return present(row, today())


def paginate(db: Session, statement, query: Search):
    if query.q:
        statement = statement.where(or_(*[
            func.lower(field).contains(query.q.lower(), autoescape=True)
            for field in (Product.name, Product.sku, Inventory.warehouse_code)
        ]))
    if query.warehouse_code:
        statement = statement.where(func.upper(Inventory.warehouse_code) == query.warehouse_code)
    if query.product_id:
        statement = statement.where(Inventory.product_id == query.product_id)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    results = db.execute(statement.offset((query.page - 1) * query.page_size).limit(query.page_size))
    return results.mappings().all(), dict(total=total, page=query.page, page_size=query.page_size)


def list_stock(db: Session, query: InventoryQuery):
    statement = STOCK.order_by(Product.name, Inventory.warehouse_code, Inventory.id)
    if query.status != "all":
        statement = statement.where(Inventory.is_active.is_(query.status == "active"))
    if query.risk:
        statement = statement.where(RISK.in_(LOW) if query.risk == "alert" else RISK == query.risk)
    rows, pagination = paginate(db, statement, query)
    # Overview figures always refer to the whole active inventory, independent of filters.
    summary = db.execute(select(
        func.count(Inventory.id).label("active_records"),
        func.count(Inventory.warehouse_code.distinct()).label("warehouses"),
        func.count(case((RISK.in_(LOW), 1))).label("low_stock"),
        func.count(case((AVAILABLE == 0, 1))).label("out_of_stock"),
        func.count(case((Inventory.is_synthetic, 1))).label("synthetic_records"),
        func.count(case((RISK == "unassessed", 1))).label("unassessed"),
    ).where(Inventory.is_active)).mappings().one()
    as_of = today()
    return dict(items=[present(row, as_of) for row in rows], summary=summary, as_of=as_of, **pagination)


def history(db: Session, query: HistoryQuery, stock_id: int | None = None):
    event = InventoryTransaction
    statement = (
        select(*event.__table__.columns, *IDENTITY, Inventory.product_id, Inventory.warehouse_code,
               Inventory.is_synthetic, (event.on_hand - event.reserved).label("available"),
               User.display_name.label("actor_name"))
        .join(Inventory, event.inventory_id == Inventory.id)
        .join(Product, Inventory.product_id == Product.id)
        .outerjoin(User, event.actor_id == User.id)
        .order_by(event.id.desc())
    )
    if stock_id is not None:
        get_stock(db, stock_id)
        statement = statement.where(event.inventory_id == stock_id)
    if query.kind:
        statement = statement.where(event.kind == query.kind)
    rows, pagination = paginate(db, statement, query)
    return dict(items=[TransactionView(**row) for row in rows], **pagination)


@contextmanager
def atomic(db: Session, integrity_message="Duplicate product and warehouse, or conflicting inventory change.",
           conflict_message=CONFLICT):
    # The authentication dependency already opened the request transaction.
    try:
        yield
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, integrity_message) from None
    except OperationalError as error:
        db.rollback()
        code = getattr(error.orig, "sqlite_errorcode", 0)
        if code & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or getattr(
            error.orig, "sqlstate", None
        ) in ("40001", "40P01"):
            raise HTTPException(409, conflict_message) from None
        raise
    except Exception:
        db.rollback()
        raise


def validate(values: dict) -> None:
    if not 0 <= values["reserved"] <= values["on_hand"] <= MAX_UNITS:
        raise HTTPException(422, "Stock must be nonnegative, within range and cover all reservations.")
    if (values["daily_demand"] is None) != (values["demand_source"] is None):
        raise HTTPException(422, "Set daily demand and its source together, or clear both.")
    if values["is_synthetic"] and values["demand_source"] == "observed":
        raise HTTPException(422, "Use simulated demand for a synthetic product.")
    safety, reorder = values["safety_stock"], values["reorder_level"]
    if safety is not None and reorder is not None and safety > reorder:
        raise HTTPException(422, "Reorder level must be at least the safety stock.")


def log_change(db: Session, stock: InventoryView, actor: int, kind: str, before: InventoryView | None,
               note: str | None = None) -> None:
    db.execute(insert(InventoryTransaction).values(
        inventory_id=stock.id, actor_id=actor, kind=kind, note=note,
        on_hand_delta=stock.on_hand - (before.on_hand if before else 0),
        reserved_delta=stock.reserved - (before.reserved if before else 0),
        **{key: getattr(stock, key) for key in SNAPSHOT},
    ))


def create_stock(db: Session, payload: InventoryCreate, actor: int):
    with atomic(db):
        return create_stock_in_transaction(db, payload, actor)


def create_stock_in_transaction(db: Session, payload: InventoryCreate, actor: int):
    product = db.get(Product, payload.product_id, with_for_update=True)
    if product is None:
        raise HTTPException(404, "Product not found.")
    if not product.is_active:
        raise HTTPException(409, "Select an active product.")
    if db.scalar(select(Inventory.id).where(
        Inventory.product_id == product.id,
        func.upper(func.trim(Inventory.warehouse_code)) == payload.warehouse_code,
    )):
        raise HTTPException(409, "This product already has a record here. Check archived records too.")
    values = payload.model_dump()
    values["is_synthetic"] = product.is_synthetic
    validate(values)
    stock_id = db.scalar(insert(Inventory).values(**values).returning(Inventory.id))
    stock = get_stock(db, stock_id)
    log_change(db, stock, actor, "opening", None, "Opening balance")
    return stock


def change_stock(db: Session, stock_id: int, actor: int, expected_version: int,
                 payload: MovementCreate | InventoryUpdate | None = None):
    with atomic(db):
        return change_stock_in_transaction(db, stock_id, actor, expected_version, payload)


def change_stock_in_transaction(db: Session, stock_id: int, actor: int, expected_version: int,
                                payload: MovementCreate | InventoryUpdate | None = None):
    before = get_stock(db, stock_id)
    if before.version != expected_version:
        raise HTTPException(409, CONFLICT)
    restoring = isinstance(payload, InventoryUpdate) and payload.is_active is True
    if not before.is_active and not restoring:
        raise HTTPException(409, "Restore this inventory record first.")
    note = None
    if payload is None:
        if before.on_hand:
            raise HTTPException(409, "Release reservations and reduce stock to zero before archiving.")
        kind, changes = "archive", {"is_active": False}
    elif isinstance(payload, InventoryUpdate):
        changes = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
        if restoring:
            if before.is_active or not db.scalar(select(Product.is_active).where(Product.id == before.product_id)):
                raise HTTPException(409, "Only archived records for active products can be restored.")
        kind = "restore" if restoring else "planning"
    else:
        kind, quantity, note = payload.kind, payload.quantity, payload.note
        if kind in ("reservation", "release"):
            changes = {"reserved": before.reserved + (quantity if kind == "reservation" else -quantity)}
        else:
            changes = {"on_hand": before.on_hand + (-quantity if kind == "withdrawal" else quantity)}
    validate({**before.model_dump(), **changes})
    # Compare and swap on both engines. A stale request cannot overwrite a committed change.
    changed = db.scalar(update(Inventory).where(
        Inventory.id == stock_id, Inventory.version == expected_version,
    ).values(**changes, version=Inventory.version + 1).returning(Inventory.id))
    if changed is None:
        raise HTTPException(409, CONFLICT)
    after = get_stock(db, stock_id)
    log_change(db, after, actor, kind, before, note)
    return after
