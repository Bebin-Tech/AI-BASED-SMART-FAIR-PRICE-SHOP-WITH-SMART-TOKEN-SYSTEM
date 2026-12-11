"""Add ration card representative grants."""

import sqlalchemy as sa
from alembic import op

revision = "0011_household"
down_revision = "0010_login_throttle"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "household_representatives",
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("ration_cards.id"), primary_key=True),
        sa.Column("member_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_household_representatives_member_id", "household_representatives", ["member_id"])


def downgrade():
    op.drop_table("household_representatives")
