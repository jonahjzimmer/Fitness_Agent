from typing import TypedDict, Optional
from langchain_core.messages import BaseMessage


class AgentState(TypedDict):
    messages: list[BaseMessage]
    user_id: str
    today: str                  # ISO date of "today" in the user's time zone
    current_plan: dict          # weekly workout + meal plan
    goal: dict                  # target weight, timeline, activity level
    daily_log: list             # today's meals and workouts
    weekly_summary: dict        # this week's numbers, from services.summary.compute_weekly_summary
    workout_history: list        # past 30 days of daily logs [{date, workouts, calories, macros}]
    backdated_entry: Optional[dict]  # {"date": "YYYY-MM-DD", "log_type", "entry"} for a log not on today
    next_node: str              # routing decision
    response: Optional[str]     # final response to return to user
