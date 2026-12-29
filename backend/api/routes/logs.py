"""View, edit and delete single meal/workout entries in a day's log."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, DailyLog
from api.auth import get_current_user
from services.logs import ensure_entry_id, get_log, recompute_totals

router = APIRouter(prefix="/me/logs", tags=["logs"])

# Fields a user may change, by entry type, and how to coerce each.
NUMBER, TEXT, TEXT_LIST = "number", "text", "text_list"
EDITABLE_FIELDS = {
    "meal": {
        "name": TEXT,
        "estimated_calories": NUMBER,
        "estimated_protein_g": NUMBER,
        "estimated_carbs_g": NUMBER,
        "estimated_fat_g": NUMBER,
        "notes": TEXT,
    },
    "workout": {
        "type": TEXT,
        "duration_min": NUMBER,
        "distance_km": NUMBER,
        "exercises_completed": TEXT_LIST,
        "notes": TEXT,
    },
}


class EntryUpdate(BaseModel):
    entry: dict


def _coerce(field: str, kind: str, value):
    if value is None:
        return None
    if kind == NUMBER:
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"{field} must be a number")
        if number < 0:
            raise HTTPException(status_code=422, detail=f"{field} cannot be negative")
        return int(number) if number.is_integer() else round(number, 2)
    if kind == TEXT_LIST:
        if not isinstance(value, list):
            raise HTTPException(status_code=422, detail=f"{field} must be a list")
        return [str(v).strip()[:200] for v in value if str(v).strip()]
    return str(value).strip()[:500]


def _owned_log(db: Session, user: User, log_date: date) -> DailyLog:
    log = get_log(db, user.id, log_date)
    if not log:
        raise HTTPException(status_code=404, detail="No log for that day")
    return log


def _find(log: DailyLog, entry_id: str) -> tuple[str, int]:
    """("meals" | "workouts", index) of the entry, or 404."""
    for attr in ("meals", "workouts"):
        for i, e in enumerate(getattr(log, attr) or []):
            if e.get("id") == entry_id:
                return attr, i
    raise HTTPException(status_code=404, detail="Entry not found")


def _log_out(log_date: date, log: DailyLog | None) -> dict:
    return {
        "date": str(log_date),
        "calories": log.calories if log else 0,
        "macros": (log.macros or {}) if log else {},
        "meals": (log.meals or []) if log else [],
        "workouts": (log.workouts or []) if log else [],
    }


@router.get("/{log_date}")
def get_day(log_date: date, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log = get_log(db, user.id, log_date)
    if log:
        # Entries saved before ids existed get one now, so they can be edited.
        meals = [ensure_entry_id(e) for e in log.meals or []]
        workouts = [ensure_entry_id(e) for e in log.workouts or []]
        if meals != (log.meals or []) or workouts != (log.workouts or []):
            log.meals, log.workouts = meals, workouts
            db.commit()
    return _log_out(log_date, log)


@router.patch("/{log_date}/entries/{entry_id}")
def update_entry(
    log_date: date,
    entry_id: str,
    req: EntryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log = _owned_log(db, user, log_date)
    attr, i = _find(log, entry_id)
    entries = list(getattr(log, attr))
    item = entries[i]
    allowed = EDITABLE_FIELDS["workout" if attr == "workouts" else "meal"]

    unknown = set(req.entry) - set(allowed)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Can't edit: {', '.join(sorted(unknown))}")

    changes = {field: _coerce(field, allowed[field], value) for field, value in req.entry.items()}
    entries[i] = {**item, "entry": {**item.get("entry", {}), **changes}}
    setattr(log, attr, entries)  # reassign so SQLAlchemy sees the JSONB change
    recompute_totals(log)
    db.commit()
    return _log_out(log_date, log)


@router.delete("/{log_date}/entries/{entry_id}")
def delete_entry(
    log_date: date, entry_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    log = _owned_log(db, user, log_date)
    attr, i = _find(log, entry_id)
    entries = list(getattr(log, attr))
    del entries[i]
    setattr(log, attr, entries)
    recompute_totals(log)
    db.commit()
    return _log_out(log_date, log)
