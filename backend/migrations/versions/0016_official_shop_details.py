"""Add source-backed details and archived map points to official shops."""

from alembic import op
import sqlalchemy as sa

revision = "0016_official_shop_details"
down_revision = "0015_official_shop_directory"
branch_labels = None
depends_on = None


def upgrade():
    for name, field in (
        ("address", sa.String(240)), ("working_hours", sa.String(120)),
        ("details_source", sa.String(300)), ("latitude", sa.Float()), ("longitude", sa.Float()),
    ):
        op.add_column("official_shops", sa.Column(name, field))


def downgrade():
    for name in ("longitude", "latitude", "details_source", "working_hours", "address"):
        op.drop_column("official_shops", name)
