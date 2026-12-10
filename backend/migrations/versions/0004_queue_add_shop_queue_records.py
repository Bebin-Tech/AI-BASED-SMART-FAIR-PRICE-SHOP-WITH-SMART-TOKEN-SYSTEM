"""Add shop queue records"""

from alembic import op
import sqlalchemy as sa


revision = '0004_queue'
down_revision = '0003_booking'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('queue_records',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('booking_id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('service_date', sa.Date(), nullable=False),
        sa.Column('status', sa.Enum('WAITING', 'NOW_SERVING', 'COMPLETED', 'NO_SHOW', name='queue_status', native_enum=False, create_constraint=True), nullable=False),
        sa.Column('checked_in_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('called_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['booking_id'], ['token_bookings.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('booking_id')
    )
    op.create_index(op.f('ix_queue_records_service_date'), 'queue_records', ['service_date'], unique=False)
    op.create_index('ix_queue_shop_day_fifo', 'queue_records', ['shop_id', 'service_date', 'status', 'checked_in_at'], unique=False)
    op.create_index('uq_queue_serving_shop_day', 'queue_records', ['shop_id', 'service_date'], unique=True, postgresql_where=sa.text("status = 'NOW_SERVING'"), sqlite_where=sa.text("status = 'NOW_SERVING'"))


def downgrade() -> None:
    op.drop_index('uq_queue_serving_shop_day', table_name='queue_records', postgresql_where=sa.text("status = 'NOW_SERVING'"), sqlite_where=sa.text("status = 'NOW_SERVING'"))
    op.drop_index('ix_queue_shop_day_fifo', table_name='queue_records')
    op.drop_index(op.f('ix_queue_records_service_date'), table_name='queue_records')
    op.drop_table('queue_records')
