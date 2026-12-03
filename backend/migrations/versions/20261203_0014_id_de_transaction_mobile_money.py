"""ID de transaction Wave / Orange Money

Payments are sent straight to a Wave / Orange Money number (the school's for tuition, EducSN's
for subscriptions). The payer gives the transaction ID of the operator's SMS; the receiver checks
it against their own SMS before confirming. An ID can be used for only one payment.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-03 15:00:00
"""
import sqlalchemy as sa
from alembic import op


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('payments') as batch:
        batch.add_column(sa.Column('payer_phone', sa.String(), nullable=True))
        batch.add_column(sa.Column('operator_ref', sa.String(), nullable=True))
        batch.create_index('ix_payments_operator_ref', ['operator_ref'])
    with op.batch_alter_table('subscription_invoices') as batch:
        batch.add_column(sa.Column('operator_ref', sa.String(), nullable=True))
        batch.create_index('ix_subscription_invoices_operator_ref', ['operator_ref'])


def downgrade() -> None:
    with op.batch_alter_table('subscription_invoices') as batch:
        batch.drop_index('ix_subscription_invoices_operator_ref')
        batch.drop_column('operator_ref')
    with op.batch_alter_table('payments') as batch:
        batch.drop_index('ix_payments_operator_ref')
        batch.drop_column('operator_ref')
        batch.drop_column('payer_phone')
