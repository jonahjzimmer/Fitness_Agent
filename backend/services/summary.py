from datetime import date, timedelta

from sqlalchemy.orm import Session

from api.dates import WEEKDAYS
from db.models import DailyLog


def compute_weekly_summary(db: Session, user_id: str, week_start: date, today: date, workout_plan: dict) -> dict:
    """This week's numbers, computed from the DailyLog rows from week_start through today.

    workouts_completed counts days with at least one workout, so it compares with
    workouts_planned (days in the plan that have exercises).
    """
    days_elapsed = min(max((today - week_start).days + 1, 1), 7)
    last_day = week_start + timedelta(days=days_elapsed - 1)

    logs = (
        db.query(DailyLog)
        .filter(DailyLog.user_id == user_id, DailyLog.date >= week_start, DailyLog.date <= last_day)
        .all()
    )
    meal_days = [log for log in logs if log.meals]
    avg_calories = round(sum(log.calories or 0 for log in meal_days) / len(meal_days)) if meal_days else None
    avg_protein = (
        round(sum((log.macros or {}).get("protein") or 0 for log in meal_days) / len(meal_days), 1)
        if meal_days else None
    )

    planned_days = [
        i for i, day in enumerate(WEEKDAYS)
        if isinstance((workout_plan or {}).get(day), dict) and workout_plan[day].get("exercises")
    ]

    return {
        "week_start": str(week_start),
        "days_elapsed": days_elapsed,
        "days_with_meals": len(meal_days),
        "avg_calories": avg_calories,
        "avg_protein_g": avg_protein,
        "workouts_completed": sum(1 for log in logs if log.workouts),
        "workouts_planned": len(planned_days),
        "planned_so_far": sum(1 for i in planned_days if i < days_elapsed),
    }
