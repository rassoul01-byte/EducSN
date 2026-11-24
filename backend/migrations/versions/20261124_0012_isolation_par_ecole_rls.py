"""isolation par ecole dans la base (row-level security)

Every table holding school data gets a PostgreSQL policy: a row is visible and writable only when
its school is the one of the current request (setting app.tenant, set by the application for each
transaction), or when the request works for the whole platform (app.tenant = '*': login, scheduled
jobs, super-admin). The application runs its queries under the role educsn_app, which cannot
bypass these policies: a query that forgets to filter by school still returns nothing of another
school.

PostgreSQL only (the tests on SQLite rely on the application's own checks).

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-24 10:00:00
"""
from alembic import op


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

APP_ROLE = "educsn_app"
TENANT_TABLES = [
    "users", "classes", "teachers", "parents", "students", "grades", "attendances", "payments",
    "audit_logs", "report_cards", "fee_plans", "notifications", "teaching_assignments",
    "timetable_slots", "homework", "subscription_invoices",
]
RULE = "current_setting('app.tenant', true) = '*' OR {column} = current_setting('app.tenant', true)"


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # The role may already exist (another environment on the same server): create it only if needed.
    # If the database user may not create roles, the migration still succeeds (the site must start):
    # the application then logs that the isolation is INACTIVE (database.enable_row_level_security).
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOBYPASSRLS;
            END IF;
            EXECUTE 'GRANT {APP_ROLE} TO ' || quote_ident(current_user);
        EXCEPTION WHEN insufficient_privilege THEN
            RAISE WARNING 'Role {APP_ROLE} cannot be created or granted: isolation in the database stays inactive';
        END $$;
    """)
    if not op.get_bind().exec_driver_sql(f"SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}'").first():
        return
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")
    # Tables and sequences created by later migrations get the same rights
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}")

    for table, column in [("schools", "id")] + [(t, "school_id") for t in TENANT_TABLES]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        rule = RULE.format(column=column)
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({rule}) WITH CHECK ({rule})")


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ["schools"] + TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
