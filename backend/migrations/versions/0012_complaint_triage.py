"""Store the original automated category suggestion."""
import sqlalchemy as sa
from alembic import op

revision = "0012_complaint_triage"
down_revision = "0011_household"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("complaints", sa.Column("suggested_category", sa.String(16), nullable=True))


def downgrade():
    op.drop_column("complaints", "suggested_category")
