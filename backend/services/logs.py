"""Helpers for the meal/workout entries stored in DailyLog.meals / DailyLog.workouts.

Each entry is {"id", "log_type": "meal" | "workout", "entry": {...}} (Strava entries also
carry "source" and "external_id"). The id lets the UI edit or delete one entry.
"""
import uuid
from datetime import date

from sqlalchemy.orm import Session

from db.models import DailyLog


def ensure_entry_id(entry: dict) -> dict:
    return entry if entry.get("id") else {**entry, "id": uuid.uuid4().hex}


def _num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0


def meal_totals(meals: list) -> tuple[int, dict]:
    """Total calories and macros across meal entries."""
    def total(key):
        return round(sum(_num(e.get("entry", {}).get(key)) for e in meals), 1)

    macros = {
        "protein": total("estimated_protein_g"),
        "carbs": total("estimated_carbs_g"),
        "fat": total("estimated_fat_g"),
    }
    return round(total("estimated_calories")), macros


def recompute_totals(log: DailyLog) -> None:
    log.calories, log.macros = meal_totals(log.meals or [])


def get_log(db: Session, user_id: str, log_date: date) -> DailyLog | None:
    return db.query(DailyLog).filter(DailyLog.user_id == user_id, DailyLog.date == log_date).first()


def append_log_entry(db: Session, user_id: str, log_date: date, entry: dict) -> None:
    """Append one meal/workout entry to the DailyLog for log_date, creating it if needed."""
    log = get_log(db, user_id, log_date)
    if not log:
        log = DailyLog(user_id=user_id, date=log_date, meals=[], workouts=[])
        db.add(log)
        db.flush()  # the session doesn't autoflush; make the row visible to the next get_log

    entry = ensure_entry_id(entry)
    # Reassign (not .append) so SQLAlchemy detects the JSONB change.
    if entry.get("log_type") == "workout":
        log.workouts = (log.workouts or []) + [entry]
    else:
        log.meals = (log.meals or []) + [entry]
    recompute_totals(log)


def plan_entry(log: DailyLog | None, day: str) -> dict | None:
    """The workout entry made by marking `day`'s planned workout complete, if any."""
    for e in (log.workouts or []) if log else []:
        if e.get("source") == "plan" and e.get("plan_day") == day:
            return e
    return None
