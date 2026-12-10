"""Add slots and token bookings"""

from alembic import op
import sqlalchemy as sa


revision = '0003_booking'
down_revision = '0002_customer'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('booking_slots',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('service_date', sa.Date(), nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('capacity', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('capacity BETWEEN 1 AND 1000', name='ck_slot_capacity'),
        sa.CheckConstraint('ends_at > starts_at', name='ck_slot_time_order'),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('shop_id', 'service_date', 'starts_at', name='uq_slot_shop_date_start')
    )
    op.create_index('ix_booking_slots_ends_at', 'booking_slots', ['ends_at'])
    op.create_table('token_bookings',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('customer_id', sa.Uuid(), nullable=False),
        sa.Column('ration_card_id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('slot_id', sa.Uuid(), nullable=False),
        sa.Column('replaces_id', sa.Uuid(), nullable=True),
        sa.Column('service_date', sa.Date(), nullable=False),
        sa.Column('daily_number', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'NO_SHOW', name='token_status', native_enum=False, create_constraint=True), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('daily_number > 0', name='ck_token_positive_number'),
        sa.ForeignKeyConstraint(['customer_id'], ['users.id']),
        sa.ForeignKeyConstraint(['ration_card_id'], ['ration_cards.id']),
        sa.ForeignKeyConstraint(['replaces_id'], ['token_bookings.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.ForeignKeyConstraint(['slot_id'], ['booking_slots.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('replaces_id'),
        sa.UniqueConstraint('shop_id', 'service_date', 'daily_number', name='uq_token_shop_day_number')
    )
    op.create_index(op.f('ix_token_bookings_ration_card_id'), 'token_bookings', ['ration_card_id'], unique=False)
    op.create_index(op.f('ix_token_bookings_slot_id'), 'token_bookings', ['slot_id'], unique=False)
    op.create_index('ix_token_customer_history', 'token_bookings', ['customer_id', 'created_at'], unique=False)
    op.create_index('uq_token_active_customer', 'token_bookings', ['customer_id'], unique=True, postgresql_where=sa.text("status IN ('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING')"), sqlite_where=sa.text("status IN ('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING')"))
    op.add_column('ration_shops', sa.Column(
        'daily_token_limit', sa.Integer(),
        sa.CheckConstraint('daily_token_limit BETWEEN 1 AND 10000', name='ck_shop_token_limit'),
        server_default='120', nullable=False,
    ))


def downgrade() -> None:
    op.drop_column('ration_shops', 'daily_token_limit')
    op.drop_index('uq_token_active_customer', table_name='token_bookings', postgresql_where=sa.text("status IN ('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING')"), sqlite_where=sa.text("status IN ('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING')"))
    op.drop_index('ix_token_customer_history', table_name='token_bookings')
    op.drop_index(op.f('ix_token_bookings_slot_id'), table_name='token_bookings')
    op.drop_index(op.f('ix_token_bookings_ration_card_id'), table_name='token_bookings')
    op.drop_table('token_bookings')
    op.drop_index('ix_booking_slots_ends_at', table_name='booking_slots')
    op.drop_table('booking_slots')
