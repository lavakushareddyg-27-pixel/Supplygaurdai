"""Add the order workflow and receipt ledger without rewriting legacy order values."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    for column in (
        sa.Column("workflow_status", sa.String(24), sa.CheckConstraint(
            "workflow_status IN ('draft','confirmed','shipped','partially_delivered','delivered','cancelled')",
            name=op.f("ck_purchase_orders_valid_workflow_status")), nullable=False, server_default="draft"),
        sa.Column("expected_delivery", sa.Date(), sa.CheckConstraint(
            "expected_delivery IS NULL OR expected_delivery >= ordered_on", name=op.f("ck_purchase_orders_valid_schedule"))),
        sa.Column("actual_delivery", sa.Date(), sa.CheckConstraint(
            "actual_delivery IS NULL OR actual_delivery >= ordered_on", name=op.f("ck_purchase_orders_valid_actual_delivery"))),
        sa.Column("warehouse_code", sa.String(40)),
        sa.Column("version", sa.Integer(), sa.CheckConstraint("version > 0", name=op.f("ck_purchase_orders_positive_version")),
                  nullable=False, server_default="1"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    ):
        op.add_column("purchase_orders", column)
    op.add_column("purchase_order_items", sa.Column("received_quantity", sa.Integer(), sa.CheckConstraint(
        "received_quantity >= 0 AND received_quantity <= quantity",
        name=op.f("ck_purchase_order_items_valid_received_quantity")), nullable=False, server_default="0"))
    op.add_column("purchase_order_items", sa.Column("quotation_id", sa.Integer(),
                  sa.ForeignKey("supplier_quotations.id")), inline_references=True)
    op.execute("UPDATE purchase_orders SET workflow_status = CASE status WHEN 'submitted' THEN 'confirmed' "
               "WHEN 'received' THEN 'delivered' ELSE status END")
    op.execute("UPDATE purchase_order_items SET received_quantity = quantity "
               "WHERE purchase_order_id IN (SELECT id FROM purchase_orders WHERE status = 'received')")
    op.execute("UPDATE purchase_orders SET is_synthetic = TRUE WHERE "
               "supplier_id IN (SELECT id FROM suppliers WHERE is_synthetic) OR id IN "
               "(SELECT purchase_order_id FROM purchase_order_items JOIN products "
               "ON products.id = purchase_order_items.product_id WHERE products.is_synthetic)")
    op.create_table("order_status_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("note", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_order_status_events_order_id", "order_status_events", ["order_id"])
    op.execute("INSERT INTO order_status_events (order_id, status, note) "
               "SELECT id, workflow_status, 'Status at migration 0005' FROM purchase_orders")
    op.create_table("order_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reference", sa.String(60), nullable=False),
        sa.Column("delivered_on", sa.Date(), nullable=False),
        sa.Column("warehouse_code", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("order_id", "reference"))
    op.create_table("order_receipt_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_id", sa.Integer(), sa.ForeignKey("order_receipts.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("purchase_order_items.id"), nullable=False),
        sa.Column("inventory_transaction_id", sa.Integer(), sa.ForeignKey("inventory_transactions.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.UniqueConstraint("receipt_id", "item_id"),
        sa.CheckConstraint("quantity > 0", name="positive_quantity"))


def downgrade():
    for table in ("order_receipt_items", "order_receipts", "order_status_events"):
        op.drop_table(table)
    for field in ("quotation_id", "received_quantity"):
        op.drop_column("purchase_order_items", field)
    for field in ("is_archived", "is_synthetic", "version", "warehouse_code",
                  "actual_delivery", "expected_delivery", "workflow_status"):
        op.drop_column("purchase_orders", field)
