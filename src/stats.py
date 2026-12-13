"""
src/stats.py  -  ANALYTICS FUNCTIONS
====================================
All aggregations live here (pure pandas functions). Both the Streamlit pages and the
FastAPI backend call them, so the numbers are identical everywhere.

Rule: every function takes a (filtered) DataFrame and returns a summary DataFrame.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import PHASES


# ----------------------------------------------------------------------------
# Filters
# ----------------------------------------------------------------------------
def filter_balls(b, seasons=None, teams=None, venues=None, date_range=None,
                 phases=None, side="bat"):
    """side='bat' applies the team filter to the batting team, side='bowl' to the bowling team."""
    if seasons:
        b = b[b["season"].isin(seasons)]
    if teams:
        b = b[b["team_bat" if side == "bat" else "team_bowl"].isin(teams)]
    if venues:
        b = b[b["venue"].isin(venues)]
    if date_range and len(date_range) == 2:
        b = b[(b["match_date"] >= pd.Timestamp(date_range[0])) & (b["match_date"] <= pd.Timestamp(date_range[1]))]
    if phases:
        b = b[b["phase"].isin(phases)]
    return b


def filter_matches(m, seasons=None, teams=None, venues=None, date_range=None):
    if seasons:
        m = m[m["season"].isin(seasons)]
    if teams:
        m = m[m["team1_name"].isin(teams) | m["team2_name"].isin(teams)]
    if venues:
        m = m[m["venue"].isin(venues)]
    if date_range and len(date_range) == 2:
        m = m[(m["match_date"] >= pd.Timestamp(date_range[0])) & (m["match_date"] <= pd.Timestamp(date_range[1]))]
    return m


def _safe_div(a, b):
    return np.where(b > 0, a / np.where(b == 0, 1, b), np.nan)


# ----------------------------------------------------------------------------
# Batting
# ----------------------------------------------------------------------------
BAT_COLS = ["Player", "Matches", "Innings", "Runs", "Balls", "Outs", "HS",
            "Average", "SR", "4s", "6s", "50s", "100s", "Boundary %"]


def batting_innings(b):
    """Score of every batter in every innings (used for consistency and 50s/100s)."""
    return (b.groupby(["batter", "match_id", "innings"])
            .agg(runs=("batter_runs", "sum"), balls=("ball_faced", "sum"))
            .reset_index())


def batting_summary(b) -> pd.DataFrame:
    if b.empty:
        return pd.DataFrame(columns=BAT_COLS)
    inn = batting_innings(b)
    inn["fifty"] = (inn["runs"] >= 50) & (inn["runs"] < 100)
    inn["hundred"] = inn["runs"] >= 100
    per = inn.groupby("batter").agg(Innings=("runs", "size"), HS=("runs", "max"),
                                    **{"50s": ("fifty", "sum"), "100s": ("hundred", "sum")})
    tot = b.groupby("batter").agg(Matches=("match_id", "nunique"), Runs=("batter_runs", "sum"),
                                  Balls=("ball_faced", "sum"), **{"4s": ("is_four", "sum"), "6s": ("is_six", "sum")})
    outs = b[b["out_flag"]].groupby("player_out").size().rename("Outs")
    df = tot.join(per).join(outs)
    df["Outs"] = df["Outs"].fillna(0).astype(int)
    df["Average"] = _safe_div(df["Runs"], df["Outs"]).round(2)
    df["SR"] = _safe_div(df["Runs"] * 100, df["Balls"]).round(2)
    df["Boundary %"] = _safe_div((df["4s"] * 4 + df["6s"] * 6) * 100, df["Runs"]).round(1)
    df = df.reset_index().rename(columns={"batter": "Player"})
    return df[BAT_COLS].sort_values("Runs", ascending=False).reset_index(drop=True)


def consistency_table(b, min_innings=20) -> pd.DataFrame:
    """Consistency = average innings score / standard deviation (higher = more consistent)."""
    inn = batting_innings(b)
    g = inn.groupby("batter")["runs"].agg(Innings="size", Mean="mean", Std="std").reset_index()
    g = g[g["Innings"] >= min_innings].copy()
    g["Consistency"] = (g["Mean"] / g["Std"]).round(2)
    g["Mean"] = g["Mean"].round(1)
    g["Std"] = g["Std"].round(1)
    return g.rename(columns={"batter": "Player"}).sort_values("Consistency", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Bowling
# ----------------------------------------------------------------------------
BOWL_COLS = ["Player", "Matches", "Innings", "Overs", "Runs", "Wickets", "Economy",
             "Average", "SR", "Dots", "Dot %", "Best", "4W+"]


def bowling_innings(b):
    return (b.groupby(["bowler", "match_id", "innings"])
            .agg(wkts=("bowler_wkt", "sum"), runs=("bowler_runs", "sum"), balls=("legal", "sum"))
            .reset_index())


def bowling_summary(b) -> pd.DataFrame:
    if b.empty:
        return pd.DataFrame(columns=BOWL_COLS)
    inn = bowling_innings(b)
    inn["four_plus"] = inn["wkts"] >= 4
    best = (inn.sort_values(["wkts", "runs"], ascending=[False, True])
            .drop_duplicates("bowler").set_index("bowler"))
    best_fig = best["wkts"].astype(int).astype(str) + "/" + best["runs"].astype(int).astype(str)
    g = b.groupby("bowler").agg(Matches=("match_id", "nunique"), Balls=("legal", "sum"),
                                Runs=("bowler_runs", "sum"), Wickets=("bowler_wkt", "sum"),
                                Dots=("bowler_dot", "sum"))
    g["Innings"] = inn.groupby("bowler").size()
    g["4W+"] = inn.groupby("bowler")["four_plus"].sum()
    g["Best"] = best_fig
    g["Overs"] = (g["Balls"] // 6) + (g["Balls"] % 6) / 10
    g["Economy"] = _safe_div(g["Runs"] * 6, g["Balls"]).round(2)
    g["Average"] = _safe_div(g["Runs"], g["Wickets"]).round(2)
    g["SR"] = _safe_div(g["Balls"], g["Wickets"]).round(1)
    g["Dot %"] = _safe_div(g["Dots"] * 100, g["Balls"]).round(1)
    g = g.reset_index().rename(columns={"bowler": "Player"})
    return g[BOWL_COLS].sort_values(["Wickets", "Economy"], ascending=[False, True]).reset_index(drop=True)


def season_caps(b):
    """Orange Cap (most runs) and Purple Cap (most wickets) for every season."""
    bat = (b.groupby(["season", "batter"])["batter_runs"].sum().reset_index()
           .sort_values(["season", "batter_runs"], ascending=[True, False]).drop_duplicates("season"))
    bat.columns = ["Season", "Orange Cap", "Runs"]
    bw = b.groupby(["season", "bowler"]).agg(Wickets=("bowler_wkt", "sum"), r=("bowler_runs", "sum"),
                                             bl=("legal", "sum")).reset_index()
    bw["eco"] = _safe_div(bw["r"] * 6, bw["bl"])
    bw = (bw.sort_values(["season", "Wickets", "eco"], ascending=[True, False, True])
          .drop_duplicates("season")[["season", "bowler", "Wickets"]])
    bw.columns = ["Season", "Purple Cap", "Wickets"]
    return bat.reset_index(drop=True), bw.reset_index(drop=True)


# ----------------------------------------------------------------------------
# Teams, toss, venues (match level)
# ----------------------------------------------------------------------------
def team_long(m) -> pd.DataFrame:
    """Convert the match table to a team-wise (long) format: two rows per match."""
    a = m.assign(team=m["team1_name"], opp=m["team2_name"])
    c = m.assign(team=m["team2_name"], opp=m["team1_name"])
    t = pd.concat([a, c], ignore_index=True)
    t["won"] = t["winner"] == t["team"]
    t["lost"] = t["winner"].notna() & ~t["won"]
    t["toss_won"] = t["toss_winner_name"] == t["team"]
    t["batted_first"] = t["bat_first"] == t["team"]
    t["runs_for"] = np.where(t["batted_first"], t["first_innings_score"], t["second_innings_score"])
    t["runs_against"] = np.where(t["batted_first"], t["second_innings_score"], t["first_innings_score"])
    return t


def team_summary(m) -> pd.DataFrame:
    if m.empty:
        return pd.DataFrame(columns=["Team", "Played", "Won", "Lost", "No Result", "Win %",
                                     "Avg Score", "Avg Conceded", "Toss Won"])
    t = team_long(m)
    g = t.groupby("team").agg(Played=("won", "size"), Won=("won", "sum"), Lost=("lost", "sum"),
                              **{"Avg Score": ("runs_for", "mean"), "Avg Conceded": ("runs_against", "mean")},
                              **{"Toss Won": ("toss_won", "sum")})
    g["No Result"] = g["Played"] - g["Won"] - g["Lost"]
    g["Win %"] = _safe_div(g["Won"] * 100, g["Won"] + g["Lost"]).round(1)
    g[["Avg Score", "Avg Conceded"]] = g[["Avg Score", "Avg Conceded"]].round(1)
    g = g.reset_index().rename(columns={"team": "Team"})
    return g[["Team", "Played", "Won", "Lost", "No Result", "Win %", "Avg Score", "Avg Conceded", "Toss Won"]] \
        .sort_values("Won", ascending=False).reset_index(drop=True)


def head_to_head(m, t1, t2) -> dict:
    x = m[((m["team1_name"] == t1) & (m["team2_name"] == t2)) | ((m["team1_name"] == t2) & (m["team2_name"] == t1))]
    w1 = int((x["winner"] == t1).sum())
    w2 = int((x["winner"] == t2).sum())
    return {"matches": int(len(x)), t1: w1, t2: w2, "no_result": int(len(x) - w1 - w2)}


def toss_summary(m) -> dict:
    d = m[m["decided"]]
    out = {
        "toss_win_match_win_pct": round(d["toss_winner_won"].mean() * 100, 1) if len(d) else np.nan,
        "bat_first_win_pct": round(d["bat_first_won"].mean() * 100, 1) if len(d) else np.nan,
        "chase_win_pct": round((1 - d["bat_first_won"].mean()) * 100, 1) if len(d) else np.nan,
    }
    by_dec = d.groupby("toss_decision")["toss_winner_won"].agg(["mean", "size"]).reset_index()
    by_dec["mean"] = (by_dec["mean"] * 100).round(1)
    by_dec.columns = ["Decision", "Win % after winning toss", "Matches"]
    by_season = d.groupby("season").agg(toss_win_pct=("toss_winner_won", "mean"),
                                        bat_first_pct=("bat_first_won", "mean")).reset_index()
    by_season[["toss_win_pct", "bat_first_pct"]] = (by_season[["toss_win_pct", "bat_first_pct"]] * 100).round(1)
    tl = team_long(d)
    by_team = tl[tl["toss_won"]].groupby("team").agg(Toss_Won=("toss_won", "sum"), Won_after_toss=("won", "sum")).reset_index()
    by_team["Win % after toss"] = _safe_div(by_team["Won_after_toss"] * 100, by_team["Toss_Won"]).round(1)
    by_team = by_team.rename(columns={"team": "Team"})
    return {"summary": out, "by_decision": by_dec, "by_season": by_season, "by_team": by_team}


def venue_summary(m) -> pd.DataFrame:
    cols = ["Venue", "Matches", "Avg 1st Inns", "Avg 2nd Inns", "Highest", "Lowest",
            "Bat First Win %", "Chase Win %", "Top Team"]
    if m.empty:
        return pd.DataFrame(columns=cols)
    g = m.groupby("venue").agg(Matches=("match_id", "size"), a1=("first_innings_score", "mean"),
                               a2=("second_innings_score", "mean"),
                               h1=("first_innings_score", "max"), h2=("second_innings_score", "max"),
                               l1=("first_innings_score", "min"))
    dec = m[m["decided"]].groupby("venue")["bat_first_won"].mean()
    g["Bat First Win %"] = (dec * 100).round(1)
    g["Chase Win %"] = (100 - g["Bat First Win %"]).round(1)
    g["Avg 1st Inns"] = g["a1"].round(1)
    g["Avg 2nd Inns"] = g["a2"].round(1)
    g["Highest"] = g[["h1", "h2"]].max(axis=1).astype(int)
    g["Lowest"] = g["l1"].astype(int)
    top = (m[m["winner"].notna()].groupby(["venue", "winner"]).size().reset_index(name="n")
           .sort_values(["venue", "n"], ascending=[True, False]).drop_duplicates("venue").set_index("venue"))
    g["Top Team"] = top["winner"]
    g = g.reset_index().rename(columns={"venue": "Venue"})
    return g[cols].sort_values("Matches", ascending=False).reset_index(drop=True)


def season_summary(m, b) -> pd.DataFrame:
    """Season-wise matches, runs, wickets, average score, sixes."""
    g = b.groupby("season").agg(Runs=("total_runs", "sum"), Wickets=("out_flag", "sum"),
                                Fours=("is_four", "sum"), Sixes=("is_six", "sum"))
    g["Matches"] = m.groupby("season").size()
    avg1 = m.groupby("season")["first_innings_score"].mean().round(1)
    g["Avg 1st Inns"] = avg1
    g["Runs / Match"] = (g["Runs"] / g["Matches"]).round(1)
    g["Sixes / Match"] = (g["Sixes"] / g["Matches"]).round(1)
    return g.reset_index().rename(columns={"season": "Season"})


# ----------------------------------------------------------------------------
# Phases (Powerplay 1-6, Middle 7-15, Death 16-20)
# ----------------------------------------------------------------------------
def phase_summary(b, by=None) -> pd.DataFrame:
    """Phase-wise avg runs, run rate, wickets, boundaries, dot %. by='team_bat' -> team-wise."""
    keys = ([by] if by else []) + ["match_id", "innings", "phase"]
    per = (b.groupby(keys).agg(runs=("total_runs", "sum"), wkts=("out_flag", "sum"), legal=("legal", "sum"),
                               bnd=("is_four", "sum"), six=("is_six", "sum"), dots=("bowler_dot", "sum"))
           .reset_index())
    gk = ([by] if by else []) + ["phase"]
    g = per.groupby(gk).agg(Avg_Runs=("runs", "mean"), Avg_Wickets=("wkts", "mean"), Runs=("runs", "sum"),
                            Legal=("legal", "sum"), Fours=("bnd", "sum"), Sixes=("six", "sum"),
                            Dots=("dots", "sum")).reset_index()
    g["Run Rate"] = _safe_div(g["Runs"] * 6, g["Legal"]).round(2)
    g["Dot %"] = _safe_div(g["Dots"] * 100, g["Legal"]).round(1)
    g["Avg_Runs"] = g["Avg_Runs"].round(1)
    g["Avg_Wickets"] = g["Avg_Wickets"].round(2)
    g["phase"] = pd.Categorical(g["phase"], PHASES, ordered=True)
    return g.sort_values(gk).reset_index(drop=True).rename(columns={"phase": "Phase"})


def batter_phase(b, batter) -> pd.DataFrame:
    x = b[b["batter"] == batter]
    g = x.groupby("phase").agg(Runs=("batter_runs", "sum"), Balls=("ball_faced", "sum"),
                               Fours=("is_four", "sum"), Sixes=("is_six", "sum")).reset_index()
    g["SR"] = _safe_div(g["Runs"] * 100, g["Balls"]).round(1)
    g["phase"] = pd.Categorical(g["phase"], PHASES, ordered=True)
    return g.sort_values("phase").rename(columns={"phase": "Phase"}).reset_index(drop=True)


def bowler_phase(b, bowler) -> pd.DataFrame:
    x = b[b["bowler"] == bowler]
    g = x.groupby("phase").agg(Balls=("legal", "sum"), Runs=("bowler_runs", "sum"),
                               Wickets=("bowler_wkt", "sum"), Dots=("bowler_dot", "sum")).reset_index()
    g["Economy"] = _safe_div(g["Runs"] * 6, g["Balls"]).round(2)
    g["Dot %"] = _safe_div(g["Dots"] * 100, g["Balls"]).round(1)
    g["phase"] = pd.Categorical(g["phase"], PHASES, ordered=True)
    return g.sort_values("phase").rename(columns={"phase": "Phase"}).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Generic builder (used by the Custom Explorer)
# ----------------------------------------------------------------------------
METRICS = {
    "Runs": ("sum", "batter_runs"),
    "Balls Faced": ("sum", "ball_faced"),
    "Fours": ("sum", "is_four"),
    "Sixes": ("sum", "is_six"),
    "Wickets": ("sum", "bowler_wkt"),
    "Dot Balls": ("sum", "bowler_dot"),
}
GROUPS = {"Season": "season", "Batting Team": "team_bat", "Bowling Team": "team_bowl", "Venue": "venue",
          "Phase": "phase", "Batter": "batter", "Bowler": "bowler"}


def custom_metric(b, group_label, metric) -> pd.DataFrame:
    col = GROUPS[group_label]
    if metric == "Run Rate":
        g = b.groupby(col).agg(r=("total_runs", "sum"), l=("legal", "sum")).reset_index()
        g["Run Rate"] = _safe_div(g["r"] * 6, g["l"]).round(2)
        return g[[col, "Run Rate"]].rename(columns={col: group_label})
    if metric == "Strike Rate":
        g = b.groupby(col).agg(r=("batter_runs", "sum"), f=("ball_faced", "sum")).reset_index()
        g["Strike Rate"] = _safe_div(g["r"] * 100, g["f"]).round(2)
        return g[[col, "Strike Rate"]].rename(columns={col: group_label})
    if metric == "Economy":
        g = b.groupby(col).agg(r=("bowler_runs", "sum"), l=("legal", "sum")).reset_index()
        g["Economy"] = _safe_div(g["r"] * 6, g["l"]).round(2)
        return g[[col, "Economy"]].rename(columns={col: group_label})
    agg, c = METRICS[metric]
    g = b.groupby(col)[c].sum().reset_index().rename(columns={col: group_label, c: metric})
    return g
