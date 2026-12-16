from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, Plan, Conversation, ChatMessage
from api.dates import week_start as week_start_for
from api.routes.chat import workout_history
from agent.nodes.planning import generate_weekly_plan

router = APIRouter()

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _get_user(user_id: str, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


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
    for day in DAYS:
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


@router.get("/users/{user_id}/plan/weekly-status")
def weekly_status(user_id: str, db: Session = Depends(get_db)):
    user = _get_user(user_id, db)
    week_start = week_start_for(date.today())

    has_current = _plan_for_week(user_id, week_start, db) is not None
    onboarded = bool((user.goal or {}).get("onboarding_complete")) or (
        _latest_previous_plan(user_id, week_start, db) is not None
    )

    return {"needs_plan": onboarded and not has_current, "week_start": str(week_start)}


@router.post("/users/{user_id}/plan/weekly")
def create_weekly_plan(user_id: str, db: Session = Depends(get_db)):
    user = _get_user(user_id, db)
    week_start = week_start_for(date.today())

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

    parsed = generate_weekly_plan(goal, previous_plan, workout_history(user_id, db, days=28), week_start)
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
