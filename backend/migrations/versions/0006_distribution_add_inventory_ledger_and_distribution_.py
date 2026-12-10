"""Add inventory ledger and distribution receipts"""

from alembic import op
import sqlalchemy as sa


revision = '0006_distribution'
down_revision = '0005_shop_operations'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('stock_inventory',
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('commodity_id', sa.Uuid(), nullable=False),
        sa.Column('on_hand', sa.Numeric(precision=12, scale=3), server_default='0', nullable=False),
        sa.Column('low_stock_level', sa.Numeric(precision=12, scale=3), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('on_hand >= 0 AND low_stock_level >= 0', name='ck_inventory_nonnegative'),
        sa.ForeignKeyConstraint(['commodity_id'], ['commodities.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('shop_id', 'commodity_id')
    )
    op.create_index(op.f('ix_stock_inventory_commodity_id'), 'stock_inventory', ['commodity_id'], unique=False)
    op.create_table('distribution_transactions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('booking_id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('receipt_number', sa.String(length=80), nullable=False),
        sa.Column('token_number', sa.String(length=72), nullable=False),
        sa.Column('shop_name', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id']),
        sa.ForeignKeyConstraint(['booking_id'], ['token_bookings.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('booking_id'),
        sa.UniqueConstraint('receipt_number')
    )
    op.create_index('ix_distribution_shop_created', 'distribution_transactions', ['shop_id', 'created_at'], unique=False)
    op.create_table('distribution_items',
        sa.Column('distribution_id', sa.Uuid(), nullable=False),
        sa.Column('commodity_id', sa.Uuid(), nullable=False),
        sa.Column('commodity_name', sa.String(length=100), nullable=False),
        sa.Column('commodity_name_ta', sa.String(length=100), nullable=True),
        sa.Column('unit', sa.String(length=12), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.CheckConstraint('quantity > 0', name='ck_distribution_item_positive'),
        sa.ForeignKeyConstraint(['commodity_id'], ['commodities.id']),
        sa.ForeignKeyConstraint(['distribution_id'], ['distribution_transactions.id']),
        sa.PrimaryKeyConstraint('distribution_id', 'commodity_id')
    )
    op.create_index(op.f('ix_distribution_items_commodity_id'), 'distribution_items', ['commodity_id'], unique=False)
    op.create_table('stock_transactions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('commodity_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('distribution_id', sa.Uuid(), nullable=True),
        sa.Column('request_id', sa.Uuid(), nullable=True),
        sa.Column('kind', sa.Enum('INCOMING', 'ADJUSTMENT', 'DISTRIBUTION', name='stock_kind', native_enum=False, create_constraint=True), nullable=False),
        sa.Column('quantity_delta', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('balance_after', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('reason', sa.String(length=240), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint("(kind = 'INCOMING' AND quantity_delta > 0 AND request_id IS NOT NULL AND distribution_id IS NULL) OR (kind = 'ADJUSTMENT' AND request_id IS NOT NULL AND distribution_id IS NULL) OR (kind = 'DISTRIBUTION' AND quantity_delta < 0 AND request_id IS NULL AND distribution_id IS NOT NULL)", name='ck_stock_movement_kind'),
        sa.CheckConstraint('quantity_delta <> 0 AND balance_after >= 0', name='ck_stock_movement_quantities'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id']),
        sa.ForeignKeyConstraint(['commodity_id'], ['commodities.id']),
        sa.ForeignKeyConstraint(['distribution_id'], ['distribution_transactions.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('distribution_id', 'commodity_id', name='uq_stock_distribution_commodity'),
        sa.UniqueConstraint('shop_id', 'request_id', name='uq_stock_shop_request')
    )
    op.create_index('ix_stock_shop_commodity_time', 'stock_transactions', ['shop_id', 'commodity_id', 'created_at'], unique=False)
    op.create_index('ix_stock_shop_created', 'stock_transactions', ['shop_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_stock_shop_created', table_name='stock_transactions')
    op.drop_index('ix_stock_shop_commodity_time', table_name='stock_transactions')
    op.drop_table('stock_transactions')
    op.drop_index(op.f('ix_distribution_items_commodity_id'), table_name='distribution_items')
    op.drop_table('distribution_items')
    op.drop_index('ix_distribution_shop_created', table_name='distribution_transactions')
    op.drop_table('distribution_transactions')
    op.drop_index(op.f('ix_stock_inventory_commodity_id'), table_name='stock_inventory')
    op.drop_table('stock_inventory')
