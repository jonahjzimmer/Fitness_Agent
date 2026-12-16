import os
from langchain_core.messages import AIMessage

CLAUDE_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")


def extract_text(response) -> str:
    return next((b.text for b in response.content if hasattr(b, "text")), "")


def format_workout_history(workout_history: list) -> str:
    """Render [{date, workouts: [...]}, ...] as one readable line per workout."""
    lines = []
    for day in workout_history:
        for w in day.get("workouts", []):
            ex = w.get("entry", w)
            if not isinstance(ex, dict):
                continue
            workout_type = ex.get("type", "workout")
            exercises = ex.get("exercises_completed", [])
            duration = ex.get("duration_min", "")
            line = f"{day['date']}: {workout_type} ({duration}min)"
            if exercises:
                line += f" - {', '.join(exercises)}"
            lines.append(line)
    return "\n".join(lines) if lines else "No historical workouts recorded."


def format_message_history(messages: list) -> str:
    """Render all but the last message (the current turn) as a plain-text transcript."""
    prior = messages[:-1] if messages else []
    if not prior:
        return ""
    lines = []
    for m in prior:
        speaker = "Assistant" if isinstance(m, AIMessage) else "User"
        lines.append(f"{speaker}: {m.content}")
    return "\n".join(lines)
