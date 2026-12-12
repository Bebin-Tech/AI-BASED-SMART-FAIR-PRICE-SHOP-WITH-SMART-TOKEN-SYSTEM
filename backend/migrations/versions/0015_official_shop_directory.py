"""Store official shop listings separately from managed shops."""

from alembic import op
import sqlalchemy as sa

revision = "0015_official_shop_directory"
down_revision = "0014_tamil_nadu_districts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "official_shops",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("district_id", sa.Uuid(), sa.ForeignKey("districts.id"), nullable=False),
        sa.Column("locality", sa.String(100)),
        sa.Column("taluk", sa.String(100)),
    )
    op.create_index("ix_official_shops_district_id", "official_shops", ["district_id"])


def downgrade():
    op.drop_table("official_shops")
