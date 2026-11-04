"""contraintes unicite

Unique rules the code already relied on, now guaranteed by the database:
one account per phone number, one matricule per school, one attendance per
student and day, one tuition dossier per student.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-04 15:02:45.255045
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

DOSSIER = "('Impayé', 'Partiel', 'Payé')"


def _clean_duplicates() -> None:
    """Existing databases may contain duplicates that would block the unique indexes."""
    # Old /v1/payments/initiate created a 'Payé' dossier per payment: keep the oldest
    # dossier per student, the others become confirmed transactions.
    op.execute(f"""
        UPDATE payments SET status = 'Confirmé'
        WHERE status IN {DOSSIER} AND id NOT IN (
            SELECT MIN(id) FROM payments WHERE status IN {DOSSIER} GROUP BY student_id)
    """)
    # One attendance per student and day: keep the most recent record.
    op.execute("""
        DELETE FROM attendances WHERE id NOT IN (
            SELECT MAX(id) FROM attendances GROUP BY student_id, date)
    """)
    # Duplicate matricules inside a school get a suffix.
    op.execute("""
        UPDATE students SET student_number = student_number || '-' || CAST(id AS VARCHAR)
        WHERE student_number IS NOT NULL AND id NOT IN (
            SELECT MIN(id) FROM students GROUP BY school_id, student_number)
    """)
    # A phone number used by several accounts stays on the oldest one only
    # (the others keep logging in with their email).
    op.execute("""
        UPDATE users SET phone = NULL
        WHERE phone IS NOT NULL AND id NOT IN (
            SELECT MIN(id) FROM users WHERE phone IS NOT NULL GROUP BY phone)
    """)


def upgrade() -> None:
    _clean_duplicates()
    with op.batch_alter_table('attendances', schema=None) as batch_op:
        batch_op.create_index('uq_attendances_student_date', ['student_id', 'date'], unique=True)

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.create_index('ix_payments_reference', ['reference'], unique=False)
        batch_op.create_index('uq_payments_one_dossier', ['student_id'], unique=True, postgresql_where=sa.text("status IN ('Impayé', 'Partiel', 'Payé')"), sqlite_where=sa.text("status IN ('Impayé', 'Partiel', 'Payé')"))

    with op.batch_alter_table('students', schema=None) as batch_op:
        batch_op.create_index('uq_students_school_number', ['school_id', 'student_number'], unique=True)

    # Databases created before Alembic may not have the (non-unique) phone index.
    op.execute("DROP INDEX IF EXISTS ix_users_phone")
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_users_phone'), ['phone'], unique=True)



def downgrade() -> None:

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_phone'))
        batch_op.create_index(batch_op.f('ix_users_phone'), ['phone'], unique=False)

    with op.batch_alter_table('students', schema=None) as batch_op:
        batch_op.drop_index('uq_students_school_number')

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.drop_index('uq_payments_one_dossier', postgresql_where=sa.text("status IN ('Impayé', 'Partiel', 'Payé')"), sqlite_where=sa.text("status IN ('Impayé', 'Partiel', 'Payé')"))
        batch_op.drop_index('ix_payments_reference')

    with op.batch_alter_table('attendances', schema=None) as batch_op:
        batch_op.drop_index('uq_attendances_student_date')


