"""
api/main.py  -  IPL InsightX FastAPI backend
============================================
Run with:         uvicorn api.main:app --reload --port 8000
Swagger docs:      http://localhost:8000/docs

Three kinds of endpoints:
  1. Public      : /health, /status
  2. Developer   : /auth/register, /auth/login, /account/*   (login token = Bearer)
  3. Data API    : /api/*      (X-API-Key header required, rate limit + monthly quota)
"""
from __future__ import annotations

import os
import sys
import time
from collections import defaultdict, deque
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so that `src` can be imported

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from . import db, services as sv
from .security import (hash_password, new_api_key, new_session_token, sha256, verify_password)
from .spec import ENDPOINT_COUNT

VERSION = "1.0.0"
FREE_MONTHLY_LIMIT = int(os.environ.get("IPL_FREE_MONTHLY_LIMIT", 1000))
RATE_PER_MIN = int(os.environ.get("IPL_RATE_PER_MIN", 30))
SESSION_DAYS = 7

app = FastAPI(title="IPL InsightX API", version=VERSION,
              description="IPL data, analytics and ML predictions. Send your key in the `X-API-Key` header for data endpoints.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer = HTTPBearer(auto_error=False)


# ----------------------------------------------------------------------------
# Uniform error format:  {"error": {"status": 404, "message": "..."}}
# ----------------------------------------------------------------------------
def _err(status: int, message: str, headers: dict | None = None):
    return JSONResponse({"error": {"status": status, "message": message}}, status_code=status, headers=headers)


@app.exception_handler(HTTPException)
async def http_exc(_, exc: HTTPException):
    return _err(exc.status_code, str(exc.detail), getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_exc(_, exc: RequestValidationError):
    first = exc.errors()[0]
    loc = ".".join(str(x) for x in first["loc"] if x != "body")
    return _err(422, f"Invalid input '{loc}': {first['msg']}")


@app.exception_handler(sv.NotFound)
async def notfound_exc(_, exc):
    return _err(404, str(exc))


@app.exception_handler(sv.Unavailable)
async def unavailable_exc(_, exc):
    return _err(503, str(exc))


# ----------------------------------------------------------------------------
# API key auth + limits (only for /api/*)
# ----------------------------------------------------------------------------
def require_api_key(request: Request, key: str | None = Security(api_key_header)):
    if not key:
        raise HTTPException(401, "API key missing. Send your key in the 'X-API-Key' header.")
    with db.conn() as c:
        row = c.execute("SELECT id, user_id, revoked_at FROM api_keys WHERE key_hash=?", (sha256(key),)).fetchone()
        if not row or row["revoked_at"]:
            raise HTTPException(401, "Invalid ya revoked API key.")
        used = c.execute("SELECT COUNT(*) FROM usage WHERE user_id=? AND ts>=? AND status!=429",
                         (row["user_id"], db.month_start())).fetchone()[0]
        recent = c.execute("SELECT COUNT(*) FROM usage WHERE key_id=? AND ts>=? AND status!=429",
                           (row["id"], db.minute_ago())).fetchone()[0]
    request.state.key_id, request.state.user_id = row["id"], row["user_id"]
    if used >= FREE_MONTHLY_LIMIT:
        raise HTTPException(429, f"Monthly quota ({FREE_MONTHLY_LIMIT} requests) exhausted. Upgrade your plan or try again next month.")
    if recent >= RATE_PER_MIN:
        raise HTTPException(429, f"Rate limit: {RATE_PER_MIN} requests/minute. Please try again in a moment.",
                            headers={"Retry-After": "60"})
    return row["user_id"]


@app.middleware("http")
async def log_usage(request: Request, call_next):
    response = await call_next(request)
    key_id = getattr(request.state, "key_id", None)
    if key_id and request.url.path.startswith("/api/"):
        with db.conn() as c:
            c.execute("INSERT INTO usage(key_id,user_id,endpoint,method,status,ts) VALUES(?,?,?,?,?,?)",
                      (key_id, request.state.user_id, request.url.path, request.method, response.status_code,
                       db.iso(db.now())))
    return response


# ----------------------------------------------------------------------------
# Public
# ----------------------------------------------------------------------------
@app.get("/health", tags=["Public"])
def health():
    return {"status": "ok"}


@app.get("/status", tags=["Public"])
def status():
    with db.conn() as c:
        total = c.execute("SELECT COUNT(*) FROM usage").fetchone()[0]
    return {**sv.status(), "endpoints": ENDPOINT_COUNT, "total_requests": total,
            "free_monthly_limit": FREE_MONTHLY_LIMIT, "rate_limit_per_min": RATE_PER_MIN,
            "database": db.backend()}


# ----------------------------------------------------------------------------
# Developer account: register / login / key management / usage
# ----------------------------------------------------------------------------
AUTH_ATTEMPTS_PER_MIN = int(os.environ.get("IPL_AUTH_ATTEMPTS_PER_MIN", 10))
_auth_hits: dict[str, deque] = defaultdict(deque)


def auth_rate_limit(request: Request):
    """Public API protection: at most N register/login attempts per minute per client IP."""
    fwd = request.headers.get("x-forwarded-for", "")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    now = time.time()
    hits = _auth_hits[ip]
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= AUTH_ATTEMPTS_PER_MIN:
        raise HTTPException(429, "Too many attempts. Please wait a minute and try again.", headers={"Retry-After": "60"})
    hits.append(now)

class Register(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=80)


class Login(BaseModel):
    email: str
    password: str


def _session(user_id: int) -> str:
    plain, h = new_session_token()
    with db.conn() as c:
        c.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
                  (h, user_id, db.iso(db.now() + timedelta(days=SESSION_DAYS))))
    return plain


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not creds:
        raise HTTPException(401, "Login required (Authorization: Bearer <token>).")
    with db.conn() as c:
        r = c.execute("SELECT u.id, u.email, u.name, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id "
                      "WHERE s.token_hash=?", (sha256(creds.credentials),)).fetchone()
    if not r or r["expires_at"] < db.iso(db.now()):
        raise HTTPException(401, "Session is invalid or expired. Please log in again.")
    return {"id": r["id"], "email": r["email"], "name": r["name"]}


@app.post("/auth/register", status_code=201, tags=["Developer Account"], dependencies=[Depends(auth_rate_limit)])
def register(body: Register):
    with db.conn() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)).fetchone():
            raise HTTPException(409, "An account with this email already exists.")
        cur = c.execute("INSERT INTO users(email,name,password_hash,created_at) VALUES(?,?,?,?)",
                        (body.email.lower(), body.name, hash_password(body.password), db.iso(db.now())))
        uid = cur.lastrowid
    return {"token": _session(uid), "email": body.email.lower(), "name": body.name}


@app.post("/auth/login", tags=["Developer Account"], dependencies=[Depends(auth_rate_limit)])
def login(body: Login):
    with db.conn() as c:
        u = c.execute("SELECT id, name, password_hash FROM users WHERE email=?", (body.email.lower(),)).fetchone()
    if not u or not verify_password(body.password, u["password_hash"]):
        raise HTTPException(401, "Email or password is incorrect.")
    return {"token": _session(u["id"]), "email": body.email.lower(), "name": u["name"]}


def _active_key(c, uid):
    return c.execute("SELECT * FROM api_keys WHERE user_id=? AND revoked_at IS NULL", (uid,)).fetchone()


def _create_key(c, uid) -> dict:
    plain, h, prefix = new_api_key()
    c.execute("INSERT INTO api_keys(user_id,key_hash,prefix,created_at) VALUES(?,?,?,?)", (uid, h, prefix, db.iso(db.now())))
    return {"api_key": plain, "prefix": prefix,
            "note": "This key is shown only now. Copy it and store it safely; it will not be shown again."}


@app.get("/account/key", tags=["Developer Account"])
def key_info(user=Depends(current_user)):
    with db.conn() as c:
        k = _active_key(c, user["id"])
    return {"has_key": bool(k), "prefix": k["prefix"] if k else None, "created_at": k["created_at"] if k else None,
            "plan": "Free", "monthly_limit": FREE_MONTHLY_LIMIT, "rate_limit_per_min": RATE_PER_MIN}


@app.post("/account/key", status_code=201, tags=["Developer Account"])
def key_create(user=Depends(current_user)):
    with db.conn() as c:
        if _active_key(c, user["id"]):
            raise HTTPException(409, "You already have an active key. Use 'regenerate' to get a new one.")
        return _create_key(c, user["id"])


@app.post("/account/key/regenerate", tags=["Developer Account"])
def key_regenerate(user=Depends(current_user)):
    with db.conn() as c:
        c.execute("UPDATE api_keys SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (db.iso(db.now()), user["id"]))
        return _create_key(c, user["id"])


@app.delete("/account/key", tags=["Developer Account"])
def key_revoke(user=Depends(current_user)):
    with db.conn() as c:
        cur = c.execute("UPDATE api_keys SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (db.iso(db.now()), user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "There is no active key.")
    return {"revoked": True}


@app.get("/account/usage", tags=["Developer Account"])
def usage(user=Depends(current_user)):
    uid = user["id"]
    with db.conn() as c:
        used = c.execute("SELECT COUNT(*) FROM usage WHERE user_id=? AND ts>=? AND status!=429", (uid, db.month_start())).fetchone()[0]
        errors = c.execute("SELECT COUNT(*) FROM usage WHERE user_id=? AND ts>=? AND status>=400", (uid, db.month_start())).fetchone()[0]
        since = db.iso(db.now() - timedelta(days=30))
        daily = [dict(r) for r in c.execute(
            "SELECT substr(ts,1,10) AS date, COUNT(*) AS requests FROM usage WHERE user_id=? AND ts>=? "
            "GROUP BY substr(ts,1,10) ORDER BY date", (uid, since))]
        top = [dict(r) for r in c.execute(
            "SELECT endpoint, COUNT(*) AS requests FROM usage WHERE user_id=? GROUP BY endpoint "
            "ORDER BY requests DESC LIMIT 8", (uid,))]
        recent = [dict(r) for r in c.execute(
            "SELECT ts AS time, method, endpoint, status FROM usage WHERE user_id=? ORDER BY id DESC LIMIT 20", (uid,))]
        errs = [dict(r) for r in c.execute(
            "SELECT ts AS time, method, endpoint, status FROM usage WHERE user_id=? AND status>=400 "
            "ORDER BY id DESC LIMIT 10", (uid,))]
    return {"plan": "Free", "monthly_limit": FREE_MONTHLY_LIMIT, "used_this_month": used,
            "remaining": max(FREE_MONTHLY_LIMIT - used, 0), "rate_limit_per_min": RATE_PER_MIN,
            "error_requests": errors, "daily": daily, "top_endpoints": top, "recent": recent, "recent_errors": errs}


# ----------------------------------------------------------------------------
# Data API  (X-API-Key required)
# ----------------------------------------------------------------------------
auth = [Depends(require_api_key)]


@app.get("/api/players", tags=["Players API"], dependencies=auth)
def players(search: str | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return sv.players_list(search, limit, offset)


@app.get("/api/players/{name}", tags=["Players API"], dependencies=auth)
def player(name: str):
    return sv.player_detail(name)


@app.get("/api/players/{name}/stats", tags=["Players API"], dependencies=auth)
def player_stats(name: str, season: int | None = None):
    return sv.player_stats(name, season)


@app.get("/api/teams", tags=["Teams API"], dependencies=auth)
def teams():
    return sv.teams_list()


@app.get("/api/teams/{team}", tags=["Teams API"], dependencies=auth)
def team(team: str):
    return sv.team_detail(team)


@app.get("/api/teams/{team}/stats", tags=["Teams API"], dependencies=auth)
def team_stats(team: str, season: int | None = None):
    return sv.team_stats(team, season)


@app.get("/api/matches", tags=["Matches API"], dependencies=auth)
def matches(season: int | None = None, team: str | None = None, venue: str | None = None,
            limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return sv.matches_list(season, team, venue, limit, offset)


@app.get("/api/matches/{match_id}", tags=["Matches API"], dependencies=auth)
def match(match_id: int):
    return sv.match_detail(match_id)


@app.get("/api/seasons", tags=["Seasons API"], dependencies=auth)
def seasons():
    return sv.seasons_list()


@app.get("/api/seasons/{year}", tags=["Seasons API"], dependencies=auth)
def season(year: int):
    return sv.season_detail(year)


@app.get("/api/venues", tags=["Venues API"], dependencies=auth)
def venues():
    return sv.venues_list()


@app.get("/api/venues/{venue_id}", tags=["Venues API"], dependencies=auth)
def venue(venue_id: str):
    return sv.venue_detail(venue_id)


@app.get("/api/leaderboards/orange-cap", tags=["Leaderboards API"], dependencies=auth)
def orange(season: int | None = None, limit: int = Query(10, ge=1, le=50)):
    return sv.leaderboard("orange", season, limit)


@app.get("/api/leaderboards/purple-cap", tags=["Leaderboards API"], dependencies=auth)
def purple(season: int | None = None, limit: int = Query(10, ge=1, le=50)):
    return sv.leaderboard("purple", season, limit)


class WinRequest(BaseModel):
    batting_team: str
    bowling_team: str
    city: str
    target: int = Field(ge=1, le=400)
    current_score: int = Field(ge=0, le=400)
    overs_completed: int = Field(ge=0, le=20)
    balls_in_over: int = Field(default=0, ge=0, le=5)
    wickets_lost: int = Field(ge=0, le=10)


@app.post("/api/predict/win", tags=["ML Prediction API"], dependencies=auth)
def predict_win(body: WinRequest):
    return sv.predict_win(**body.model_dump())
