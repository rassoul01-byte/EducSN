"""numeros de paiement de l'ecole

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-05 11:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.add_column(sa.Column('payment_wave_phone', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('payment_om_phone', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.drop_column('payment_om_phone')
        batch_op.drop_column('payment_wave_phone')
