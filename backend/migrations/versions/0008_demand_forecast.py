"""Index distribution history by shop and entitlement month."""

from alembic import op

revision = "0008_demand_forecast"
down_revision = "0007_wait_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_distribution_shop_month", "distribution_transactions", ["shop_id", "month"])


def downgrade() -> None:
    op.drop_index("ix_distribution_shop_month", table_name="distribution_transactions")
