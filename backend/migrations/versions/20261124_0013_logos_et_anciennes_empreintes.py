"""logos internes et fin des anciennes empreintes de mots de passe

- Logos: only images stored with the school are kept (services/logos.py). A logo that is an
  address on another site is removed: the director adds the image again from the settings.
- Passwords: the old SHA-256 hashes with a fixed salt are no longer accepted. Those accounts get
  a new activation code (from the director; for a director, from the EducSN console).

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-24 15:00:00
"""
from alembic import op


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE schools SET logo_url = NULL WHERE logo_url IS NOT NULL AND logo_url NOT LIKE 'data:image/%'")
    # bcrypt hashes start with "$2"; anything else is the old weak scheme
    op.execute("UPDATE users SET password_hash = NULL WHERE password_hash IS NOT NULL AND password_hash NOT LIKE '$2%'")


def downgrade() -> None:
    pass  # removed logos and weak hashes are not restored
