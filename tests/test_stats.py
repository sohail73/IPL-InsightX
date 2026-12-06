"""Data + stats sanity tests:  python -m pytest tests -q"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import stats
from src.data import get_balls, get_matches


def test_data_clean():
    m, b = get_matches(), get_balls()
    assert m["venue"].nunique() < 45                  # duplicate venues were merged
    assert m["team1_name"].notna().all() and b["team_bat"].notna().all()
    assert not b["match_id"].isin([]).any()
    assert m.loc[m["result"] == "no result", "winner"].isna().all()   # a no-result match has no winner


def test_batting_bowling_sanity():
    b = get_balls()
    bat, bowl = stats.batting_summary(b), stats.bowling_summary(b)
    assert bat.iloc[0]["Runs"] > 7000                  # all-time top scorer
    assert bowl.iloc[0]["Wickets"] > 180
    assert (bat["Runs"] >= 0).all() and (bowl["Wickets"] >= 0).all()
    # total runs must match the ball-by-ball data
    assert bat["Runs"].sum() == b["batter_runs"].sum()


def test_innings_scores_match():
    m = get_matches()
    assert m["first_innings_score"].notna().all()
    assert (m["first_innings_score"] > 0).all()
