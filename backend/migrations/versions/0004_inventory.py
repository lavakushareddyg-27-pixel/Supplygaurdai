"""Add inventory planning, versioned balances and opening snapshots."""
from alembic import op
import sqlalchemy as sa


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def plan_columns():
    return (
        sa.Column("daily_demand", sa.Numeric(12, 4)),
        sa.Column("demand_source", sa.String(12)),
        sa.Column("safety_stock", sa.Integer()),
        sa.Column("reorder_level", sa.Integer()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )


CHECKS = {
    "valid_demand": (
        "(daily_demand IS NULL AND demand_source IS NULL) OR "
        "(daily_demand IS NOT NULL AND daily_demand >= 0 AND demand_source IS NOT NULL "
        "AND demand_source IN ('observed', 'simulated'))"
    ),
    "valid_thresholds": (
        "(safety_stock IS NULL OR safety_stock >= 0) AND "
        "(reorder_level IS NULL OR reorder_level >= 0) AND "
        "(safety_stock IS NULL OR reorder_level IS NULL OR reorder_level >= safety_stock)"
    ),
    "positive_version": "version >= 1",
}


def upgrade() -> None:
    with op.batch_alter_table("inventory") as batch:
        for column in plan_columns():
            batch.add_column(column)
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_check_constraint("empty_archive", "is_active OR on_hand = 0")
        for name, condition in CHECKS.items():
            batch.create_check_constraint(name, condition)
    op.execute("UPDATE inventory SET is_synthetic = TRUE "
               "WHERE product_id IN (SELECT id FROM products WHERE is_synthetic)")
    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inventory_id", sa.Integer(), sa.ForeignKey("inventory.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("on_hand_delta", sa.Integer(), nullable=False),
        sa.Column("reserved_delta", sa.Integer(), nullable=False),
        sa.Column("on_hand", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        *plan_columns(),
        sa.UniqueConstraint("inventory_id", "version"),
        sa.CheckConstraint("on_hand >= reserved AND reserved >= 0", name="valid_balance"),
        sa.CheckConstraint("kind IN ('opening','receipt','withdrawal','adjustment','reservation',"
                           "'release','planning','archive','restore')", name="valid_kind"),
        *(sa.CheckConstraint(condition, name=name) for name, condition in CHECKS.items()),
    )
    for field in ("actor_id", "kind"):
        op.create_index(f"ix_inventory_transactions_{field}", "inventory_transactions", [field])
    # These are observed balances at migration time, not reconstructed historical receipts.
    op.execute(
        "INSERT INTO inventory_transactions "
        "(inventory_id, kind, on_hand_delta, reserved_delta, on_hand, reserved, note) "
        "SELECT id, 'opening', on_hand, reserved, on_hand, reserved, "
        "'Opening balance at migration 0004' FROM inventory ORDER BY id"
    )


def downgrade() -> None:
    op.drop_table("inventory_transactions")
    with op.batch_alter_table("inventory") as batch:
        for name in (*CHECKS, "empty_archive"):
            batch.drop_constraint(op.f(f"ck_inventory_{name}"), type_="check")
        for field in ("is_active", "is_synthetic", *(column.name for column in plan_columns())):
            batch.drop_column(field)
