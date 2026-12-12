"""Add opt-in restock alerts for a shop and current-month entitlement."""

from alembic import op
import sqlalchemy as sa

revision = "0017_restock_alerts"
down_revision = "0016_official_shop_details"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "restock_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("shop_id", sa.Uuid(), sa.ForeignKey("ration_shops.id"), nullable=False),
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("ration_cards.id"), nullable=False),
        sa.Column("commodity_id", sa.Uuid(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.UniqueConstraint("shop_id", "card_id", "commodity_id", "month"),
    )
    op.create_index("ix_restock_alerts_stock", "restock_alerts", ["shop_id", "commodity_id", "month"])


def downgrade():
    op.drop_table("restock_alerts")
