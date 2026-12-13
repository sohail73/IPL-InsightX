"""
api/spec.py  -  API documentation registry
===========================================
One list drives three things:
  1. The Streamlit "Documentation" tab renders this list
  2. The "API Tester" builds its input form from it
  3. "Total API endpoints" is counted from it
Example responses are generated from REAL data at runtime (not hard-coded), so they are always accurate.
"""
from __future__ import annotations

import json

from . import services as sv

COMMON_ERRORS = {
    401: "Missing or invalid API key",
    429: "Rate limit or monthly quota exceeded",
}


def P(name, where, typ, required, desc, example=None):
    return {"name": name, "in": where, "type": typ, "required": required, "description": desc, "example": example}


def trim(obj, n=2):
    """Shorten long lists so that the docs stay readable."""
    if isinstance(obj, list):
        return [trim(x, n) for x in obj[:n]]
    if isinstance(obj, dict):
        return {k: trim(v, n) for k, v in obj.items()}
    return obj


ENDPOINTS = [
    # ------------------------------------------------------------- Players
    {"category": "Players API", "method": "GET", "path": "/api/players", "summary": "List all players (with search)",
     "params": [P("search", "query", "string", False, "Search by name", "Kohli"),
                P("limit", "query", "integer", False, "Max results (1-200)", 5),
                P("offset", "query", "integer", False, "Pagination offset", 0)],
     "errors": {422: "Invalid parameter"}, "sample": lambda: sv.players_list("Kohli", 3)},
    {"category": "Players API", "method": "GET", "path": "/api/players/{name}", "summary": "Player profile and career stats",
     "params": [P("name", "path", "string", True, "Player name (Cricsheet format)", "V Kohli")],
     "errors": {404: "Player not found"}, "sample": lambda: sv.player_detail("V Kohli")},
    {"category": "Players API", "method": "GET", "path": "/api/players/{name}/stats", "summary": "Season-wise batting and bowling stats",
     "params": [P("name", "path", "string", True, "Player name", "V Kohli"),
                P("season", "query", "integer", False, "Only one season", 2024)],
     "errors": {404: "Player not found"}, "sample": lambda: sv.player_stats("V Kohli", 2024)},
    # --------------------------------------------------------------- Teams
    {"category": "Teams API", "method": "GET", "path": "/api/teams", "summary": "List all teams",
     "params": [], "errors": {}, "sample": lambda: sv.teams_list()},
    {"category": "Teams API", "method": "GET", "path": "/api/teams/{team}", "summary": "Team details",
     "params": [P("team", "path", "string", True, "Short name, full name or id", "CSK")],
     "errors": {404: "Team not found"}, "sample": lambda: sv.team_detail("CSK")},
    {"category": "Teams API", "method": "GET", "path": "/api/teams/{team}/stats", "summary": "Team win/loss and scoring record",
     "params": [P("team", "path", "string", True, "Short name, full name or id", "MI"),
                P("season", "query", "integer", False, "Only one season", 2023)],
     "errors": {404: "Team or season not found"}, "sample": lambda: sv.team_stats("MI", 2023)},
    # ------------------------------------------------------------- Matches
    {"category": "Matches API", "method": "GET", "path": "/api/matches", "summary": "List matches (with filters)",
     "params": [P("season", "query", "integer", False, "Season", 2024),
                P("team", "query", "string", False, "Team short name", "RCB"),
                P("venue", "query", "string", False, "Search by venue name", "Chinnaswamy"),
                P("limit", "query", "integer", False, "Max results (1-200)", 5),
                P("offset", "query", "integer", False, "Pagination offset", 0)],
     "errors": {422: "Invalid parameter"}, "sample": lambda: sv.matches_list(season=2024, team="RCB", limit=2)},
    {"category": "Matches API", "method": "GET", "path": "/api/matches/{match_id}", "summary": "Match detail with innings summary",
     "params": [P("match_id", "path", "integer", True, "Match id", 335982)],
     "errors": {404: "Match not found"}, "sample": lambda: sv.match_detail(335982)},
    # ------------------------------------------------------------- Seasons
    {"category": "Seasons API", "method": "GET", "path": "/api/seasons", "summary": "Summary of all seasons",
     "params": [], "errors": {}, "sample": lambda: sv.seasons_list()},
    {"category": "Seasons API", "method": "GET", "path": "/api/seasons/{year}", "summary": "Season statistics (caps and team table)",
     "params": [P("year", "path", "integer", True, "Season year", 2023)],
     "errors": {404: "Season not found"}, "sample": lambda: sv.season_detail(2023)},
    # -------------------------------------------------------------- Venues
    {"category": "Venues API", "method": "GET", "path": "/api/venues", "summary": "List all venues",
     "params": [], "errors": {}, "sample": lambda: sv.venues_list()},
    {"category": "Venues API", "method": "GET", "path": "/api/venues/{venue_id}", "summary": "Venue statistics",
     "params": [P("venue_id", "path", "string", True, "Venue id (slug, get it from /api/venues)", "wankhede-stadium-mumbai")],
     "errors": {404: "Venue not found"}, "sample": lambda: sv.venue_detail("wankhede-stadium-mumbai")},
    # -------------------------------------------------------- Leaderboards
    {"category": "Leaderboards API", "method": "GET", "path": "/api/leaderboards/orange-cap", "summary": "Orange Cap (most runs)",
     "params": [P("season", "query", "integer", False, "Season (empty = all-time)", 2024),
                P("limit", "query", "integer", False, "Number of players (1-50)", 5)],
     "errors": {404: "Season not found"}, "sample": lambda: sv.leaderboard("orange", 2024, 3)},
    {"category": "Leaderboards API", "method": "GET", "path": "/api/leaderboards/purple-cap", "summary": "Purple Cap (most wickets)",
     "params": [P("season", "query", "integer", False, "Season (empty = all-time)", 2024),
                P("limit", "query", "integer", False, "Number of players (1-50)", 5)],
     "errors": {404: "Season not found"}, "sample": lambda: sv.leaderboard("purple", 2024, 3)},
    # ------------------------------------------------------- ML prediction
    {"category": "ML Prediction API", "method": "POST", "path": "/api/predict/win", "summary": "Live chase win probability",
     "params": [P("batting_team", "body", "string", True, "Team that is chasing", "MI"),
                P("bowling_team", "body", "string", True, "Bowling team", "CSK"),
                P("city", "body", "string", True, "City of the match", "Mumbai"),
                P("target", "body", "integer", True, "Target (first innings score + 1)", 186),
                P("current_score", "body", "integer", True, "Current score", 100),
                P("overs_completed", "body", "integer", True, "Completed overs (0-19)", 12),
                P("balls_in_over", "body", "integer", False, "Balls bowled in the current over (0-5)", 0),
                P("wickets_lost", "body", "integer", True, "Wickets lost (0-10)", 3)],
     "errors": {404: "Team not supported by the model", 422: "Invalid body", 503: "Model not trained"},
     "sample": lambda: sv.predict_win("MI", "CSK", "Mumbai", 186, 100, 12, 0, 3)},
]

CATEGORIES = list(dict.fromkeys(e["category"] for e in ENDPOINTS))
ENDPOINT_COUNT = len(ENDPOINTS)


def sample_response(ep, n=2):
    try:
        return trim(ep["sample"](), n)
    except Exception as exc:       # the docs must not break if data or model is missing
        return {"note": f"Sample could not be generated yet: {exc}"}


def curl_example(ep, base="http://localhost:8000", key="YOUR_API_KEY"):
    path = ep["path"]
    q = []
    body = {}
    for p in ep["params"]:
        if p["in"] == "path":
            path = path.replace("{" + p["name"] + "}", str(p["example"]))
        elif p["in"] == "query" and p["required"]:
            q.append(f"{p['name']}={p['example']}")
        elif p["in"] == "body":
            body[p["name"]] = p["example"]
    url = f"{base}{path}" + (("?" + "&".join(q)) if q else "")
    if ep["method"] == "POST":
        return f"curl -X POST \"{url}\" \\\n  -H \"X-API-Key: {key}\" \\\n  -H \"Content-Type: application/json\" \\\n  -d '{json.dumps(body)}'"
    return f"curl \"{url}\" \\\n  -H \"X-API-Key: {key}\""
