import secrets

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, StravaAccount
from services import strava_service
from api.auth import get_current_user, session_user
from api.config import FRONTEND_URL

router = APIRouter(prefix="/strava", tags=["strava"])


@router.get("/authorize")
def authorize(request: Request, user: User = Depends(get_current_user)):
    # One-time random state tied to this session; checked in the callback to block forged callbacks.
    state = secrets.token_urlsafe(32)
    request.session["strava_state"] = state
    return RedirectResponse(strava_service.build_authorize_url(state))


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", db: Session = Depends(get_db)):
    error_redirect = RedirectResponse(f"{FRONTEND_URL}/settings?strava=error")
    expected = request.session.pop("strava_state", None)
    user = session_user(request, db)  # also rejects revoked or stale sessions
    # Compare bytes: compare_digest raises TypeError on non-ASCII str input.
    if not code or not expected or not user or not secrets.compare_digest(state.encode(), expected.encode()):
        return error_redirect
    user_id = user.id

    try:
        token_data = strava_service.exchange_code_for_token(code)
    except httpx.HTTPError:
        return error_redirect

    account = db.query(StravaAccount).filter(StravaAccount.user_id == user_id).first()
    athlete_id = str(token_data.get("athlete", {}).get("id", ""))
    if account:
        account.strava_athlete_id = athlete_id
        account.access_token = token_data["access_token"]
        account.refresh_token = token_data["refresh_token"]
        account.expires_at = token_data["expires_at"]
    else:
        account = StravaAccount(
            user_id=user_id,
            strava_athlete_id=athlete_id,
            access_token=token_data["access_token"],
            refresh_token=token_data["refresh_token"],
            expires_at=token_data["expires_at"],
        )
        db.add(account)
    db.commit()

    return RedirectResponse(f"{FRONTEND_URL}/settings?strava=connected")


@router.get("/status")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == user.id).first()
    if not account:
        return {"connected": False}
    return {
        "connected": True,
        "athlete_id": account.strava_athlete_id,
        "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
    }


@router.post("/sync")
def sync(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == user.id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Strava account not connected")

    try:
        synced_count = strava_service.sync_user_activities(db, account)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Strava sync failed: {e}")

    return {"synced_count": synced_count, "last_synced_at": account.last_synced_at.isoformat()}


@router.post("/disconnect")
def disconnect(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == user.id).first()
    if not account:
        return {"connected": False}

    revoked = strava_service.deauthorize(account, db)
    db.delete(account)
    db.commit()
    return {"connected": False, "revoked_on_strava": revoked}
