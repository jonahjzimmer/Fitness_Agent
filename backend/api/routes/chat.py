from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from langchain_core.messages import HumanMessage, AIMessage

from db.session import get_db
from db.models import User, Plan, DailyLog, Conversation, ChatMessage
from agent.graph import app as agent_app
from agent.state import AgentState
from api.dates import user_today, week_start as week_start_for
from api.auth import get_current_user, require_llm_access
from services.logs import append_log_entry, ensure_entry_id, get_log, recompute_totals
from services.summary import compute_weekly_summary

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class ChatResponse(BaseModel):
    response: str
    next_node: str
    conversation_id: str


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: str


class UpdateConversationRequest(BaseModel):
    title: str


def workout_history(user_id: str, db: Session, today: date, days: int = 30) -> list[dict]:
    """Daily logs from the past `days` days (excluding today), oldest first."""
    logs = (
        db.query(DailyLog)
        .filter(
            DailyLog.user_id == user_id,
            DailyLog.date >= today - timedelta(days=days),
            DailyLog.date < today,
        )
        .order_by(DailyLog.date.asc())
        .all()
    )
    return [
        {
            "date": str(log.date),
            "workouts": log.workouts or [],
            "calories": log.calories or 0,
            "macros": log.macros or {},
        }
        for log in logs
    ]


def _load_state(user: User, db: Session, today: date) -> AgentState:
    week_start = week_start_for(today)

    plan = (
        db.query(Plan)
        .filter(Plan.user_id == user.id, Plan.week_start == week_start)
        .order_by(Plan.created_at.desc())
        .first()
    )
    daily_log = get_log(db, user.id, today)
    workout_plan = (plan.workout_plan or {}) if plan else {}

    return AgentState(
        messages=[],
        user_id=user.id,
        today=today.isoformat(),
        # Always the nested shape the planning node produces.
        current_plan={"workout_plan": workout_plan, "meal_plan": plan.meal_plan or {}} if plan else {},
        goal=user.goal or {},
        daily_log=(daily_log.meals or []) + (daily_log.workouts or []) if daily_log else [],
        weekly_summary=compute_weekly_summary(db, user.id, week_start, today, workout_plan),
        workout_history=workout_history(user.id, db, today),
        backdated_entry=None,
        next_node="",
        response=None,
    )


def _persist_state(user_id: str, result: AgentState, db: Session, today: date):
    week_start = week_start_for(today)
    node = result.get("next_node")

    # Update user goal if changed
    if result.get("goal"):
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            user.goal = result["goal"]

    # Only the planning node changes the plan.
    if node == "planning" and result.get("current_plan"):
        plan = (
            db.query(Plan)
            .filter(Plan.user_id == user_id, Plan.week_start == week_start)
            .first()
        )
        cp = result["current_plan"]
        if plan:
            plan.workout_plan = cp.get("workout_plan", plan.workout_plan)
            plan.meal_plan = cp.get("meal_plan", plan.meal_plan)
        else:
            db.add(Plan(
                user_id=user_id,
                week_start=week_start,
                workout_plan=cp.get("workout_plan", {}),
                meal_plan=cp.get("meal_plan", {}),
            ))

    # Only the logging node changes today's log.
    if node == "logging" and result.get("daily_log") is not None:
        log = get_log(db, user_id, today)
        if not log:
            log = DailyLog(user_id=user_id, date=today)
            db.add(log)
        entries = [ensure_entry_id(e) for e in result["daily_log"]]
        log.meals = [e for e in entries if e.get("log_type") == "meal"]
        log.workouts = [e for e in entries if e.get("log_type") == "workout"]
        recompute_totals(log)

    # A log entry the user dated to another day ("yesterday I ...")
    backdated = result.get("backdated_entry")
    if backdated:
        append_log_entry(
            db,
            user_id,
            date.fromisoformat(backdated["date"]),
            {"log_type": backdated["log_type"], "entry": backdated["entry"]},
        )

    db.commit()


def _owned_conversation(conversation_id: str, user: User, db: Session) -> Conversation:
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo or convo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return convo


def _convo_out(c: Conversation) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        title=c.title,
        created_at=c.created_at.isoformat(),
        updated_at=c.updated_at.isoformat(),
    )


@router.get("/chat/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convos = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [_convo_out(c) for c in convos]


@router.post("/chat/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convo = Conversation(user_id=user.id, title="New Chat")
    db.add(convo)
    db.commit()
    db.refresh(convo)
    return _convo_out(convo)


@router.patch("/chat/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: str,
    req: UpdateConversationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = _owned_conversation(conversation_id, user, db)

    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    convo.title = title[:100]
    db.commit()
    db.refresh(convo)
    return _convo_out(convo)


@router.delete("/chat/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    convo = _owned_conversation(conversation_id, user, db)
    db.delete(convo)
    db.commit()


@router.get("/chat/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def get_conversation_messages(
    conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    convo = _owned_conversation(conversation_id, user, db)
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            created_at=m.created_at.isoformat(),
        )
        for m in convo.messages
    ]


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest, user: User = Depends(require_llm_access), db: Session = Depends(get_db)):
    # Resolve or create conversation
    if req.conversation_id:
        convo = _owned_conversation(req.conversation_id, user, db)
    else:
        convo = Conversation(user_id=user.id, title="New Chat")
        db.add(convo)
        db.flush()

    # Auto-title on first message
    if convo.title == "New Chat":
        raw = req.message.strip()
        convo.title = (raw[:40] + "...") if len(raw) > 40 else raw

    # Load recent history for this conversation before appending the new message
    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == convo.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(20)
        .all()
    )
    history_messages = [
        AIMessage(content=m.content) if m.role == "ai" else HumanMessage(content=m.content)
        for m in reversed(history_rows)
    ]

    # Persist human message
    db.add(ChatMessage(conversation_id=convo.id, role="human", content=req.message))

    today = user_today(user)
    state = _load_state(user, db, today)
    state["messages"] = history_messages + [HumanMessage(content=req.message)]

    result = agent_app.invoke(state)

    _persist_state(user.id, result, db, today)

    ai_response = result.get("response", "Something went wrong. Please try again.")

    # Persist AI message and touch updated_at
    db.add(ChatMessage(conversation_id=convo.id, role="ai", content=ai_response))
    convo.updated_at = datetime.utcnow()
    db.commit()

    return ChatResponse(
        response=ai_response,
        next_node=result.get("next_node", ""),
        conversation_id=convo.id,
    )
