"""Live model tests (the model must be trained first):  python -m pytest tests -q"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.live_model import _state_features, build_chase_frame, load_bundle, predict_state

bundle = load_bundle()


def test_no_leakage_features():
    df = build_chase_frame()
    assert (df["balls_left"] > 0).all() and (df["runs_left"] > 0).all()       # no trivial rows
    assert df.groupby("match_id")["won"].nunique().max() == 1                  # one label per match
    assert df["balls_bowled"].min() >= 1


def test_state_formula():
    f = _state_features([60], [2], [60], [180])
    assert f["runs_left"][0] == 120 and f["balls_left"][0] == 60 and abs(f["rrr"][0] - 12) < 1e-9


@pytest.mark.skipif(bundle is None, reason="model is not trained")
def test_prediction_monotonic():
    easy = predict_state(bundle, "MI", "CSK", "Mumbai", 150, 120, 90, 2)["batting_win_prob"]
    hard = predict_state(bundle, "MI", "CSK", "Mumbai", 200, 100, 90, 7)["batting_win_prob"]
    assert easy > 0.8 > 0.3 > hard
