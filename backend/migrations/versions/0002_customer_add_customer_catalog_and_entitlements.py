"""Add customer catalog and entitlements"""

from alembic import op
import sqlalchemy as sa


revision = '0002_customer'
down_revision = '0001_identity'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('commodities',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('code', sa.String(length=32), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('name_ta', sa.String(length=100), nullable=True),
        sa.Column('unit', sa.String(length=12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_table('customer_profiles',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('full_name', sa.String(length=120), nullable=False),
        sa.Column('locality', sa.String(length=100), nullable=False),
        sa.Column('district_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['district_id'], ['districts.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_customer_profiles_district_id'), 'customer_profiles', ['district_id'], unique=False)
    op.create_table('ration_cards',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('number_digest', sa.String(length=64), nullable=False),
        sa.Column('number_suffix', sa.String(length=4), nullable=False),
        sa.Column('household_size', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('household_size BETWEEN 1 AND 30', name='ck_ration_cards_household_size'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('number_digest'),
        sa.UniqueConstraint('user_id')
    )
    op.create_table('monthly_entitlements',
        sa.Column('ration_card_id', sa.Uuid(), nullable=False),
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('commodity_id', sa.Uuid(), nullable=False),
        sa.Column('allocated_quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('distributed_quantity', sa.Numeric(precision=12, scale=3), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint('allocated_quantity >= 0 AND distributed_quantity >= 0 AND distributed_quantity <= allocated_quantity', name='ck_monthly_entitlements_quantities'),
        sa.ForeignKeyConstraint(['commodity_id'], ['commodities.id']),
        sa.ForeignKeyConstraint(['ration_card_id'], ['ration_cards.id']),
        sa.PrimaryKeyConstraint('ration_card_id', 'month', 'commodity_id')
    )
    op.create_index(op.f('ix_monthly_entitlements_commodity_id'), 'monthly_entitlements', ['commodity_id'], unique=False)
    op.add_column('ration_shops', sa.Column('locality', sa.String(length=100), nullable=True))
    op.add_column('ration_shops', sa.Column('address', sa.String(length=240), nullable=True))
    op.add_column('ration_shops', sa.Column('working_hours', sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column('ration_shops', 'working_hours')
    op.drop_column('ration_shops', 'address')
    op.drop_column('ration_shops', 'locality')
    op.drop_index(op.f('ix_monthly_entitlements_commodity_id'), table_name='monthly_entitlements')
    op.drop_table('monthly_entitlements')
    op.drop_table('ration_cards')
    op.drop_index(op.f('ix_customer_profiles_district_id'), table_name='customer_profiles')
    op.drop_table('customer_profiles')
    op.drop_table('commodities')
