import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from db.session import init_db
from api.config import FRONTEND_ORIGINS
from api.routes import auth, chat, dashboard, logs, strava, plans

SESSION_SECRET = os.getenv("SESSION_SECRET")
if not SESSION_SECRET:
    raise RuntimeError("SESSION_SECRET must be set (a long random string)")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="FitAgent API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Signed session cookie holding the signed-in user's id (and the Strava OAuth state).
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="fitagent_session",
    same_site="lax",
    https_only=COOKIE_SECURE,
    max_age=30 * 24 * 60 * 60,
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(dashboard.router)
app.include_router(strava.router)
app.include_router(plans.router)
app.include_router(logs.router)


@app.get("/health")
def health():
    return {"status": "ok"}
