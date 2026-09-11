import os

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User, StravaAccount
from services import strava_service

router = APIRouter(prefix="/strava", tags=["strava"])

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")


class UserIdRequest(BaseModel):
    user_id: str


@router.get("/authorize")
def authorize(user_id: str, db: Session = Depends(get_db)):
    if not db.query(User).filter(User.id == user_id).first():
        raise HTTPException(status_code=404, detail="User not found")
    return RedirectResponse(strava_service.build_authorize_url(user_id))


@router.get("/callback")
def callback(code: str, state: str, db: Session = Depends(get_db)):
    user_id = state
    try:
        token_data = strava_service.exchange_code_for_token(code)
    except httpx.HTTPError:
        return RedirectResponse(f"{FRONTEND_URL}/settings?strava=error")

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
def status(user_id: str, db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == user_id).first()
    if not account:
        return {"connected": False}
    return {
        "connected": True,
        "athlete_id": account.strava_athlete_id,
        "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
    }


@router.post("/sync")
def sync(req: UserIdRequest, db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == req.user_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Strava account not connected")

    try:
        synced_count = strava_service.sync_user_activities(db, account)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Strava sync failed: {e}")

    return {"synced_count": synced_count, "last_synced_at": account.last_synced_at.isoformat()}


@router.post("/disconnect")
def disconnect(req: UserIdRequest, db: Session = Depends(get_db)):
    account = db.query(StravaAccount).filter(StravaAccount.user_id == req.user_id).first()
    if not account:
        return {"connected": False}

    revoked = strava_service.deauthorize(account, db)
    db.delete(account)
    db.commit()
    return {"connected": False, "revoked_on_strava": revoked}
