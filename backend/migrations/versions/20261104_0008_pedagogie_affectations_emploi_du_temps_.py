"""pedagogie affectations emploi du temps devoirs

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-04 22:40:01.244464
"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table('homework',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('class_id', sa.Integer(), nullable=False),
    sa.Column('subject', sa.String(), nullable=False),
    sa.Column('description', sa.String(), nullable=False),
    sa.Column('due_date', sa.String(), nullable=False),
    sa.Column('created_by', sa.String(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('homework', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_homework_class_id'), ['class_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_homework_school_id'), ['school_id'], unique=False)

    op.create_table('teaching_assignments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('teacher_user_id', sa.String(), nullable=False),
    sa.Column('class_id', sa.Integer(), nullable=False),
    sa.Column('subject', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.ForeignKeyConstraint(['teacher_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('teaching_assignments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_teaching_assignments_class_id'), ['class_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_teaching_assignments_school_id'), ['school_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_teaching_assignments_teacher_user_id'), ['teacher_user_id'], unique=False)
        batch_op.create_index('uq_assignment_class_subject', ['class_id', 'subject'], unique=True)

    op.create_table('timetable_slots',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('class_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Integer(), nullable=False),
    sa.Column('start_time', sa.String(), nullable=False),
    sa.Column('end_time', sa.String(), nullable=False),
    sa.Column('subject', sa.String(), nullable=False),
    sa.Column('room', sa.String(), nullable=True),
    sa.Column('teacher_user_id', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.ForeignKeyConstraint(['teacher_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('timetable_slots', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_timetable_slots_class_id'), ['class_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_timetable_slots_school_id'), ['school_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_timetable_slots_teacher_user_id'), ['teacher_user_id'], unique=False)




def downgrade() -> None:

    with op.batch_alter_table('timetable_slots', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_timetable_slots_teacher_user_id'))
        batch_op.drop_index(batch_op.f('ix_timetable_slots_school_id'))
        batch_op.drop_index(batch_op.f('ix_timetable_slots_class_id'))

    op.drop_table('timetable_slots')
    with op.batch_alter_table('teaching_assignments', schema=None) as batch_op:
        batch_op.drop_index('uq_assignment_class_subject')
        batch_op.drop_index(batch_op.f('ix_teaching_assignments_teacher_user_id'))
        batch_op.drop_index(batch_op.f('ix_teaching_assignments_school_id'))
        batch_op.drop_index(batch_op.f('ix_teaching_assignments_class_id'))

    op.drop_table('teaching_assignments')
    with op.batch_alter_table('homework', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_homework_school_id'))
        batch_op.drop_index(batch_op.f('ix_homework_class_id'))

    op.drop_table('homework')

