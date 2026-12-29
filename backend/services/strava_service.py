import os
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from db.models import DailyLog, StravaAccount
from services.logs import ensure_entry_id

STRAVA_CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
STRAVA_CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")
STRAVA_REDIRECT_URI = os.getenv("STRAVA_REDIRECT_URI", "http://localhost:8000/strava/callback")
STRAVA_AUTHORIZE_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
STRAVA_DEAUTHORIZE_URL = "https://www.strava.com/oauth/deauthorize"
STRAVA_ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"

SYNC_DEBOUNCE_SECONDS = 5 * 60
DEFAULT_LOOKBACK_SECONDS = 365 * 24 * 60 * 60  # first-sync-only window: how far back to pull history


def build_authorize_url(state: str) -> str:
    params = {
        "client_id": STRAVA_CLIENT_ID,
        "redirect_uri": STRAVA_REDIRECT_URI,
        "response_type": "code",
        "approval_prompt": "auto",
        "scope": "read,activity:read_all",
        "state": state,
    }
    return f"{STRAVA_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code_for_token(code: str) -> dict:
    resp = httpx.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def refresh_access_token(account: StravaAccount) -> dict:
    resp = httpx.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "refresh_token": account.refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def get_valid_access_token(account: StravaAccount, db: Session) -> str:
    if account.expires_at <= int(time.time()):
        token_data = refresh_access_token(account)
        account.access_token = token_data["access_token"]
        account.refresh_token = token_data["refresh_token"]
        account.expires_at = token_data["expires_at"]
        db.commit()
    return account.access_token


def deauthorize(account: StravaAccount, db: Session) -> bool:
    try:
        access_token = get_valid_access_token(account, db)
        resp = httpx.post(STRAVA_DEAUTHORIZE_URL, params={"access_token": access_token}, timeout=10)
        resp.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def fetch_activities(access_token: str, after_epoch: int) -> list[dict]:
    resp = httpx.get(
        STRAVA_ACTIVITIES_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"after": after_epoch, "per_page": 100},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def activity_to_workout_entry(activity: dict) -> dict:
    distance_m = activity.get("distance", 0)
    return ensure_entry_id({
        "log_type": "workout",
        "source": "strava",
        "external_id": str(activity["id"]),
        "entry": {
            "type": activity.get("name") or activity.get("type", "Workout"),
            "duration_min": round(activity.get("moving_time", 0) / 60),
            "distance_km": round(distance_m / 1000, 2) if distance_m else None,
            "exercises_completed": [],
            "notes": f"Synced from Strava ({activity.get('type', '')})",
        },
    })


def merge_workouts_for_sync(db: Session, user_id: str, activities: list[dict]) -> int:
    by_date = defaultdict(list)
    for activity in activities:
        log_date = date.fromisoformat(activity["start_date_local"][:10])
        by_date[log_date].append(activity_to_workout_entry(activity))

    synced_count = 0
    for log_date, new_entries in by_date.items():
        new_external_ids = {e["external_id"] for e in new_entries}
        log = db.query(DailyLog).filter(DailyLog.user_id == user_id, DailyLog.date == log_date).first()
        if log:
            existing = [
                e for e in (log.workouts or [])
                if not (e.get("source") == "strava" and e.get("external_id") in new_external_ids)
            ]
            log.workouts = existing + new_entries
        else:
            log = DailyLog(user_id=user_id, date=log_date, workouts=new_entries)
            db.add(log)
        synced_count += len(new_entries)

    return synced_count


def sync_user_activities(db: Session, account: StravaAccount) -> int:
    now = datetime.now(timezone.utc)
    if account.last_synced_at is not None:
        elapsed = (now - account.last_synced_at).total_seconds()
        if elapsed < SYNC_DEBOUNCE_SECONDS:
            return 0
        after_epoch = int(account.last_synced_at.timestamp())
    else:
        after_epoch = int(now.timestamp()) - DEFAULT_LOOKBACK_SECONDS

    access_token = get_valid_access_token(account, db)
    activities = fetch_activities(access_token, after_epoch)
    synced_count = merge_workouts_for_sync(db, account.user_id, activities)

    account.last_synced_at = now
    db.commit()
    return synced_count
