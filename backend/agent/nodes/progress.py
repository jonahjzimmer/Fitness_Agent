import os
import json
from datetime import date
from anthropic import Anthropic
from agent.state import AgentState
from agent.config import CLAUDE_MODEL, extract_text, format_message_history

client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """You are a fitness progress analyst. Given the user's goal, today's planned workout
(from their current plan), today's log, weekly summary, and workout history, provide an honest and
motivating progress assessment.

Today's planned workout comes from the user's actual schedule — treat it as the source of truth for
questions like "do I have a workout today" or "what's on my plan today". Answer those directly with
what's scheduled (or that it's a rest day). Only separately note whether it's been logged yet as a
secondary point, not the headline of your answer.

When workout history is provided, analyze strength progression (weight increases, volume changes) and
consistency (workouts per week). Be specific — name the exercises and the actual numbers.
Highlight wins, flag areas that need attention, and give one actionable tip.
Keep the response conversational and under 250 words.
"""


def run(state: AgentState) -> AgentState:
    last_message = state["messages"][-1].content if state["messages"] else ""
    goal = state.get("goal", {})
    daily_log = state.get("daily_log", [])
    weekly_summary = state.get("weekly_summary", {})
    current_plan = state.get("current_plan", {})

    workout_history = state.get("workout_history", [])

    # Compute today's totals
    meals_today = [e for e in daily_log if e.get("log_type") == "meal"]
    workouts_today = [e for e in daily_log if e.get("log_type") == "workout"]
    calories_today = sum(e.get("entry", {}).get("estimated_calories", 0) for e in meals_today)
    protein_today = sum(e.get("entry", {}).get("estimated_protein_g", 0) for e in meals_today)

    # Look up today's scheduled workout from the plan (keyed by lowercase day name)
    today_name = date.today().strftime("%A").lower()
    todays_planned_workout = current_plan.get(today_name)
    planned_workout_text = (
        json.dumps(todays_planned_workout) if todays_planned_workout else "No workout scheduled today (rest day)."
    )

    # Build human-readable workout history
    history_lines = []
    for entry in workout_history:
        for w in entry.get("workouts", []):
            ex = w.get("entry", w)
            if not isinstance(ex, dict):
                continue
            workout_type = ex.get("type", "workout")
            exercises = ex.get("exercises_completed", [])
            duration = ex.get("duration_min", "")
            if exercises:
                history_lines.append(
                    f"{entry['date']}: {workout_type} ({duration}min) - {', '.join(exercises)}"
                )
            else:
                history_lines.append(f"{entry['date']}: {workout_type} ({duration}min)")

    history_text = "\n".join(history_lines) if history_lines else "No historical workouts recorded."
    conversation_history = format_message_history(state.get("messages", []))
    conversation_context = f"Recent conversation:\n{conversation_history}\n\n" if conversation_history else ""

    context = f"""{conversation_context}Goal: {json.dumps(goal)}
Today's planned workout ({today_name}): {planned_workout_text}
Today's nutrition: {calories_today} calories, {protein_today}g protein
Meals logged today: {len(meals_today)}
Workouts logged today: {len(workouts_today)}
Weekly summary: {json.dumps(weekly_summary)}

Workout history (last 30 days):
{history_text}

User's question: {last_message}
"""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=400,
        system=SYSTEM_PROMPT,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": context}],
    )

    answer = extract_text(response).strip()

    # Update weekly summary with fresh computed totals
    updated_summary = {
        **weekly_summary,
        "today_calories": calories_today,
        "today_protein_g": protein_today,
        "today_meals_logged": len(meals_today),
        "today_workouts_logged": len(workouts_today),
    }

    return {**state, "response": answer, "weekly_summary": updated_summary}
