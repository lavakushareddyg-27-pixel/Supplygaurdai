"""Deduplicate operational signals and record internal notification delivery."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "signal_intake",
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("review_id", sa.Integer(), sa.ForeignKey("disruption_reviews.id"), unique=True),
        sa.Column("notified_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("signal_intake")
