"""Add shared password sign-in counters."""

import sqlalchemy as sa
from alembic import op

revision = "0010_login_throttle"
down_revision = "0009_engagement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_throttle",
        sa.Column("account_key", sa.String(64), primary_key=True),
        sa.Column("window", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_index("ix_login_throttle_window", "login_throttle", ["window"])


def downgrade() -> None:
    op.drop_table("login_throttle")
