import os
import re
import json
from datetime import date, timedelta
from anthropic import Anthropic
from agent.state import AgentState
from agent.config import CLAUDE_MODEL, extract_text, format_message_history

client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """You are a fitness logging assistant. You MUST output ONLY a valid JSON object. No prose, no explanation, no markdown code fences, no text before or after the JSON. Your entire response must be parseable by json.loads().

Parse the user's message and extract meal or workout information. When the user refers to a scheduled workout (e.g. "Wednesday workout"), use the provided workout plan to fill in the exercises.

Output this exact JSON structure:
{
  "response": "Logged! Here's what I recorded...",
  "log_date": "YYYY-MM-DD",
  "log_type": "meal" or "workout",
  "entry": {
    // For meals:
    "name": "food name",
    "estimated_calories": 350,
    "estimated_protein_g": 30,
    "estimated_carbs_g": 40,
    "estimated_fat_g": 10,
    "notes": ""
    // For workouts:
    // "type": "Push Day",
    // "exercises_completed": ["Bench Press", "Overhead Press"],
    // "duration_min": 60,
    // "notes": ""
  },
  "daily_totals": {
    "calories": 1200,
    "protein_g": 90,
    "carbs_g": 140,
    "fat_g": 35
  }
}

Estimate nutrition values based on typical serving sizes when exact amounts aren't given.
Add the new entry to the running daily totals from the context provided.

Choosing "log_date" — use the date reference in the context, never guess:
- No date mentioned → today's date.
- "yesterday" / "last night" → yesterday's date.
- A bare weekday ("Monday", "on Saturday") → the most recent date with that weekday, today included.
- An explicit date ("the 12th", "Dec 3") → the most recent past date that matches.
- If log_date is not today, the "response" must name the day, e.g. "Logged for Monday, Dec 14: ...".
- A named scheduled workout ("Monday's workout") still uses the workout plan to fill in exercises.
- "daily_totals" only matters for today; for other dates just echo the new entry's values.
"""

DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
MAX_BACKDATE_DAYS = 365


def _date_reference(today: date) -> str:
    """Explicit list of recent dates so the model doesn't have to do calendar math."""
    recent = []
    for i in range(1, 8):
        d = today - timedelta(days=i)
        label = f"{d.strftime('%A')} {d.isoformat()}"
        if i == 1:
            label += " (yesterday)"
        recent.append(label)
    return f"Today: {today.strftime('%A')} {today.isoformat()}\nRecent dates: {', '.join(recent)}\n"


def _resolve_log_date(raw, today: date) -> tuple[date | None, str | None]:
    """Validate the model's log_date. Returns (date, None) or (None, clarifying message)."""
    if not raw:
        return today, None
    try:
        log_date = date.fromisoformat(str(raw)[:10])
    except ValueError:
        return today, None
    if log_date > today:
        return None, "I can't log entries for future dates. Which day did you mean?"
    if (today - log_date).days > MAX_BACKDATE_DAYS:
        return None, "That's more than a year ago, so I can't log it. Which day did you mean?"
    return log_date, None


def run(state: AgentState) -> AgentState:
    last_message = state["messages"][-1].content if state["messages"] else ""
    daily_log = state.get("daily_log", [])
    goal = state.get("goal", {})

    # Build running totals context
    total_cal = sum(
        e.get("entry", {}).get("estimated_calories", 0)
        for e in daily_log
        if e.get("log_type") == "meal"
    )
    total_protein = sum(
        e.get("entry", {}).get("estimated_protein_g", 0)
        for e in daily_log
        if e.get("log_type") == "meal"
    )

    # Build workout plan context so agent knows what each day's workout contains
    current_plan = state.get("current_plan", {})
    # Handle both flat (DB-loaded) and nested (in-session after planning node) shapes
    workout_days = current_plan.get("workout_plan", current_plan)
    workout_plan_context = ""
    plan_lines = []
    for day, day_data in workout_days.items():
        if day not in DAYS or not isinstance(day_data, dict):
            continue
        focus = day_data.get("focus", "")
        exercises = day_data.get("exercises", [])
        if not exercises and not focus:
            continue
        exercise_names = ", ".join(ex.get("name", "") for ex in exercises if ex.get("name"))
        line = f"  {day.capitalize()}: {focus}"
        if exercise_names:
            line += f" — {exercise_names}"
        plan_lines.append(line)
    if plan_lines:
        workout_plan_context = "Current weekly workout plan:\n" + "\n".join(plan_lines) + "\n"

    conversation_history = format_message_history(state.get("messages", []))
    conversation_context = f"Recent conversation:\n{conversation_history}\n" if conversation_history else ""

    today = date.today()
    context = (
        f"{conversation_context}"
        f"{_date_reference(today)}"
        f"{workout_plan_context}"
        f"Daily calorie target: {goal.get('daily_calorie_target', 'not set')}\n"
        f"Protein target: {goal.get('daily_protein_target_g', 'not set')}g\n"
        f"Calories logged so far today: {total_cal}\n"
        f"Protein logged so far today: {total_protein}g\n"
        f"Entries so far: {json.dumps(daily_log[-5:])}\n"
    )

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=600,
        system=SYSTEM_PROMPT,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": f"{context}\nUser message: {last_message}"}],
    )

    raw = extract_text(response).strip()
    parsed = None

    # Tier 1: clean JSON (expected path after prompt fix)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Tier 2: strip markdown fences
    if parsed is None:
        try:
            fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
            if fence_match:
                parsed = json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    # Tier 3: extract any JSON object from mixed text
    if parsed is None:
        try:
            obj_match = re.search(r"\{.*\}", raw, re.DOTALL)
            if obj_match:
                parsed = json.loads(obj_match.group())
        except json.JSONDecodeError:
            pass

    if parsed is None:
        return {**state, "response": "I had trouble logging that. Could you rephrase?"}

    log_date, clarification = _resolve_log_date(parsed.get("log_date"), today)
    if clarification:
        return {**state, "response": clarification}

    new_entry = {
        "log_type": parsed.get("log_type", "meal"),
        "entry": parsed.get("entry", {}),
    }
    response_text = parsed.get("response", "Logged!")

    if log_date != today:
        # Saved to that date's DailyLog by _persist_state; today's log is untouched.
        return {
            **state,
            "backdated_entry": {"date": log_date.isoformat(), **new_entry},
            "response": response_text,
        }

    return {
        **state,
        "daily_log": daily_log + [new_entry],
        "response": response_text,
    }
