from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, false, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import JSON

from backend.database import Base


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Role(StrEnum):
    ADMINISTRATOR = "administrator"
    PROCUREMENT_MANAGER = "procurement_manager"
    ANALYST = "analyst"


class User(Timestamped, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('administrator', 'procurement_manager', 'analyst')", name="valid_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), server_default=Role.ANALYST.value)


class DisruptionReview(Base):
    __tablename__ = "disruption_reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('pending','approved','rejected')", name="valid_decision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    evidence: Mapped[dict] = mapped_column(JSON)
    analysis: Mapped[dict] = mapped_column(JSON)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decision: Mapped[str] = mapped_column(String(10), server_default="pending")
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SignalIntake(Base):
    __tablename__ = "signal_intake"

    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    review_id: Mapped[int | None] = mapped_column(ForeignKey("disruption_reviews.id"), unique=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Negotiation(Base):
    __tablename__ = "negotiations"
    __table_args__ = (
        CheckConstraint("decision IN ('pending','approved','rejected')", name="negotiation_decision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    evidence: Mapped[dict] = mapped_column(JSON)
    proposal: Mapped[dict] = mapped_column(JSON)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decision: Mapped[str] = mapped_column(String(10), server_default="pending")
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        CheckConstraint("kind IN ('contract','policy','agreement')", name="document_kind"),
        CheckConstraint("kind = 'policy' OR supplier_id IS NOT NULL", name="document_scope"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), index=True)
    synthetic: Mapped[bool]
    allow_groq: Mapped[bool]
    active: Mapped[bool] = mapped_column(server_default=true())
    digest: Mapped[str] = mapped_column(String(64))
    active_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    chunks: Mapped[list] = mapped_column(JSON, deferred=True)
    chunk_count: Mapped[int]
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user: Mapped[User] = relationship()


class CatalogRecord(Timestamped):
    is_active: Mapped[bool] = mapped_column(server_default=true())
    is_synthetic: Mapped[bool] = mapped_column(server_default=false())


class Supplier(CatalogRecord, Base):
    __tablename__ = "suppliers"
    __table_args__ = (CheckConstraint("capacity > 0", name="positive_capacity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    capacity: Mapped[int | None]


class Product(CatalogRecord, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    unit_of_measure: Mapped[str] = mapped_column(String(20), server_default="each")


class SupplierProduct(CatalogRecord, Base):
    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_id", name="uq_supplier_products_supplier_product"),
        UniqueConstraint("supplier_id", "supplier_sku", name="uq_supplier_products_supplier_sku"),
        CheckConstraint("capacity > 0", name="positive_capacity"),
        CheckConstraint("lead_time_days >= 0", name="nonnegative_lead_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    supplier_sku: Mapped[str] = mapped_column(String(60))
    capacity: Mapped[int | None]
    lead_time_days: Mapped[int | None]

    supplier: Mapped[Supplier] = relationship()
    product: Mapped[Product] = relationship()


class SupplierQuotation(CatalogRecord, Base):
    __tablename__ = "supplier_quotations"
    __table_args__ = (
        UniqueConstraint("supplier_product_id", "quote_number"),
        Index("ix_supplier_quotations_product_quoted_on", "supplier_product_id", "quoted_on"),
        CheckConstraint("unit_price >= 0", name="nonnegative_unit_price"),
        CheckConstraint("minimum_quantity > 0", name="positive_minimum_quantity"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
        CheckConstraint("valid_until IS NULL OR valid_until >= quoted_on", name="validity_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_product_id: Mapped[int] = mapped_column(ForeignKey("supplier_products.id"))
    quote_number: Mapped[str] = mapped_column(String(60))
    quoted_on: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    minimum_quantity: Mapped[int] = mapped_column(server_default="1")

    supplier_product: Mapped[SupplierProduct] = relationship()


def planning_checks():
    return (
        CheckConstraint(
            "(daily_demand IS NULL AND demand_source IS NULL) OR "
            "(daily_demand IS NOT NULL AND daily_demand >= 0 AND demand_source IS NOT NULL "
            "AND demand_source IN ('observed', 'simulated'))", name="valid_demand",
        ),
        CheckConstraint(
            "(safety_stock IS NULL OR safety_stock >= 0) AND "
            "(reorder_level IS NULL OR reorder_level >= 0) AND "
            "(safety_stock IS NULL OR reorder_level IS NULL OR reorder_level >= safety_stock)",
            name="valid_thresholds",
        ),
        CheckConstraint("version >= 1", name="positive_version"),
    )


class InventoryPlan:
    daily_demand: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    demand_source: Mapped[str | None] = mapped_column(String(12))
    safety_stock: Mapped[int | None]
    reorder_level: Mapped[int | None]
    version: Mapped[int] = mapped_column(server_default="1")


class Inventory(InventoryPlan, Timestamped, Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("product_id", "warehouse_code"),
        Index("ix_inventory_warehouse_code", "warehouse_code"),
        CheckConstraint("on_hand >= 0", name="nonnegative_on_hand"),
        CheckConstraint("reserved >= 0 AND reserved <= on_hand", name="valid_reserved_quantity"),
        CheckConstraint("is_active OR on_hand = 0", name="empty_archive"),
        *planning_checks(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    warehouse_code: Mapped[str] = mapped_column(String(40))
    on_hand: Mapped[int] = mapped_column(server_default="0")
    reserved: Mapped[int] = mapped_column(server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default=true())
    is_synthetic: Mapped[bool] = mapped_column(server_default=false())

    product: Mapped[Product] = relationship()


class InventoryTransaction(InventoryPlan, Base):
    __tablename__ = "inventory_transactions"
    __table_args__ = (
        UniqueConstraint("inventory_id", "version"),
        CheckConstraint("on_hand >= reserved AND reserved >= 0", name="valid_balance"),
        CheckConstraint(
            "kind IN ('opening','receipt','withdrawal','adjustment','reservation','release',"
            "'planning','archive','restore')", name="valid_kind",
        ),
        *planning_checks(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    inventory_id: Mapped[int] = mapped_column(ForeignKey("inventory.id"))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    on_hand_delta: Mapped[int]
    reserved_delta: Mapped[int]
    on_hand: Mapped[int]
    reserved: Mapped[int]
    note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PurchaseOrder(Timestamped, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        Index("ix_purchase_orders_supplier_ordered_on", "supplier_id", "ordered_on"),
        Index("ix_purchase_orders_status_ordered_on", "status", "ordered_on"),
        CheckConstraint("status IN ('draft', 'submitted', 'received', 'cancelled')", name="valid_status"),
        CheckConstraint("workflow_status IN ('draft','confirmed','shipped','partially_delivered','delivered','cancelled')",
                        name="valid_workflow_status"),
        CheckConstraint("expected_delivery IS NULL OR expected_delivery >= ordered_on", name="valid_schedule"),
        CheckConstraint("actual_delivery IS NULL OR actual_delivery >= ordered_on", name="valid_actual_delivery"),
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(60), unique=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ordered_on: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    # Retain the original order status column for migrated records.
    status: Mapped[str] = mapped_column(String(16), server_default="draft")
    workflow_status: Mapped[str] = mapped_column(String(24), server_default="draft")
    expected_delivery: Mapped[date | None] = mapped_column(Date)
    actual_delivery: Mapped[date | None] = mapped_column(Date)
    warehouse_code: Mapped[str | None] = mapped_column(String(40))
    version: Mapped[int] = mapped_column(server_default="1")
    is_synthetic: Mapped[bool] = mapped_column(server_default=false())
    is_archived: Mapped[bool] = mapped_column(server_default=false())

    supplier: Mapped[Supplier] = relationship()
    created_by: Mapped[User] = relationship()
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PurchaseOrderItem.line_number",
    )


class PurchaseOrderItem(Timestamped, Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "line_number"),
        CheckConstraint("line_number > 0", name="positive_line_number"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("unit_price >= 0", name="nonnegative_unit_price"),
        CheckConstraint("received_quantity >= 0 AND received_quantity <= quantity", name="valid_received_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    line_number: Mapped[int]
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4))

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="items")
    quotation_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_quotations.id"))
    received_quantity: Mapped[int] = mapped_column(server_default="0")
    product: Mapped[Product] = relationship()


class OrderStatusEvent(Base):
    __tablename__ = "order_status_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderReceipt(Base):
    __tablename__ = "order_receipts"
    __table_args__ = (UniqueConstraint("order_id", "reference"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reference: Mapped[str] = mapped_column(String(60))
    delivered_on: Mapped[date] = mapped_column(Date)
    warehouse_code: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderReceiptItem(Base):
    __tablename__ = "order_receipt_items"
    __table_args__ = (
        UniqueConstraint("receipt_id", "item_id"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("order_receipts.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("purchase_order_items.id"))
    inventory_transaction_id: Mapped[int] = mapped_column(ForeignKey("inventory_transactions.id"))
    quantity: Mapped[int]
