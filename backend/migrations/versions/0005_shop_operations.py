"""Index shop-scoped customer activity"""

from alembic import op

revision = "0005_shop_operations"
down_revision = "0004_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_token_shop_customer", "token_bookings", ["shop_id", "customer_id"])


def downgrade() -> None:
    op.drop_index("ix_token_shop_customer", table_name="token_bookings")
