import os
import json
from anthropic import Anthropic
from agent.state import AgentState
from agent.tools import lookup_nutrition, search_exercise_info
from agent.config import CLAUDE_MODEL, extract_text, format_message_history

client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

TOOLS = [
    {
        "name": "lookup_nutrition",
        "description": "Look up nutritional info for a food item (calories, protein, carbs, fat per 100g).",
        "input_schema": {
            "type": "object",
            "properties": {"food_name": {"type": "string", "description": "Name of the food to look up"}},
            "required": ["food_name"],
        },
    },
    {
        "name": "search_exercise_info",
        "description": "Get information about exercises, muscle groups targeted, or find exercise alternatives.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Exercise or fitness question"}},
            "required": ["query"],
        },
    },
]

TOOL_FN_MAP = {
    "lookup_nutrition": lambda inp: lookup_nutrition.invoke(inp),
    "search_exercise_info": lambda inp: search_exercise_info.invoke(inp),
}

SYSTEM_PROMPT = """You are a knowledgeable fitness and nutrition assistant.
Answer the user's question using the available tools when helpful.
If the user refers to a meal or workout they already logged (e.g. "that meal"), use the
recently logged entries provided below to identify it instead of asking them to repeat it.
Be concise, accurate, and practical. Under 150 words.
"""


def run(state: AgentState) -> AgentState:
    last_message = state["messages"][-1].content if state["messages"] else ""
    daily_log = state.get("daily_log", [])
    history_text = format_message_history(state.get("messages", []))

    context_parts = []
    if history_text:
        context_parts.append(f"Recent conversation:\n{history_text}")

    recent_entries = daily_log[-5:]
    if recent_entries:
        log_lines = [f"- {e.get('log_type', 'entry')}: {json.dumps(e.get('entry', {}))}" for e in recent_entries]
        context_parts.append("Recently logged entries (most recent last):\n" + "\n".join(log_lines))

    if context_parts:
        user_content = "\n\n".join(context_parts) + f"\n\nUser's question: {last_message}"
    else:
        user_content = last_message

    messages = [{"role": "user", "content": user_content}]

    # Agentic tool-use loop (max 3 turns)
    for _ in range(3):
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=600,
            system=SYSTEM_PROMPT,
            thinking={"type": "disabled"},
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            answer = extract_text(response)
            return {**state, "response": answer}

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    fn = TOOL_FN_MAP.get(block.name)
                    result = fn(block.input) if fn else {"error": "unknown tool"}
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                    })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

    # Fallback if loop exhausted
    return {**state, "response": "I found some information but couldn't compile a full answer. Please try rephrasing."}
