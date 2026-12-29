import calendar as cal_module
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, Plan, DailyLog
from api.dates import WEEKDAYS, user_today, week_start as week_start_for
from api.auth import get_current_user
from services.summary import compute_weekly_summary
from services.logs import plan_entry

router = APIRouter()


@router.get("/me/progress")
def get_progress(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user_id = user.id

    today = user_today(user)
    week_start = week_start_for(today)

    plan = (
        db.query(Plan)
        .filter(Plan.user_id == user_id, Plan.week_start == week_start)
        .order_by(Plan.created_at.desc())
        .first()
    )

    daily_log = (
        db.query(DailyLog)
        .filter(DailyLog.user_id == user_id, DailyLog.date == today)
        .first()
    )

    workout_plan = (plan.workout_plan or {}) if plan else {}
    goal = user.goal or {}

    # Per planned day: its date, whether any workout was logged that day, and the entry
    # made by "Mark complete" (so the UI can undo it).
    week_logs = {
        log.date: log
        for log in db.query(DailyLog).filter(
            DailyLog.user_id == user_id,
            DailyLog.date >= week_start,
            DailyLog.date <= week_start + timedelta(days=6),
        )
    }
    plan_days = {}
    for i, day in enumerate(WEEKDAYS):
        day_date = week_start + timedelta(days=i)
        log = week_logs.get(day_date)
        entry = plan_entry(log, day)
        plan_days[day] = {
            "date": str(day_date),
            "completed": bool(log and log.workouts),
            "plan_entry_id": entry.get("id") if entry else None,
        }

    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "goal": goal,
        },
        "current_plan": {
            "workout_plan": workout_plan,
            "meal_plan": plan.meal_plan if plan else {},
            "week_start": str(plan.week_start) if plan else None,
            "days": plan_days,
        },
        "today": {
            "date": str(today),
            "calories": daily_log.calories if daily_log else 0,
            "macros": daily_log.macros if daily_log else {},
            "meals_logged": len(daily_log.meals or []) if daily_log else 0,
            "workouts_logged": len(daily_log.workouts or []) if daily_log else 0,
        },
        "weekly_summary": compute_weekly_summary(db, user_id, week_start, today, workout_plan),
    }


@router.get("/me/logs")
def get_logs(limit: int = Query(7, ge=1, le=90), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user_id = user.id

    logs = (
        db.query(DailyLog)
        .filter(DailyLog.user_id == user_id)
        .order_by(DailyLog.date.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "date": str(log.date),
            "calories": log.calories,
            "macros": log.macros,
            "meals_count": len(log.meals or []),
            "workouts_count": len(log.workouts or []),
        }
        for log in logs
    ]


@router.get("/me/workouts/calendar")
def get_workout_calendar(
    year: int,
    month: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_id = user.id
    if not (1 <= month <= 12):
        raise HTTPException(status_code=422, detail="month must be 1-12")

    first_day = date(year, month, 1)
    last_day = date(year, month, cal_module.monthrange(year, month)[1])

    logs = (
        db.query(DailyLog)
        .filter(
            DailyLog.user_id == user_id,
            DailyLog.date >= first_day,
            DailyLog.date <= last_day,
        )
        .order_by(DailyLog.date.asc())
        .all()
    )

    return [
        {
            "date": str(log.date),
            "workout_count": len(log.workouts or []),
            "workouts": [
                {
                    "type": w.get("entry", {}).get("type") or w.get("entry", {}).get("workout_type", "Workout"),
                    "duration_min": w.get("entry", {}).get("duration_min"),
                    "distance_km": w.get("entry", {}).get("distance_km"),
                    "exercises_completed": w.get("entry", {}).get("exercises_completed", []),
                    "notes": w.get("entry", {}).get("notes", ""),
                }
                for w in (log.workouts or [])
            ],
        }
        for log in logs
    ]
