"""Add the Google sign-in columns to databases created before they existed.

0001_baseline already includes them, but a database made by create_all before the
Google sign-in change (and never reset) is stamped at the baseline without them.
IF NOT EXISTS makes this a no-op everywhere else.

Revision ID: 0004_google_auth_columns
Revises: 0003_log_entry_ids
"""
from alembic import op

revision = "0004_google_auth_columns"
down_revision = "0003_log_entry_ids"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub VARCHAR")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 1")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_google_sub_key ON users (google_sub)")


def downgrade() -> None:
    pass  # 0001_baseline owns these columns
