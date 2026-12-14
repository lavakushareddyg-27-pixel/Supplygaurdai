"""Preserve catalog history and identify synthetic seed records."""

from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("suppliers", "products", "supplier_products", "supplier_quotations")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        op.add_column(table, sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()))
    for table in ("suppliers", "supplier_products"):
        op.add_column(table, sa.Column(
            "capacity", sa.Integer(),
            sa.CheckConstraint("capacity > 0", name=op.f(f"ck_{table}_positive_capacity")),
        ))
    op.add_column("supplier_products", sa.Column(
        "lead_time_days", sa.Integer(),
        sa.CheckConstraint("lead_time_days >= 0", name=op.f("ck_supplier_products_nonnegative_lead_time")),
    ))
    # Mark only the known seed identities and their dependent records.
    op.execute("UPDATE suppliers SET is_synthetic = TRUE WHERE code IN ('SYN-SUP-NORTH', 'SYN-SUP-WEST')")
    op.execute("UPDATE products SET is_synthetic = TRUE "
               "WHERE sku IN ('SYN-PRD-BRACKET', 'SYN-PRD-BOLT', 'SYN-PRD-CARTON')")
    op.execute("UPDATE supplier_products SET is_synthetic = TRUE "
               "WHERE supplier_id IN (SELECT id FROM suppliers WHERE is_synthetic) "
               "OR product_id IN (SELECT id FROM products WHERE is_synthetic)")
    op.execute("UPDATE supplier_quotations SET is_synthetic = TRUE "
               "WHERE supplier_product_id IN (SELECT id FROM supplier_products WHERE is_synthetic)")


def downgrade() -> None:
    op.drop_column("supplier_products", "lead_time_days")
    for table in ("suppliers", "supplier_products"):
        op.drop_column(table, "capacity")
    for table in TABLES:
        op.drop_column(table, "is_synthetic")
        op.drop_column(table, "is_active")
