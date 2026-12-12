"""Store opt-in browser subscriptions for restock notifications."""

from alembic import op
import sqlalchemy as sa

revision = "0018_restock_web_push"
down_revision = "0017_restock_alerts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "restock_push_devices",
        sa.Column("endpoint", sa.String(1024), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("p256dh", sa.String(100), nullable=False),
        sa.Column("auth", sa.String(32), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
    )
    op.create_index("ix_restock_push_devices_user_id", "restock_push_devices", ["user_id"])


def downgrade():
    op.drop_table("restock_push_devices")
