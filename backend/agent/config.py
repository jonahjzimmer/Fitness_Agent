import os
from langchain_core.messages import AIMessage

CLAUDE_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")


def extract_text(response) -> str:
    return next((b.text for b in response.content if hasattr(b, "text")), "")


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
