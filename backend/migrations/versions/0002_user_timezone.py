"""Add users.timezone (IANA name from the browser, e.g. America/New_York).

Revision ID: 0002_user_timezone
Revises: 0001_baseline
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_user_timezone"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("timezone", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "timezone")
