"""Give every existing meal/workout entry in daily_logs a stable "id", so it can be edited or deleted.

Revision ID: 0003_log_entry_ids
Revises: 0002_user_timezone
"""
import json
import uuid

from alembic import op
import sqlalchemy as sa

revision = "0003_log_entry_ids"
down_revision = "0002_user_timezone"
branch_labels = None
depends_on = None


def _with_ids(entries):
    changed = False
    out = []
    for e in entries or []:
        if isinstance(e, dict) and not e.get("id"):
            e = {**e, "id": uuid.uuid4().hex}
            changed = True
        out.append(e)
    return out, changed


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, meals, workouts FROM daily_logs")).fetchall()
    update = sa.text(
        "UPDATE daily_logs SET meals = CAST(:meals AS JSONB), workouts = CAST(:workouts AS JSONB) WHERE id = :id"
    )
    for row_id, meals, workouts in rows:
        meals, meals_changed = _with_ids(meals)
        workouts, workouts_changed = _with_ids(workouts)
        if meals_changed or workouts_changed:
            conn.execute(update, {"id": row_id, "meals": json.dumps(meals), "workouts": json.dumps(workouts)})


def downgrade() -> None:
    pass  # ids are harmless to keep
