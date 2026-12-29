"""Session-based auth helpers. The signed-in user comes from the session cookie, never the client."""
import os

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User
from api.dates import valid_timezone

TIMEZONE_HEADER = "X-Timezone"


def _allowed_emails() -> set[str]:
    raw = os.getenv("LLM_ALLOWED_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def llm_allowed(user: User) -> bool:
    """Whether this user may use endpoints that call Claude."""
    return (user.email or "").lower() in _allowed_emails()


def start_session(request: Request, user: User) -> None:
    request.session.clear()  # fresh session on login
    request.session["user_id"] = user.id
    request.session["sv"] = user.session_version


def session_user(request: Request, db: Session) -> User | None:
    """The signed-in user, or None if the session is missing, stale or revoked (clears it in that case)."""
    user_id = request.session.get("user_id")
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    if not user or request.session.get("sv") != user.session_version:
        request.session.pop("user_id", None)
        request.session.pop("sv", None)
        return None
    return user


def save_timezone(request: Request, user: User, db: Session) -> None:
    """Remember the browser's time zone (sent on every request) so "today" matches the user's day."""
    tz = valid_timezone(request.headers.get(TIMEZONE_HEADER))
    if tz and tz != user.timezone:
        user.timezone = tz
        db.commit()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = session_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Not signed in")
    save_timezone(request, user, db)
    return user


def require_llm_access(user: User = Depends(get_current_user)) -> User:
    if not llm_allowed(user):
        raise HTTPException(status_code=403, detail="llm_not_allowed")
    return user
