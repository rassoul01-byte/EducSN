"""abonnements saas

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-04 23:36:19.901437
"""
import datetime

from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('subscription_invoices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('plan', sa.String(), nullable=False),
    sa.Column('months', sa.Integer(), nullable=False),
    sa.Column('amount', sa.Integer(), nullable=False),
    sa.Column('method', sa.String(), nullable=False),
    sa.Column('payer_phone', sa.String(), nullable=True),
    sa.Column('reference', sa.String(), nullable=False),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('period_start', sa.String(), nullable=True),
    sa.Column('period_end', sa.String(), nullable=True),
    sa.Column('created_by', sa.String(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('confirmed_by', sa.String(), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['confirmed_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reference')
    )
    with op.batch_alter_table('subscription_invoices', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_subscription_invoices_school_id'), ['school_id'], unique=False)

    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.add_column(sa.Column('subscription_reminder', sa.String(), nullable=True))

    # Paid plans used to wait in 'Pending_Payment' with full access and no end date:
    # they now get the standard free trial (30 days from the upgrade), then the normal cycle.
    trial_end = (datetime.date.today() + datetime.timedelta(days=29)).isoformat()
    op.get_bind().execute(
        sa.text("UPDATE schools SET subscription_status = 'Trial', subscription_expires_at = :end "
                "WHERE subscription_status = 'Pending_Payment'"),
        {'end': trial_end},
    )



def downgrade() -> None:
    op.get_bind().execute(sa.text("UPDATE schools SET subscription_status = 'Pending_Payment' "
                                  "WHERE subscription_status = 'Trial'"))

    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.drop_column('subscription_reminder')

    with op.batch_alter_table('subscription_invoices', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_subscription_invoices_school_id'))

    op.drop_table('subscription_invoices')

