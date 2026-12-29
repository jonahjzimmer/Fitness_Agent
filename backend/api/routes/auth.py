import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from db.session import get_db
from db.models import User
from api.auth import get_current_user, llm_allowed, save_timezone, session_user, start_session

router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")


class GoogleLoginRequest(BaseModel):
    credential: str  # the ID token from Google Identity Services


def _user_out(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "llm_allowed": llm_allowed(user)}


def _email_taken(db: Session, email: str, exclude_user_id: str | None = None) -> bool:
    q = db.query(User).filter(func.lower(User.email) == email.lower())
    if exclude_user_id:
        q = q.filter(User.id != exclude_user_id)
    return q.first() is not None


@router.post("/google")
def google_login(req: GoogleLoginRequest, request: Request, db: Session = Depends(get_db)):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID is not configured")
    try:
        claims = id_token.verify_oauth2_token(req.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except google_exceptions.TransportError:  # subclass of GoogleAuthError, so check it first
        raise HTTPException(status_code=503, detail="Could not reach Google. Please try again.")
    except (ValueError, google_exceptions.GoogleAuthError):
        raise HTTPException(status_code=401, detail="Invalid Google credential")

    sub = claims.get("sub")
    email = (claims.get("email") or "").strip()
    if not sub or not email or not claims.get("email_verified"):
        raise HTTPException(status_code=401, detail="Google account email is not verified")

    # Accounts are keyed by Google's stable account id. The only email-based match is
    # claiming a pre-Google account that has never been linked (google_sub is NULL);
    # Google has verified the email, so the signer-in owns that address.
    user = db.query(User).filter(User.google_sub == sub).first()
    if user:
        if user.email != email and not _email_taken(db, email, exclude_user_id=user.id):
            user.email = email
            db.commit()
    else:
        existing = db.query(User).filter(func.lower(User.email) == email.lower()).first()
        if existing and existing.google_sub is None:
            existing.google_sub = sub
            db.commit()
            user = existing
        elif existing:
            # Email belongs to an account already linked to a different Google account.
            raise HTTPException(status_code=409, detail="An account with this email already exists")

    if user is None:
        user = User(
            id=str(uuid.uuid4()),
            google_sub=sub,
            name=claims.get("name") or email.split("@")[0],
            email=email,
            goal={},
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    save_timezone(request, user, db)
    start_session(request, user)
    return _user_out(user)


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    # Bump the version so every cookie issued for this user (including copies) stops working.
    user = session_user(request, db)
    if user:
        user.session_version += 1
        db.commit()
    request.session.clear()
    return {"ok": True}
