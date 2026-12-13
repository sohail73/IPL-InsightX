"""
src/data.py  -  DATA LAYER
==========================
Loads the CSV files from data/processed/, cleans them and builds analysis-ready tables.
The Streamlit app, the FastAPI backend and the model training all read data from here,
so cleaning happens in exactly ONE place.

Cleaning done here:
  * team ids -> names (short + full), duplicate ids merged (3604 -> 4, 1068 -> 2)
  * duplicate venue names merged into one canonical name (59 -> ~37 stadiums)
  * city: Bangalore -> Bengaluru
  * super-over deliveries are separated (not used in the stats)
  * har ball par derived columns: legal ball, bowler runs, wicket credit, phase, 4s/6s
  * match level: first/second innings score, bat-first team, toss->win, winner
"""
from __future__ import annotations

import os
import gc
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("IPL_DATA_DIR", ROOT / "data" / "processed"))
RAW_DIR = ROOT / "data" / "raw"

# ----------------------------------------------------------------------------
# Teams: id -> (full name, short name, chart color)
# Deccan Chargers is counted under Sunrisers Hyderabad (id 2), as in the aliases file
# ----------------------------------------------------------------------------
TEAMS = {
    1: ("Royal Challengers Bengaluru", "RCB", "#8B0000"),
    2: ("Sunrisers Hyderabad", "SRH", "#FB8500"),
    3: ("Mumbai Indians", "MI", "#0077B6"),
    4: ("Rising Pune Supergiant", "RPS", "#7F5539"),
    5: ("Gujarat Lions", "GL", "#E76F51"),
    6: ("Kolkata Knight Riders", "KKR", "#6A3FA0"),
    129: ("Chennai Super Kings", "CSK", "#F9C80E"),
    134: ("Rajasthan Royals", "RR", "#FF4FA3"),
    252: ("Delhi Capitals", "DC", "#5A67D8"),
    494: ("Punjab Kings", "PBKS", "#E63946"),
    614: ("Lucknow Super Giants", "LSG", "#00B4D8"),
    615: ("Gujarat Titans", "GT", "#1B4965"),
    1414: ("Kochi Tuskers Kerala", "KTK", "#8338EC"),
    1419: ("Pune Warriors", "PWI", "#2A9D8F"),
}
TEAM_ALIAS_IDS = {3604: 4, 1068: 2}          # duplicate ids -> main id
TEAM_FULL = {v[1]: v[0] for v in TEAMS.values()}
TEAM_COLOR = {v[1]: v[2] for v in TEAMS.values()}
TEAM_SHORT = {k: v[1] for k, v in TEAMS.items()}
CURRENT_TEAMS = ["CSK", "MI", "RCB", "KKR", "DC", "PBKS", "RR", "SRH", "LSG", "GT"]

PHASES = ["Powerplay", "Middle", "Death"]     # overs 1-6, 7-15, 16-20

# ----------------------------------------------------------------------------
# Venue cleaning: (substring in lowercase, canonical name). Order matters.
# ----------------------------------------------------------------------------
_VENUE_RULES = [
    ("arun jaitley", "Arun Jaitley Stadium, Delhi"),
    ("feroz shah", "Arun Jaitley Stadium, Delhi"),
    ("barabati", "Barabati Stadium, Cuttack"),
    ("barsapara", "Barsapara Cricket Stadium, Guwahati"),
    ("ekana", "Ekana Cricket Stadium, Lucknow"),
    ("brabourne", "Brabourne Stadium, Mumbai"),
    ("buffalo", "Buffalo Park, East London"),
    ("de beers", "De Beers Diamond Oval, Kimberley"),
    ("dy patil", "DY Patil Stadium, Navi Mumbai"),
    ("rajasekhara", "ACA-VDCA Stadium, Visakhapatnam"),
    ("dubai international", "Dubai International Cricket Stadium"),
    ("eden gardens", "Eden Gardens, Kolkata"),
    ("green park", "Green Park, Kanpur"),
    ("himachal", "HPCA Stadium, Dharamsala"),
    ("holkar", "Holkar Cricket Stadium, Indore"),
    ("jsca", "JSCA International Stadium, Ranchi"),
    ("kingsmead", "Kingsmead, Durban"),
    ("chinnaswamy", "M Chinnaswamy Stadium, Bengaluru"),
    ("chidambaram", "MA Chidambaram Stadium, Chennai"),
    ("maharaja yadavindra", "Maharaja Yadavindra Singh Stadium, Mullanpur"),
    ("maharashtra cricket", "MCA Stadium, Pune"),
    ("narendra modi", "Narendra Modi Stadium, Ahmedabad"),
    ("sardar patel", "Narendra Modi Stadium, Ahmedabad"),
    ("nehru stadium", "Nehru Stadium, Kochi"),
    ("wanderers", "New Wanderers Stadium, Johannesburg"),
    ("newlands", "Newlands, Cape Town"),
    ("outsurance", "OUTsurance Oval, Bloemfontein"),
    ("bindra", "IS Bindra Stadium, Mohali"),
    ("punjab cricket association", "IS Bindra Stadium, Mohali"),
    ("rajiv gandhi", "Rajiv Gandhi Stadium, Hyderabad"),
    ("saurashtra", "Saurashtra Cricket Stadium, Rajkot"),
    ("sawai mansingh", "Sawai Mansingh Stadium, Jaipur"),
    ("shaheed veer", "Shaheed Veer Narayan Singh Stadium, Raipur"),
    ("sharjah", "Sharjah Cricket Stadium"),
    ("zayed", "Zayed Cricket Stadium, Abu Dhabi"),
    ("st george", "St George's Park, Gqeberha"),
    ("subrata roy", "Subrata Roy Sahara Stadium, Pune"),
    ("supersport", "SuperSport Park, Centurion"),
    ("vidarbha", "VCA Stadium, Nagpur"),
    ("wankhede", "Wankhede Stadium, Mumbai"),
]


def clean_venue(name) -> str:
    if not isinstance(name, str):
        return "Unknown"
    low = name.lower()
    for key, canon in _VENUE_RULES:
        if key in low:
            return canon
    return name.strip()


def clean_city(city):
    if not isinstance(city, str):
        return "Unknown"
    return {"Bangalore": "Bengaluru"}.get(city.strip(), city.strip())


def _csv(processed_name: str, raw_name: str, **kw) -> pd.DataFrame:
    for p in (DATA_DIR / processed_name, RAW_DIR / raw_name):
        if p.exists():
            return pd.read_csv(p, **kw)
    raise FileNotFoundError(
        f"'{processed_name}' not found. Put the CSV files in data/processed/ "
        f"(or set the IPL_DATA_DIR environment variable). See the README."
    )


BALL_COLS = [
    "match_id", "batter", "bowler", "non_striker", "team_batting", "team_bowling",
    "over_number", "ball_number", "batter_runs", "extras", "total_runs",
    "player_out", "is_wicket", "is_wide_ball", "is_no_ball", "wide_ball_runs",
    "no_ball_runs", "wicket_kind", "is_super_over", "innings",
]
_BOWLER_WICKETS = {"caught", "bowled", "lbw", "stumped", "caught and bowled", "hit wicket"}


@lru_cache(maxsize=1)
def load_data() -> dict:
    """Return the cleaned tables: matches, balls, innings, players."""
    m = _csv("matches.csv", "ipl_matches_data.csv")
    b = _csv("balls.csv", "ball_by_ball_data.csv", usecols=BALL_COLS)
    p = _csv("players.csv", "players-data-updated.csv")

    # ------------------------------ players ------------------------------
    p = p.rename(columns={"player_name": "name"})
    pid_to_name = dict(zip(p["player_id"], p["name"]))

    # ------------------------------ balls --------------------------------
    for c in ["is_wicket", "is_wide_ball", "is_no_ball", "is_super_over"]:
        b[c] = b[c].astype(bool)
    b = b[~b["is_super_over"]].copy()
    b["team_bat"] = b["team_batting"].replace(TEAM_ALIAS_IDS).map(TEAM_SHORT)
    b["team_bowl"] = b["team_bowling"].replace(TEAM_ALIAS_IDS).map(TEAM_SHORT)
    b["legal"] = ~(b["is_wide_ball"] | b["is_no_ball"])          # legal delivery
    b["ball_faced"] = ~b["is_wide_ball"]                          # a wide is not a ball faced by the batter
    b["bowler_runs"] = b["batter_runs"] + b["wide_ball_runs"] + b["no_ball_runs"]
    b["bowler_dot"] = b["legal"] & (b["bowler_runs"] == 0)
    kind = b["wicket_kind"].fillna("")
    b["out_flag"] = b["player_out"].notna() & (kind != "retired hurt")   # the batter is out
    b["bowler_wkt"] = b["out_flag"] & kind.isin(_BOWLER_WICKETS)         # bowler ko credit
    b["is_four"] = b["batter_runs"] == 4
    b["is_six"] = b["batter_runs"] == 6
    ov = b["over_number"].to_numpy()
    b["phase"] = np.select([ov <= 5, ov <= 14], ["Powerplay", "Middle"], "Death")
    b["over"] = b["over_number"] + 1

    # ------------------------------ innings ------------------------------
    inn = (
        b.groupby(["match_id", "innings"])
        .agg(team=("team_bat", "first"), runs=("total_runs", "sum"),
             wkts=("out_flag", "sum"), balls=("legal", "sum"))
        .reset_index()
    )

    # ------------------------------ matches ------------------------------
    m = m.copy()
    m["match_date"] = pd.to_datetime(m["match_date"])
    m["season"] = pd.to_numeric(m["season"].astype(str).str[:4], errors="coerce").astype(int)
    m["venue"] = m["venue"].map(clean_venue)
    m["city"] = m["city"].map(clean_city)
    for c in ["team1", "team2", "toss_winner", "match_winner"]:
        m[c] = m[c].replace(TEAM_ALIAS_IDS)
    m["team1_name"] = m["team1"].map(TEAM_SHORT)
    m["team2_name"] = m["team2"].map(TEAM_SHORT)
    m["toss_winner_name"] = m["toss_winner"].map(TEAM_SHORT)
    # match_winner is filled incorrectly for "no result" matches -> keep a winner only for win/tie
    has_winner = m["result"].isin(["win", "tie"])
    m["winner"] = m["match_winner"].map(TEAM_SHORT).where(has_winner)
    m["decided"] = m["result"] == "win"
    m["player_of_match_name"] = m["player_of_match"].map(pid_to_name)

    i1 = inn[inn["innings"] == 1].set_index("match_id")
    i2 = inn[inn["innings"] == 2].set_index("match_id")
    m["first_innings_score"] = m["match_id"].map(i1["runs"])
    m["second_innings_score"] = m["match_id"].map(i2["runs"])
    m["first_innings_wkts"] = m["match_id"].map(i1["wkts"])
    m["second_innings_wkts"] = m["match_id"].map(i2["wkts"])
    m["bat_first"] = m["match_id"].map(i1["team"])
    m["chase_team"] = m["match_id"].map(i2["team"])
    m["bat_first_won"] = np.where(m["decided"], m["winner"] == m["bat_first"], np.nan)
    m["toss_winner_won"] = np.where(m["winner"].notna(), m["toss_winner_name"] == m["winner"], np.nan)
    m["result_text"] = np.where(
        m["result"] == "win",
        np.where(m["win_by_runs"].fillna(0) > 0,
                 m["win_by_runs"].fillna(0).astype(int).astype(str) + " runs",
                 m["win_by_wickets"].fillna(0).astype(int).astype(str) + " wickets"),
        m["result"],
    )
    m = m.sort_values("match_date").reset_index(drop=True)

    # attach match info to balls (needed for season/date/venue filters)
    info = m.set_index("match_id")[["season", "match_date", "venue", "city"]]
    b = b.join(info, on="match_id")
    inn = inn.join(info, on="match_id")
    b = b.drop(columns=["team_batting", "team_bowling", "is_wide_ball", "is_no_ball",
                        "wide_ball_runs", "no_ball_runs", "is_super_over", "is_wicket"])
    _release_memory()
    return {"matches": m, "balls": b.reset_index(drop=True), "innings": inn, "players": p}


def _release_memory():
    """Return freed memory to the OS (matters on small hosts such as a 512 MB free instance)."""
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)      # Linux only; silently skipped elsewhere
    except Exception:
        pass


def get_matches() -> pd.DataFrame:
    return load_data()["matches"]


def get_balls() -> pd.DataFrame:
    return load_data()["balls"]


def get_innings() -> pd.DataFrame:
    return load_data()["innings"]


def get_players() -> pd.DataFrame:
    return load_data()["players"]


def seasons_list() -> list[int]:
    return sorted(get_matches()["season"].unique().tolist())


def match_label(row) -> str:
    return f"{row['team1_name']} vs {row['team2_name']} | {row['match_date']:%d %b %Y} | {row['venue'].split(',')[0]}"
