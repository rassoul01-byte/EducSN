"""passerelle de paiement

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-04 19:23:45.150192
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('provider', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('provider_token', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('checkout_url', sa.String(), nullable=True))
        batch_op.create_index(batch_op.f('ix_payments_provider_token'), ['provider_token'], unique=False)




def downgrade() -> None:

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_payments_provider_token'))
        batch_op.drop_column('checkout_url')
        batch_op.drop_column('provider_token')
        batch_op.drop_column('provider')


