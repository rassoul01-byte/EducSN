"""finances grilles de frais recus

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-04 18:35:38.563485
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

DOSSIER_STATUSES = ("Impayé", "Partiel", "Payé")


def _convert_dossiers_to_transactions() -> None:
    """
    The old model kept one 'dossier' row per student (status Impayé/Partiel/Payé +
    instalment counters). The new model is a ledger of real amounts: the money a
    dossier represents becomes a confirmed transaction, unless that money is already
    recorded by a confirmed Mobile Money transaction with the same reference.
    """
    conn = op.get_bind()
    dossiers = conn.execute(sa.text(
        "SELECT id, school_id, student_id, amount, date, status, method, reference, "
        "total_installments, paid_installments FROM payments WHERE status IN ('Impayé', 'Partiel', 'Payé')"
    )).mappings().all()
    for d in dossiers:
        amount = d["amount"] or 0
        if d["status"] == "Payé":
            paid = amount
        elif d["status"] == "Partiel" and d["total_installments"]:
            paid = amount / d["total_installments"] * (d["paid_installments"] or 0)
        else:
            paid = 0
        already = d["reference"] and conn.execute(sa.text(
            "SELECT 1 FROM payments WHERE status = 'Confirmé' AND student_id = :s AND reference = :r"
        ), {"s": d["student_id"], "r": d["reference"]}).first()
        if paid > 0 and not already:
            conn.execute(sa.text(
                "INSERT INTO payments (school_id, student_id, amount, date, status, method, reference, note) "
                "VALUES (:school, :student, :amount, :date, 'Confirmé', :method, :ref, 'Repris de l''ancien dossier')"
            ), {"school": d["school_id"], "student": d["student_id"], "amount": round(paid), "date": d["date"],
                "method": d["method"] or "Cash", "ref": d["reference"]})
    conn.execute(sa.text("DELETE FROM payments WHERE status IN ('Impayé', 'Partiel', 'Payé')"))
    # Existing confirmed transactions get a receipt number
    rows = conn.execute(sa.text("SELECT id, date FROM payments WHERE status = 'Confirmé' ORDER BY id")).mappings().all()
    for r in rows:
        year = (r["date"] or "")[:4] or "0000"
        conn.execute(sa.text("UPDATE payments SET receipt_number = :n WHERE id = :id"),
                     {"n": f"REC-{year}-{r['id']:06d}", "id": r["id"]})


def upgrade() -> None:
    op.create_table('fee_plans',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('school_id', sa.String(), nullable=False),
    sa.Column('class_id', sa.Integer(), nullable=True),
    sa.Column('school_year', sa.String(), nullable=False),
    sa.Column('registration_fee', sa.Integer(), nullable=False),
    sa.Column('monthly_fee', sa.Integer(), nullable=False),
    sa.Column('months', sa.Integer(), nullable=False),
    sa.Column('first_month', sa.Integer(), nullable=False),
    sa.Column('due_day', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('fee_plans', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_fee_plans_class_id'), ['class_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_fee_plans_school_id'), ['school_id'], unique=False)

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('receipt_number', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('note', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('recorded_by', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('confirmed_at', sa.DateTime(), nullable=True))

    _convert_dossiers_to_transactions()

    op.execute("DROP INDEX IF EXISTS uq_payments_one_dossier")
    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_payments_receipt_number'), ['receipt_number'], unique=True)
        batch_op.create_foreign_key('fk_payments_recorded_by_users', 'users', ['recorded_by'], ['id'])
        batch_op.drop_column('total_installments')
        batch_op.drop_column('paid_installments')



def downgrade() -> None:
    # Note: the ledger is not converted back into dossiers (instalment counters are lost).
    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('paid_installments', sa.INTEGER(), nullable=True))
        batch_op.add_column(sa.Column('total_installments', sa.INTEGER(), nullable=True))
        batch_op.drop_constraint('fk_payments_recorded_by_users', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_payments_receipt_number'))
        batch_op.drop_column('confirmed_at')
        batch_op.drop_column('recorded_by')
        batch_op.drop_column('note')
        batch_op.drop_column('receipt_number')

    with op.batch_alter_table('fee_plans', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_fee_plans_school_id'))
        batch_op.drop_index(batch_op.f('ix_fee_plans_class_id'))

    op.drop_table('fee_plans')
