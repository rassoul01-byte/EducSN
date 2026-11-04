"""bulletins archives devoirs compositions

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-04 16:47:14.572002
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table('report_cards',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('student_id', sa.Integer(), nullable=False),
    sa.Column('class_id', sa.Integer(), nullable=True),
    sa.Column('term', sa.String(), nullable=False),
    sa.Column('school_year', sa.String(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('data', sa.String(), nullable=False),
    sa.Column('checksum', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('created_by', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('report_cards', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_report_cards_class_id'), ['class_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_report_cards_school_id'), ['school_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_report_cards_student_id'), ['student_id'], unique=False)
        batch_op.create_index('uq_report_cards_version', ['student_id', 'term', 'version'], unique=True)

    with op.batch_alter_table('grades', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.String(), server_default='devoir', nullable=False))

    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.add_column(sa.Column('academy', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('ief', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('motto', sa.String(), nullable=True))




def downgrade() -> None:

    with op.batch_alter_table('schools', schema=None) as batch_op:
        batch_op.drop_column('motto')
        batch_op.drop_column('ief')
        batch_op.drop_column('academy')

    with op.batch_alter_table('grades', schema=None) as batch_op:
        batch_op.drop_column('kind')

    with op.batch_alter_table('report_cards', schema=None) as batch_op:
        batch_op.drop_index('uq_report_cards_version')
        batch_op.drop_index(batch_op.f('ix_report_cards_student_id'))
        batch_op.drop_index(batch_op.f('ix_report_cards_school_id'))
        batch_op.drop_index(batch_op.f('ix_report_cards_class_id'))

    op.drop_table('report_cards')

