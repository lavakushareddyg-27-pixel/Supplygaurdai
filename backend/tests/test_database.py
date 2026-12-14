from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import check_database_connection, create_database_engine, get_database_url
from backend.models import Inventory, Product, PurchaseOrder, PurchaseOrderItem, Supplier, SupplierProduct, SupplierQuotation
from backend.seed import seed_database


ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
SEED_COUNTS = {
    "users": 1,
    "suppliers": 2,
    "products": 3,
    "supplier_products": 3,
    "supplier_quotations": 3,
    "inventory": 3,
    "inventory_transactions": 3,
    "purchase_orders": 2,
    "purchase_order_items": 3,
    "order_status_events": 2,
}
EMPTY_TABLES = {"order_receipts", "order_receipt_items", "auth_sessions", "disruption_reviews", "negotiations", "source_documents", "signal_intake"}


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = URL.create("sqlite+pysqlite", database=str(tmp_path / "supplyguard.db"))
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    engine = create_database_engine()
    try:
        yield engine, config
    finally:
        engine.dispose()


def test_database_url_selects_psycopg(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/supplyguard")
    assert get_database_url().drivername == "postgresql+psycopg"


def test_migration_and_connectivity(database):
    engine, config = database
    check_database_connection(engine)
    with engine.connect() as connection:
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0009"
    assert set(inspect(engine).get_table_names()) == {*SEED_COUNTS, *EMPTY_TABLES, "alembic_version"}
    assert "ix_purchase_orders_supplier_ordered_on" in {
        index["name"] for index in inspect(engine).get_indexes("purchase_orders")
    }
    command.check(config)


def test_migration_can_downgrade_and_upgrade(database):
    engine, config = database
    seed_database(engine)
    command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    command.upgrade(config, "head")
    assert seed_database(engine) == SEED_COUNTS


def test_seed_is_idempotent_and_preserves_existing_values(database):
    engine, _ = database
    assert seed_database(engine) == SEED_COUNTS
    with Session(engine) as session, session.begin():
        supplier = session.execute(select(Supplier).filter_by(code="SYN-SUP-NORTH")).scalar_one()
        supplier.name = "Synthetic supplier edited locally"

    assert seed_database(engine) == dict.fromkeys(SEED_COUNTS, 0)
    with engine.connect() as connection:
        assert {
            table.name: connection.scalar(select(func.count()).select_from(table))
            for table in Product.metadata.tables.values()
        } == {**SEED_COUNTS, **dict.fromkeys(EMPTY_TABLES, 0)}
    with Session(engine) as session:
        supplier = session.execute(select(Supplier).filter_by(code="SYN-SUP-NORTH")).scalar_one()
        assert supplier.name == "Synthetic supplier edited locally"


def test_data_persists_and_relationships_round_trip(database):
    engine, _ = database
    seed_database(engine)
    engine.dispose()
    with Session(engine) as session:
        order = session.execute(select(PurchaseOrder).filter_by(order_number="SYN-PO-001")).scalar_one()
        assert order.supplier.code == "SYN-SUP-NORTH"
        assert order.created_by.email == "synthetic.buyer@example.com"
        assert order.items[0].purchase_order is order
        assert order.items[0].product.sku == "SYN-PRD-BRACKET"
        assert order.items[0].unit_price == Decimal("12.3456")
        assert isinstance(order.items[0].unit_price, Decimal)
        assert isinstance(order.created_at, datetime)
        assert isinstance(order.updated_at, datetime)
        quote = session.execute(select(SupplierQuotation).filter_by(quote_number="SYN-QUOTE-BRACKET")).scalar_one()
        assert quote.supplier_product.supplier is order.supplier
        assert quote.supplier_product.product is order.items[0].product
        assert quote.unit_price == Decimal("12.3456")
        inventory = session.execute(
            select(Inventory).filter_by(product_id=order.items[0].product_id)
        ).scalar_one()
        assert inventory.product is order.items[0].product
        assert (inventory.on_hand, inventory.reserved) == (80, 10)


def test_foreign_key_rejects_missing_product(database):
    engine, _ = database
    with pytest.raises(IntegrityError, match="FOREIGN KEY"), Session(engine) as session, session.begin():
        session.add(Inventory(product_id=999, warehouse_code="SYN-WH-MISSING"))


def test_unique_supplier_product_pair(database):
    engine, _ = database
    seed_database(engine)
    with pytest.raises(IntegrityError, match="UNIQUE"), Session(engine) as session, session.begin():
        existing = session.scalars(select(SupplierProduct)).first()
        session.add(SupplierProduct(
            supplier_id=existing.supplier_id, product_id=existing.product_id, supplier_sku="SYN-DUPLICATE"
        ))


@pytest.mark.parametrize(
    ("model", "field", "value", "constraint"),
    [
        (Inventory, "reserved", 100_000, "ck_inventory_valid_reserved_quantity"),
        (PurchaseOrder, "status", "unknown", "ck_purchase_orders_valid_status"),
        (PurchaseOrderItem, "quantity", 0, "ck_purchase_order_items_positive_quantity"),
        (PurchaseOrderItem, "unit_price", Decimal("-0.01"), "ck_purchase_order_items_nonnegative_unit_price"),
        (SupplierQuotation, "valid_until", date(2025, 12, 31), "ck_supplier_quotations_validity_dates"),
        (SupplierQuotation, "currency", "usd", "ck_supplier_quotations_currency_format"),
    ],
)
def test_check_constraints(database, model, field, value, constraint):
    engine, _ = database
    seed_database(engine)
    with pytest.raises(IntegrityError, match=constraint), Session(engine) as session, session.begin():
        record = session.scalars(select(model)).first()
        setattr(record, field, value)


def test_purchase_order_database_cascade(database):
    engine, _ = database
    seed_database(engine)
    with engine.begin() as connection:
        order_id = connection.execute(
            select(PurchaseOrder.id).filter_by(order_number="SYN-PO-001")
        ).scalar_one()
        connection.execute(delete(PurchaseOrder).where(PurchaseOrder.id == order_id))
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PurchaseOrderItem)) == 1
