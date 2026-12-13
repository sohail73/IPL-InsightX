"""
api/services.py  -  API ka business logic
=========================================
Every function returns a JSON-safe dict/list. The FastAPI routes call them, and the
Streamlit Developer page uses them to build the example responses shown in the docs.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache, wraps

import pandas as pd

from src import stats
from src.data import TEAMS, TEAM_FULL, _release_memory, get_balls, get_innings, get_matches, get_players


class NotFound(Exception):
    pass


class Unavailable(Exception):
    pass


def _release(fn):
    """After a heavy one-time computation, give the freed memory back to the OS (small free-tier hosts)."""
    @wraps(fn)
    def inner(*args, **kwargs):
        out = fn(*args, **kwargs)
        _release_memory()
        return out
    return inner


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> list of dict (NaN -> null, numpy -> python)."""
    return json.loads(df.to_json(orient="records", date_format="iso"))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ----------------------------------------------------------------------------
# cached career tables (computed once, reused many times)
# ----------------------------------------------------------------------------
@lru_cache(maxsize=1)
@_release
def _career_bat():
    return stats.batting_summary(get_balls())


@lru_cache(maxsize=1)
@_release
def _career_bowl():
    return stats.bowling_summary(get_balls())


@lru_cache(maxsize=1)
@_release
def _bat_by_season():
    b = get_balls()
    return pd.concat([stats.batting_summary(g).assign(Season=s) for s, g in b.groupby("season")], ignore_index=True)


@lru_cache(maxsize=1)
@_release
def _bowl_by_season():
    b = get_balls()
    return pd.concat([stats.bowling_summary(g).assign(Season=s) for s, g in b.groupby("season")], ignore_index=True)


@lru_cache(maxsize=1)
def _active_players() -> set:
    b = get_balls()
    return set(b["batter"]) | set(b["bowler"])


# ----------------------------------------------------------------------------
# Players
# ----------------------------------------------------------------------------
def players_list(search: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    p = get_players()
    p = p[p["name"].isin(_active_players())]
    if search:
        s = search.lower()
        p = p[p["name"].str.lower().str.contains(s, regex=False) | p["player_full_name"].fillna("").str.lower().str.contains(s, regex=False)]
    total = len(p)
    p = p.sort_values("name").iloc[offset: offset + limit][["name", "player_full_name", "bat_style", "bowl_style"]]
    return {"total": total, "limit": limit, "offset": offset, "players": records(p)}


def _find_player(name: str) -> str:
    names = _active_players()
    for n in names:
        if n.lower() == name.lower():
            return n
    raise NotFound(f"Player '{name}' not found. Use /api/players?search= to look up the name.")


def player_detail(name: str) -> dict:
    n = _find_player(name)
    p = get_players()
    prof = p[p["name"] == n]
    bat = _career_bat()
    bowl = _career_bowl()
    return {
        "name": n,
        "profile": records(prof[["player_full_name", "bat_style", "bowl_style"]])[0] if len(prof) else {},
        "batting": (records(bat[bat["Player"] == n])[0] if (bat["Player"] == n).any() else None),
        "bowling": (records(bowl[bowl["Player"] == n])[0] if (bowl["Player"] == n).any() else None),
    }


def player_stats(name: str, season: int | None = None) -> dict:
    n = _find_player(name)
    bat = _bat_by_season()
    bowl = _bowl_by_season()
    bat = bat[bat["Player"] == n]
    bowl = bowl[bowl["Player"] == n]
    if season:
        bat, bowl = bat[bat["Season"] == season], bowl[bowl["Season"] == season]
    return {"name": n, "season": season, "batting": records(bat.drop(columns=["Player"])),
            "bowling": records(bowl.drop(columns=["Player"]))}


# ----------------------------------------------------------------------------
# Teams
# ----------------------------------------------------------------------------
def _find_team(team: str) -> str:
    t = team.strip().lower()
    for sid, (full, short, _) in TEAMS.items():
        if t in (short.lower(), full.lower(), str(sid)):
            return short
    raise NotFound(f"Team '{team}' not found. See /api/teams.")


def teams_list() -> dict:
    m = get_matches()
    out = []
    for sid, (full, short, _) in TEAMS.items():
        x = m[(m["team1_name"] == short) | (m["team2_name"] == short)]
        out.append({"id": sid, "name": full, "short_name": short, "matches": int(len(x)),
                    "first_season": int(x["season"].min()), "last_season": int(x["season"].max())})
    return {"total": len(out), "teams": out}


def team_detail(team: str) -> dict:
    short = _find_team(team)
    return next(t for t in teams_list()["teams"] if t["short_name"] == short)


def team_stats(team: str, season: int | None = None) -> dict:
    short = _find_team(team)
    m = stats.filter_matches(get_matches(), seasons=[season] if season else None, teams=[short])
    if m.empty:
        raise NotFound("No matches found for this team/season.")
    row = stats.team_summary(m)
    row = row[row["Team"] == short].iloc[0]
    tl = stats.team_long(m)
    tl = tl[tl["team"] == short]
    return {"team": short, "season": season,
            "played": int(row["Played"]), "won": int(row["Won"]), "lost": int(row["Lost"]),
            "no_result": int(row["No Result"]), "win_pct": row["Win %"],
            "avg_score": row["Avg Score"], "avg_conceded": row["Avg Conceded"],
            "toss_won": int(row["Toss Won"]),
            "wins_batting_first": int(((tl["won"]) & (tl["batted_first"])).sum()),
            "wins_chasing": int(((tl["won"]) & (~tl["batted_first"])).sum())}


# ----------------------------------------------------------------------------
# Matches
# ----------------------------------------------------------------------------
_MATCH_COLS = ["match_id", "match_date", "season", "team1_name", "team2_name", "venue", "city",
               "toss_winner_name", "toss_decision", "winner", "result", "result_text",
               "first_innings_score", "second_innings_score", "player_of_match_name"]


def matches_list(season=None, team=None, venue=None, limit=50, offset=0) -> dict:
    m = get_matches()
    if team:
        team = _find_team(team)
    m = stats.filter_matches(m, seasons=[season] if season else None, teams=[team] if team else None)
    if venue:
        m = m[m["venue"].str.lower().str.contains(venue.lower(), regex=False)]
    total = len(m)
    m = m.sort_values("match_date", ascending=False).iloc[offset: offset + limit][_MATCH_COLS]
    m = m.rename(columns={"team1_name": "team1", "team2_name": "team2", "toss_winner_name": "toss_winner",
                          "player_of_match_name": "player_of_match", "match_date": "date"})
    return {"total": total, "limit": limit, "offset": offset, "matches": records(m)}


def match_detail(match_id: int) -> dict:
    m = get_matches()
    r = m[m["match_id"] == match_id]
    if r.empty:
        raise NotFound(f"Match {match_id} not found.")
    info = records(r[_MATCH_COLS].rename(columns={"team1_name": "team1", "team2_name": "team2",
                                                  "toss_winner_name": "toss_winner", "match_date": "date",
                                                  "player_of_match_name": "player_of_match"}))[0]
    b = get_balls()
    b = b[b["match_id"] == match_id]
    innings = []
    for i, g in b.groupby("innings"):
        bat = stats.batting_summary(g).head(3)[["Player", "Runs", "Balls", "4s", "6s", "SR"]]
        bowl = stats.bowling_summary(g).sort_values(["Wickets", "Economy"], ascending=[False, True]).head(3)[
            ["Player", "Overs", "Runs", "Wickets", "Economy"]]
        innings.append({"innings": int(i), "team": g["team_bat"].iloc[0], "runs": int(g["total_runs"].sum()),
                        "wickets": int(g["out_flag"].sum()), "top_batters": records(bat), "top_bowlers": records(bowl)})
    info["innings"] = innings
    return info


# ----------------------------------------------------------------------------
# Seasons
# ----------------------------------------------------------------------------
def seasons_list() -> dict:
    s = stats.season_summary(get_matches(), get_balls())
    return {"total": len(s), "seasons": records(s[["Season", "Matches", "Runs", "Wickets", "Sixes", "Avg 1st Inns"]])}


def season_detail(year: int) -> dict:
    m = get_matches()
    if year not in set(m["season"]):
        raise NotFound(f"Season {year} not found.")
    sm = stats.season_summary(m, get_balls())
    row = records(sm[sm["Season"] == year])[0]
    b = get_balls()
    b = b[b["season"] == year]
    mm = m[m["season"] == year]
    orange, purple = stats.season_caps(b)
    row["orange_cap"] = records(orange)[0]
    row["purple_cap"] = records(purple)[0]
    row["team_table"] = records(stats.team_summary(mm)[["Team", "Played", "Won", "Lost", "Win %"]])
    return row


# ----------------------------------------------------------------------------
# Venues
# ----------------------------------------------------------------------------
def venues_list() -> dict:
    v = stats.venue_summary(get_matches())
    v.insert(0, "id", v["Venue"].map(slugify))
    return {"total": len(v), "venues": records(v[["id", "Venue", "Matches", "Avg 1st Inns", "Avg 2nd Inns"]])}


def venue_detail(venue_id: str) -> dict:
    v = stats.venue_summary(get_matches())
    v["id"] = v["Venue"].map(slugify)
    r = v[v["id"] == venue_id.lower()]
    if r.empty:
        raise NotFound(f"Venue '{venue_id}' not found. Get ids from /api/venues.")
    out = records(r)[0]
    m = get_matches()
    m = m[m["venue"] == r.iloc[0]["Venue"]]
    out["wins_by_team"] = records(m[m["winner"].notna()].groupby("winner").size().reset_index(name="wins")
                                  .sort_values("wins", ascending=False).head(5))
    return out


# ----------------------------------------------------------------------------
# Leaderboards
# ----------------------------------------------------------------------------
def leaderboard(kind: str, season: int | None = None, limit: int = 10) -> dict:
    b = get_balls()
    if season:
        b = b[b["season"] == season]
        if b.empty:
            raise NotFound(f"Season {season} not found.")
    if kind == "orange":
        t = stats.batting_summary(b).head(limit)[["Player", "Matches", "Runs", "Average", "SR", "HS", "4s", "6s"]]
    else:
        t = stats.bowling_summary(b).head(limit)[["Player", "Matches", "Wickets", "Economy", "Average", "Best"]]
    return {"cap": "orange" if kind == "orange" else "purple", "season": season, "leaders": records(t)}


# ----------------------------------------------------------------------------
# ML prediction
# ----------------------------------------------------------------------------
@lru_cache(maxsize=1)
@_release
def _bundle():
    from src.live_model import load_bundle      # lazy import: scikit-learn is loaded only when needed (saves ~80 MB)
    return load_bundle()


def predict_win(batting_team, bowling_team, city, target, current_score, overs_completed, balls_in_over,
                wickets_lost) -> dict:
    bd = _bundle()
    if bd is None:
        raise Unavailable("The model has not been trained yet. Run `python scripts/train_live_model.py`.")
    bt, bw = _find_team(batting_team), _find_team(bowling_team)
    if bt not in bd["teams"] or bw not in bd["teams"]:
        raise NotFound(f"The model supports only the current teams: {', '.join(bd['teams'])}")
    balls = overs_completed * 6 + balls_in_over
    from src.live_model import predict_state
    return predict_state(bd, bt, bw, city, target, current_score, balls, wickets_lost)


def status() -> dict:
    m = get_matches()
    return {"status": "operational", "version": "1.0.0", "seasons": int(m["season"].nunique()),
            "matches": int(len(m)), "teams": len(TEAMS), "model_loaded": _bundle() is not None}
