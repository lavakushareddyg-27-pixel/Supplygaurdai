"""Insert deterministic synthetic records for development databases."""

from datetime import date
from decimal import Decimal
import sys

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import create_database_engine
from backend.models import (
    Inventory,
    InventoryTransaction,
    OrderStatusEvent,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierProduct,
    SupplierQuotation,
    User,
)


def seed_database(engine: Engine) -> dict[str, int]:
    models = (
        User, Supplier, Product, SupplierProduct, SupplierQuotation,
        Inventory, InventoryTransaction, PurchaseOrder, PurchaseOrderItem, OrderStatusEvent,
    )
    counts = {model.__tablename__: 0 for model in models}
    insert = sqlite_insert if engine.dialect.name == "sqlite" else postgres_insert

    with Session(engine) as session, session.begin():
        def add(model, key, **fields) -> int:
            if model in (Supplier, Product, SupplierProduct, SupplierQuotation):
                fields["is_synthetic"] = True
            statement = (
                insert(model)
                .values(**key, **fields)
                .on_conflict_do_nothing(index_elements=list(key))
                .returning(model.id)
            )
            inserted_id = session.execute(statement).scalar_one_or_none()
            if inserted_id is None:
                return session.execute(select(model.id).filter_by(**key)).scalar_one()
            counts[model.__tablename__] += 1
            return inserted_id

        buyer = add(User, {"email": "synthetic.buyer@example.com"}, display_name="Synthetic Buyer")
        north = add(
            Supplier, {"code": "SYN-SUP-NORTH"}, name="Synthetic North Components",
            contact_email="synthetic.north@example.com",
        )
        west = add(
            Supplier, {"code": "SYN-SUP-WEST"}, name="Synthetic West Packaging",
            contact_email="synthetic.west@example.com",
        )
        bracket = add(Product, {"sku": "SYN-PRD-BRACKET"}, name="Synthetic Mounting Bracket")
        bolt = add(Product, {"sku": "SYN-PRD-BOLT"}, name="Synthetic Assembly Bolt")
        carton = add(Product, {"sku": "SYN-PRD-CARTON"}, name="Synthetic Shipping Carton")

        published_on = date(2026, 1, 5)
        expires_on = date(2026, 2, 5)
        offers = (
            (north, bracket, "BRACKET", Decimal("12.3456"), 10),
            (north, bolt, "BOLT", Decimal("0.4500"), 20),
            (west, carton, "CARTON", Decimal("1.2500"), 10),
        )
        for supplier, product, code, price, minimum in offers:
            offer = add(
                SupplierProduct, {"supplier_id": supplier, "product_id": product},
                supplier_sku=f"SYN-OFFER-{code}",
            )
            add(
                SupplierQuotation, {"supplier_product_id": offer, "quote_number": f"SYN-QUOTE-{code}"},
                quoted_on=published_on, valid_until=expires_on, currency="USD",
                unit_price=price, minimum_quantity=minimum,
            )

        for product, warehouse, on_hand, reserved in (
            (bracket, "SYN-WH-EAST", 80, 10),
            (bolt, "SYN-WH-EAST", 200, 40),
            (carton, "SYN-WH-WEST", 100, 25),
        ):
            previous = counts["inventory"]
            stock_id = add(Inventory, {"product_id": product, "warehouse_code": warehouse},
                           on_hand=on_hand, reserved=reserved, is_synthetic=True)
            if counts["inventory"] > previous:
                add(InventoryTransaction, {"inventory_id": stock_id, "version": 1},
                    kind="opening", on_hand_delta=on_hand, reserved_delta=reserved,
                    on_hand=on_hand, reserved=reserved, note="Synthetic seed opening balance")

        for order_number, supplier, lines in (
            ("SYN-PO-001", north, ((bracket, 25, Decimal("12.3456")), (bolt, 100, Decimal("0.4500")))),
            ("SYN-PO-002", west, ((carton, 40, Decimal("1.2500")),)),
        ):
            previous = counts["purchase_orders"]
            order = add(
                PurchaseOrder, {"order_number": order_number}, supplier_id=supplier,
                created_by_id=buyer, ordered_on=date(2026, 1, 12), currency="USD", status="submitted",
                workflow_status="confirmed", is_synthetic=True,
            )
            if counts["purchase_orders"] > previous:
                session.add(OrderStatusEvent(order_id=order, status="confirmed", note="Synthetic seed status"))
                counts["order_status_events"] += 1
            for line_number, (product, quantity, unit_price) in enumerate(lines, start=1):
                add(
                    PurchaseOrderItem, {"purchase_order_id": order, "line_number": line_number},
                    product_id=product, quantity=quantity, unit_price=unit_price,
                )

    return counts


def main() -> int:
    try:
        engine = create_database_engine()
        try:
            counts = seed_database(engine)
        finally:
            engine.dispose()
    except (SQLAlchemyError, ValueError):
        print("Seed failed. Check DATABASE_URL and run the migrations first.", file=sys.stderr)
        return 1

    print("Synthetic development seed (new rows):")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    print(f"Total new rows: {sum(counts.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
