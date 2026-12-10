"""Add wait model observations"""

from alembic import op
import sqlalchemy as sa


revision = '0007_wait_observations'
down_revision = '0006_distribution'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('ai_prediction_records',
        sa.Column('queue_id', sa.Uuid(), nullable=False),
        sa.Column('shop_id', sa.Uuid(), nullable=False),
        sa.Column('hour', sa.Integer(), nullable=False),
        sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('features', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['queue_id'], ['queue_records.id']),
        sa.ForeignKeyConstraint(['shop_id'], ['ration_shops.id']),
        sa.PrimaryKeyConstraint('queue_id')
    )
    op.create_index('ix_wait_observations_shop_hour_time', 'ai_prediction_records', ['shop_id', 'hour', 'observed_at'], unique=False)
    op.create_index('ix_wait_observations_time', 'ai_prediction_records', ['observed_at'], unique=False)
    op.create_index('ix_queue_shop_finished_at', 'queue_records', ['shop_id', 'finished_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_queue_shop_finished_at', table_name='queue_records')
    op.drop_index('ix_wait_observations_time', table_name='ai_prediction_records')
    op.drop_index('ix_wait_observations_shop_hour_time', table_name='ai_prediction_records')
    op.drop_table('ai_prediction_records')
