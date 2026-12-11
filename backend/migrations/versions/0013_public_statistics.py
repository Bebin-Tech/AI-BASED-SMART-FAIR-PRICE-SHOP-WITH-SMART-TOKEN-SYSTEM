"""Persist approved public statistics separately from operational records."""

import sqlalchemy as sa
from alembic import op

revision = "0013_public_statistics"
down_revision = "0012_complaint_triage"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "public_statistics",
        sa.Column("month", sa.Date(), primary_key=True),
        sa.Column("distributions", sa.Integer(), nullable=False),
        sa.Column("participating_shops", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_table("public_statistics")
