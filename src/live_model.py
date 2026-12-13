"""
src/live_model.py  -  LIVE WIN PROBABILITY MODEL (2nd innings / chase)
======================================================================
Question: "During a chase, what is the probability that the batting team wins from this exact moment?"

Flow:
  1. build_chase_frame()  : builds the match state after every delivery
                            (runs_left, balls_left, wickets_left, crr, rrr, target, teams, city)
  2. train_and_save()     : TIME-BASED split, 4 models compare, best model save (.pkl + metrics .json)
  3. predict_state()      : single prediction for the app and the API
  4. replay_match()       : ball-by-ball win-probability graph of a past match

Validation (time-based, to avoid leakage):
  - Train <= 2021, Validation = 2022  -> the best model is chosen here
  - Final test = 2023+                -> reported only once
  - The deployed model is refit on all data.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, brier_score_loss, confusion_matrix, log_loss,
                             roc_auc_score, roc_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from .data import CURRENT_TEAMS, ROOT, get_balls, get_matches

MODEL_PATH = ROOT / "models" / "live_win_pipeline.pkl"
METRICS_PATH = ROOT / "models" / "live_win_metrics.json"

NUM = ["runs_left", "balls_left", "wickets_left", "crr", "rrr", "target"]
CAT = ["team_batting", "team_bowling", "city"]
FEATURES = CAT + NUM
STAGES = [("Overs 1-5", 1, 30), ("Overs 6-10", 31, 60), ("Overs 11-15", 61, 90),
          ("Overs 16-18", 91, 108), ("Overs 19-20", 109, 120)]


# ----------------------------------------------------------------------------
# 1) Dataset
# ----------------------------------------------------------------------------
def _state_features(score, wickets_lost, balls_bowled, target):
    """The same formulas are used for training, replay and live prediction."""
    score = np.asarray(score, dtype=float)
    balls_bowled = np.asarray(balls_bowled, dtype=float)
    balls_left = 120 - balls_bowled
    runs_left = np.asarray(target, dtype=float) - score
    crr = np.where(balls_bowled > 0, score * 6 / np.where(balls_bowled == 0, 1, balls_bowled), 0.0)
    rrr = np.where(balls_left > 0, runs_left * 6 / np.where(balls_left == 0, 1, balls_left), 99.0)
    return {
        "runs_left": runs_left, "balls_left": balls_left,
        "wickets_left": 10 - np.asarray(wickets_lost, dtype=float),
        "crr": crr, "rrr": rrr, "target": np.asarray(target, dtype=float),
    }


def build_chase_frame(m=None, b=None, only_current=True, drop_trivial=True, match_ids=None) -> pd.DataFrame:
    """State after every legal ball of the 2nd innings. won=1 if the batting team won."""
    m = get_matches() if m is None else m
    b = get_balls() if b is None else b
    mm = m[(m["overs"] == 20) & m["first_innings_score"].notna()]
    if match_ids is not None:
        mm = mm[mm["match_id"].isin(match_ids)]
    else:
        mm = mm[mm["result"] == "win"]                      # ties and no-results are excluded from training
    if only_current:
        mm = mm[mm["team1_name"].isin(CURRENT_TEAMS) & mm["team2_name"].isin(CURRENT_TEAMS)]
    ch = b[(b["innings"] == 2) & b["match_id"].isin(mm["match_id"])].copy()
    ch = ch.sort_values(["match_id", "over_number", "ball_number"], kind="stable")
    ch["balls_bowled"] = ch.groupby("match_id")["legal"].cumsum()
    ch["score"] = ch.groupby("match_id")["total_runs"].cumsum()
    ch["wickets_lost"] = ch.groupby("match_id")["out_flag"].cumsum()
    ch["boundary"] = np.where(ch["is_six"], 6, np.where(ch["is_four"], 4, 0))
    # final state after each legal ball (extra rows for wides/no-balls are merged)
    ch = ch.groupby(["match_id", "balls_bowled"], as_index=False).agg(
        score=("score", "last"), wickets_lost=("wickets_lost", "last"), batter=("batter", "last"),
        bowler=("bowler", "last"), boundary=("boundary", "max"), wicket=("out_flag", "max"),
        team_batting=("team_bat", "first"), team_bowling=("team_bowl", "first"))
    info = mm.set_index("match_id")
    ch["target"] = ch["match_id"].map(info["first_innings_score"]) + 1
    ch["city"] = ch["match_id"].map(info["city"])
    ch["season"] = ch["match_id"].map(info["season"])
    ch["won"] = (ch["team_batting"] == ch["match_id"].map(info["winner"])).astype(int)
    ch = ch[ch["balls_bowled"] > 0]
    feats = pd.DataFrame(_state_features(ch["score"], ch["wickets_lost"], ch["balls_bowled"], ch["target"]),
                         index=ch.index)
    ch = pd.concat([ch.drop(columns=["target"]), feats], axis=1)
    if drop_trivial:   # drop rows where the result is already decided (target reached / all out / overs finished)
        ch = ch[(ch["runs_left"] > 0) & (ch["wickets_left"] > 0) & (ch["balls_left"] > 0)]
    return ch.reset_index(drop=True)


# ----------------------------------------------------------------------------
# 2) Training
# ----------------------------------------------------------------------------
def make_pipeline(model) -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT),
        ("num", StandardScaler(), NUM),
    ])
    return Pipeline([("prep", pre), ("model", model)])


def candidate_models() -> dict:
    models = {
        "Logistic Regression": LogisticRegression(max_iter=2000),
        "Decision Tree": DecisionTreeClassifier(max_depth=7, min_samples_leaf=200, random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=150, min_samples_leaf=60, max_depth=14,
                                                n_jobs=-1, random_state=42),
    }
    try:
        from xgboost import XGBClassifier
        models["XGBoost"] = XGBClassifier(n_estimators=250, max_depth=4, learning_rate=0.05, subsample=0.8,
                                          colsample_bytree=0.8, eval_metric="logloss", n_jobs=-1, random_state=42)
    except Exception:       # skip XGBoost if it is not installed
        pass
    return models


def _scores(y, p) -> dict:
    return {"accuracy": round(float(accuracy_score(y, p > 0.5)), 4), "roc_auc": round(float(roc_auc_score(y, p)), 4),
            "log_loss": round(float(log_loss(y, p)), 4), "brier": round(float(brier_score_loss(y, p)), 4)}


def train_and_save(verbose=True) -> dict:
    t0 = time.time()
    df = build_chase_frame()
    train = df[df["season"] <= 2021].reset_index(drop=True)
    val = df[df["season"] == 2022].reset_index(drop=True)
    test = df[df["season"] >= 2023].reset_index(drop=True)
    if verbose:
        print(f"Rows: train {len(train):,} | val {len(val):,} | test {len(test):,} "
              f"(matches: {train.match_id.nunique()} / {val.match_id.nunique()} / {test.match_id.nunique()})")

    # --- model selection on VALIDATION (2022) ---
    rows, fitted = [], {}
    for name, mdl in candidate_models().items():
        pipe = make_pipeline(mdl).fit(train[FEATURES], train["won"])
        sc = _scores(val["won"], pipe.predict_proba(val[FEATURES])[:, 1])
        rows.append({"model": name, **{f"val_{k}": v for k, v in sc.items()}})
        fitted[name] = pipe
        if verbose:
            print(f"  {name:20s} val acc {sc['accuracy']:.3f} | logloss {sc['log_loss']:.3f}")
    best = min(rows, key=lambda r: r["val_log_loss"])["model"]

    # --- final TEST (2023+): models refit on train + validation ---
    trainval = pd.concat([train, val])
    test_rows, best_pipe = [], None
    for name, mdl in candidate_models().items():
        pipe = make_pipeline(mdl).fit(trainval[FEATURES], trainval["won"])
        p = pipe.predict_proba(test[FEATURES])[:, 1]
        test_rows.append({"model": name, **{f"test_{k}": v for k, v in _scores(test["won"], p).items()}})
        if name == best:
            best_pipe, best_p = pipe, p
    comp = pd.DataFrame(rows).merge(pd.DataFrame(test_rows), on="model")

    # --- detailed metrics of best model on test ---
    y = test["won"].to_numpy()
    cm = confusion_matrix(y, best_p > 0.5).tolist()
    fpr, tpr, _ = roc_curve(y, best_p)
    keep = np.unique(np.linspace(0, len(fpr) - 1, 120).astype(int))
    stage = []
    for label, lo, hi in STAGES:
        s = test[(test["balls_bowled"] >= lo) & (test["balls_bowled"] <= hi)]
        pp = best_p[s.index.to_numpy()]
        stage.append({"stage": label, "accuracy": round(float(((pp > 0.5) == s["won"].to_numpy()).mean()), 4),
                      "rows": int(len(s))})
    bins = np.linspace(0, 1, 11)
    cal = pd.DataFrame({"p": best_p, "y": y})
    cal["bin"] = pd.cut(cal["p"], bins, include_lowest=True)
    cal = cal.groupby("bin", observed=True).agg(pred=("p", "mean"), actual=("y", "mean"), n=("y", "size")).reset_index(drop=True)

    samp = test.sample(min(8000, len(test)), random_state=0)
    pi = permutation_importance(best_pipe, samp[FEATURES], samp["won"], n_repeats=3, random_state=0,
                                scoring="neg_log_loss", n_jobs=1)
    imp = (pd.DataFrame({"feature": FEATURES, "importance": pi.importances_mean})
           .sort_values("importance", ascending=False))

    base_rate = float(max(y.mean(), 1 - y.mean()))
    metrics = {
        "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "best_model": best,
        "split": {"train": "2008-2021", "validation": "2022", "test": "2023+",
                  "train_rows": int(len(train)), "val_rows": int(len(val)), "test_rows": int(len(test)),
                  "test_matches": int(test["match_id"].nunique())},
        "baseline_accuracy": round(base_rate, 4),
        "test": _scores(y, best_p),
        "confusion_matrix": cm,
        "roc": {"fpr": [round(float(x), 4) for x in fpr[keep]], "tpr": [round(float(x), 4) for x in tpr[keep]]},
        "by_stage": stage,
        "calibration": cal.round(4).to_dict(orient="list"),
        "importance": imp.round(5).to_dict(orient="records"),
        "comparison": comp.to_dict(orient="records"),
    }

    # --- deployment model: best model refit on all data ---
    final = make_pipeline(candidate_models()[best]).fit(df[FEATURES], df["won"])
    bundle = {"pipeline": final, "features": FEATURES, "best_model": best,
              "teams": sorted(CURRENT_TEAMS), "cities": sorted(df["city"].dropna().unique().tolist()),
              "trained_at": metrics["trained_at"]}
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2))
    if verbose:
        print(f"Best: {best} | TEST acc {metrics['test']['accuracy']:.3f} auc {metrics['test']['roc_auc']:.3f} "
              f"logloss {metrics['test']['log_loss']:.3f} | baseline {base_rate:.3f}")
        print(f"Saved {MODEL_PATH.name} + {METRICS_PATH.name} in {time.time() - t0:.0f}s")
    return metrics


# ----------------------------------------------------------------------------
# 3) Prediction
# ----------------------------------------------------------------------------
def load_bundle():
    if not MODEL_PATH.exists():
        return None
    return joblib.load(MODEL_PATH)


def load_metrics():
    if not METRICS_PATH.exists():
        return None
    return json.loads(METRICS_PATH.read_text())


def predict_state(bundle, batting, bowling, city, target, score, balls_bowled, wickets_lost) -> dict:
    """Single live prediction. balls_bowled = legal balls (12.3 over = 75)."""
    if batting == bowling:
        raise ValueError("Batting and bowling teams must be different.")
    f = _state_features([score], [wickets_lost], [balls_bowled], [target])
    out = {"runs_left": int(f["runs_left"][0]), "balls_left": int(f["balls_left"][0]),
           "wickets_left": int(f["wickets_left"][0]), "crr": round(float(f["crr"][0]), 2),
           "rrr": round(float(f["rrr"][0]), 2) if f["balls_left"][0] > 0 else None}
    if f["runs_left"][0] <= 0:
        p, status = 1.0, "chase complete (batting team won)"
    elif f["wickets_left"][0] <= 0 or f["balls_left"][0] <= 0:
        p, status = 0.0, "chase over (bowling team won)"
    else:
        row = pd.DataFrame([{"team_batting": batting, "team_bowling": bowling, "city": city,
                             **{k: float(v[0]) for k, v in f.items()}}])
        p, status = float(bundle["pipeline"].predict_proba(row[FEATURES])[0, 1]), "live"
    out.update({"batting_team": batting, "bowling_team": bowling,
                "batting_win_prob": round(p, 4), "bowling_win_prob": round(1 - p, 4), "status": status})
    return out


def replay_match(bundle, match_id) -> pd.DataFrame:
    """Ball-by-ball win probability of the chasing team for one match."""
    fr = build_chase_frame(only_current=False, drop_trivial=False, match_ids=[match_id])
    if fr.empty:
        return fr
    first = fr.iloc[[0]].copy()          # over 0 ka starting point
    first[["balls_bowled", "score", "wickets_lost", "boundary", "wicket"]] = 0
    first["batter"], first["bowler"] = "", ""
    fr = pd.concat([first, fr], ignore_index=True)
    fr = pd.concat([fr.drop(columns=["runs_left", "balls_left", "wickets_left", "crr", "rrr", "target"]),
                    pd.DataFrame(_state_features(fr["score"], fr["wickets_lost"], fr["balls_bowled"], fr["target"]))], axis=1)
    prob = bundle["pipeline"].predict_proba(fr[FEATURES])[:, 1]
    prob = np.where(fr["runs_left"] <= 0, 1.0, np.where((fr["wickets_left"] <= 0) | (fr["balls_left"] <= 0), 0.0, prob))
    fr["win_prob"] = prob
    fr["over_label"] = (fr["balls_bowled"] // 6).astype(str) + "." + (fr["balls_bowled"] % 6).astype(str)
    fr["event"] = np.where(fr["wicket"].astype(bool), "Wicket", np.where(fr["boundary"] == 6, "Six",
                                                                       np.where(fr["boundary"] == 4, "Four", "")))
    return fr
