from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, Plan, Conversation, ChatMessage
from api.dates import WEEKDAYS, user_today, week_start as week_start_for
from api.auth import get_current_user, require_llm_access
from api.routes.chat import workout_history
from agent.nodes.planning import generate_weekly_plan
from services.logs import append_log_entry, get_log, plan_entry

router = APIRouter()

def _plan_for_week(user_id: str, week_start: date, db: Session) -> Plan | None:
    return (
        db.query(Plan)
        .filter(Plan.user_id == user_id, Plan.week_start == week_start)
        .first()
    )


def _latest_previous_plan(user_id: str, week_start: date, db: Session) -> Plan | None:
    return (
        db.query(Plan)
        .filter(Plan.user_id == user_id, Plan.week_start < week_start)
        .order_by(Plan.week_start.desc(), Plan.created_at.desc())
        .first()
    )


def format_plan_for_chat(workout_plan: dict) -> str:
    """One line per day, e.g. 'Monday — Push: Bench Press 4×8-10, Overhead Press 3×8-10'."""
    lines = []
    for day in WEEKDAYS:
        day_plan = workout_plan.get(day)
        if not isinstance(day_plan, dict):
            continue
        focus = day_plan.get("focus") or "Rest"
        exercises = [
            f"{ex.get('name')} {ex.get('sets')}×{ex.get('reps')}"
            for ex in day_plan.get("exercises", [])
            if isinstance(ex, dict) and ex.get("name")
        ]
        line = f"{day.capitalize()} — {focus}"
        if exercises:
            line += ": " + ", ".join(exercises)
        lines.append(line)
    return "\n".join(lines)


@router.get("/me/plan/weekly-status")
def weekly_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user_id = user.id
    week_start = week_start_for(user_today(user))

    has_current = _plan_for_week(user_id, week_start, db) is not None
    onboarded = bool((user.goal or {}).get("onboarding_complete")) or (
        _latest_previous_plan(user_id, week_start, db) is not None
    )

    return {"needs_plan": onboarded and not has_current, "week_start": str(week_start)}


@router.post("/me/plan/weekly")
def create_weekly_plan(user: User = Depends(require_llm_access), db: Session = Depends(get_db)):
    user_id = user.id
    today = user_today(user)
    week_start = week_start_for(today)

    # Idempotent: StrictMode double-effects / multiple tabs may call this twice.
    if _plan_for_week(user_id, week_start, db):
        return {"status": "exists", "week_start": str(week_start)}

    previous = _latest_previous_plan(user_id, week_start, db)
    previous_plan = (
        {"week_start": str(previous.week_start), "workout_plan": previous.workout_plan, "meal_plan": previous.meal_plan}
        if previous
        else {}
    )
    goal = user.goal or {}

    parsed = generate_weekly_plan(goal, previous_plan, workout_history(user_id, db, today, days=28), week_start)
    if parsed is None:
        raise HTTPException(status_code=502, detail="Plan generation failed")

    # Re-check after the slow model call in case a concurrent request already saved one.
    db.expire_all()
    if _plan_for_week(user_id, week_start, db):
        return {"status": "exists", "week_start": str(week_start)}

    workout_plan = parsed["workout_plan"]
    db.add(Plan(
        user_id=user_id,
        week_start=week_start,
        workout_plan=workout_plan,
        meal_plan=parsed.get("meal_plan") or (previous.meal_plan if previous else {}),
    ))

    if isinstance(parsed.get("goal"), dict):
        user.goal = {**goal, **parsed["goal"]}

    intro = parsed.get("response") or "Here's your plan for the new week!"
    convo = Conversation(
        user_id=user_id,
        title=f"Plan: week of {week_start.strftime('%b')} {week_start.day}",
    )
    db.add(convo)
    db.flush()
    db.add(ChatMessage(
        conversation_id=convo.id,
        role="ai",
        content=f"{intro}\n\n{format_plan_for_chat(workout_plan)}",
    ))
    convo.updated_at = datetime.utcnow()
    db.commit()

    return {"status": "created", "conversation_id": convo.id, "week_start": str(week_start)}


@router.post("/me/plan/days/{day}/complete")
def complete_planned_day(day: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Log this week's planned workout for `day` as done, on that day's date."""
    day = day.lower()
    if day not in WEEKDAYS:
        raise HTTPException(status_code=422, detail="day must be a weekday name")

    today = user_today(user)
    week_start = week_start_for(today)
    plan = (
        db.query(Plan)
        .filter(Plan.user_id == user.id, Plan.week_start == week_start)
        .order_by(Plan.created_at.desc())
        .first()
    )
    day_plan = ((plan.workout_plan or {}) if plan else {}).get(day)
    if not isinstance(day_plan, dict) or not day_plan.get("exercises"):
        raise HTTPException(status_code=404, detail="No planned workout for that day")

    log_date = week_start + timedelta(days=WEEKDAYS.index(day))

    existing = plan_entry(get_log(db, user.id, log_date), day)
    if not existing:
        append_log_entry(db, user.id, log_date, {
            "log_type": "workout",
            "source": "plan",
            "plan_day": day,
            "entry": {
                "type": day_plan.get("focus") or "Workout",
                "exercises_completed": [
                    ex.get("name") for ex in day_plan["exercises"] if isinstance(ex, dict) and ex.get("name")
                ],
                "notes": "",
            },
        })
        db.commit()
        existing = plan_entry(get_log(db, user.id, log_date), day)
    return {"day": day, "date": str(log_date), "entry_id": existing.get("id") if existing else None}
