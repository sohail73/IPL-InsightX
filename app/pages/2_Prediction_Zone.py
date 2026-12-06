"""
Page 2 - PREDICTION ZONE  (Live Win Probability)
3 tabs: Live Win Predictor | Match Replay | Model Report
Model: src/live_model.py   (train: python scripts/train_live_model.py)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.utils import ui
from src.data import TEAM_COLOR, TEAM_FULL, get_matches, match_label
from src.live_model import MODEL_PATH, load_bundle, load_metrics, predict_state, replay_match, train_and_save

ui.header("Prediction", "Live win probability: the chance that the batting team wins at any moment of a chase.", accent="Zone", label="Page 2")


@st.cache_resource(show_spinner="Loading model...")
def get_bundle():
    return load_bundle()


bundle = get_bundle()
if bundle is None:
    st.warning("The model has not been trained yet. Train it with the button below (about 30-60 seconds) "
               "or run `python scripts/train_live_model.py` in a terminal.")
    if st.button("Train model now", type="primary"):
        with st.spinner("Training... (comparing 4 models with a time-based split)"):
            train_and_save(verbose=False)
        get_bundle.clear()
        st.rerun()
    st.stop()

metrics = load_metrics() or {}
tabs = st.tabs(["Live Win Predictor", "Match Replay", "Model Report"])

# ============================================================ 1. LIVE PREDICTOR
with tabs[0]:
    st.write("Enter the current situation of a chase and the model will estimate the batting team's win probability.")
    teams = bundle["teams"]
    c1, c2, c3 = st.columns(3)
    bat = c1.selectbox("Batting team (chasing)", teams, index=teams.index("MI") if "MI" in teams else 0,
                       format_func=lambda t: f"{t} - {TEAM_FULL[t]}")
    bowl_opts = [t for t in teams if t != bat]
    bowl = c2.selectbox("Bowling team", bowl_opts, index=0, format_func=lambda t: f"{t} - {TEAM_FULL[t]}")
    cities = bundle["cities"]
    city = c3.selectbox("City", cities, index=cities.index("Mumbai") if "Mumbai" in cities else 0)

    c1, c2, c3, c4, c5 = st.columns(5)
    target = c1.number_input("Target", 40, 300, 180)
    overs = c2.number_input("Overs completed", 0, 19, 10)
    balls_in = c3.number_input("Balls in current over", 0, 5, 0)
    score = c4.number_input("Current score", 0, 299, 85)
    wkts = c5.number_input("Wickets lost", 0, 10, 3)

    res = predict_state(bundle, bat, bowl, city, target, score, overs * 6 + balls_in, wkts)
    p = res["batting_win_prob"]
    st.divider()
    left, right = st.columns([1, 1])
    with left:
        fig = go.Figure(go.Indicator(mode="gauge+number", value=p * 100, number={"suffix": "%"},
                                     title={"text": f"{bat} win probability"},
                                     gauge={"axis": {"range": [0, 100]}, "bar": {"color": TEAM_COLOR.get(bat, "#FF7A00")},
                                            "steps": [{"range": [0, 50], "color": "rgba(150,150,150,0.15)"}]}))
        fig.update_layout(height=280, margin=dict(l=20, r=20, t=60, b=10))
        ui.chart(fig, "gauge")
    with right:
        bar = pd.DataFrame({"Team": [bat, bowl], "Win %": [round(p * 100, 1), round((1 - p) * 100, 1)]})
        ui.chart(px.bar(bar, x="Win %", y="Team", orientation="h", color="Team", color_discrete_map=TEAM_COLOR, text="Win %",
                        range_x=[0, 100], title="Win probability").update_layout(showlegend=False, height=280), "wp_bar")
    ui.kpis([("Runs needed", res["runs_left"]), ("Balls left", res["balls_left"]),
             ("Required RR", res["rrr"] if res["rrr"] is not None else "-"), ("Current RR", res["crr"])])
    if res["status"] != "live":
        st.success(f"Result already decided: {res['status']}")
    else:
        gap = (res["rrr"] or 0) - res["crr"]
        if gap > 2:
            st.warning(f"The required rate is {gap:.1f} higher than the current rate: {bat} is under pressure.")
        elif gap < -1:
            st.success(f"The current rate is {abs(gap):.1f} higher than required: {bat} is in a comfortable position.")
        else:
            st.info("The match is balanced: required and current rates are almost equal.")

    # what-if: how the probability changes with wickets lost
    wk_curve = pd.DataFrame([{"Wickets lost": w, f"{bat} win %": round(predict_state(
        bundle, bat, bowl, city, target, score, overs * 6 + balls_in, w)["batting_win_prob"] * 100, 1)} for w in range(0, 10)])
    ui.chart(px.line(wk_curve, x="Wickets lost", y=f"{bat} win %", markers=True, title="What-if: win probability by wickets lost"), "whatif")
    st.caption("The model covers only the 10 current teams. The probability is a model estimate, not a guarantee.")

# ================================================================ 2. REPLAY
with tabs[1]:
    st.write("Pick a past match and see how the win probability changed ball by ball during the chase.")
    m = get_matches()
    m = m[(m["overs"] == 20) & m["second_innings_score"].notna()]
    c1, c2 = st.columns([1, 3])
    season = c1.selectbox("Season", sorted(m["season"].unique(), reverse=True), key="rp_season")
    ms = m[m["season"] == season].sort_values("match_date")
    labels = {int(r["match_id"]): match_label(r) for _, r in ms.iterrows()}
    mid = c2.selectbox("Match", list(labels.keys()), format_func=lambda k: labels[k], key="rp_match")
    row = m[m["match_id"] == mid].iloc[0]
    fr = replay_match(bundle, mid)
    if fr.empty:
        st.info("No replay data is available for this match.")
    else:
        chase = row["chase_team"]
        ui.kpis([("Target", int(row["first_innings_score"] + 1)), ("Chasing team", chase),
                 ("Final", f"{int(row['second_innings_score'])}/{int(row['second_innings_wkts'])}"),
                 ("Result", f"{row['winner']} won" if pd.notna(row["winner"]) else str(row["result"]))])
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=fr["balls_bowled"] / 6, y=fr["win_prob"] * 100, mode="lines", name=f"{chase} win %",
                                 line=dict(color=TEAM_COLOR.get(chase, "#FF7A00"), width=3),
                                 customdata=fr[["over_label", "score", "wickets_lost"]],
                                 hovertemplate="Over %{customdata[0]}<br>Score %{customdata[1]}/%{customdata[2]}<br>Win %{y:.1f}%<extra></extra>"))
        for ev, colr, sym in [("Wicket", "#E63946", "x"), ("Six", "#2A9D8F", "star"), ("Four", "#F9C80E", "circle")]:
            e = fr[fr["event"] == ev]
            fig.add_trace(go.Scatter(x=e["balls_bowled"] / 6, y=e["win_prob"] * 100, mode="markers", name=ev,
                                     marker=dict(color=colr, size=9, symbol=sym), hoverinfo="skip"))
        fig.add_hline(y=50, line_dash="dot", line_color="gray")
        fig.update_layout(title="Win probability worm (batting team)", xaxis_title="Overs", yaxis_title=f"{chase} win %",
                          yaxis=dict(range=[0, 100]), height=430)
        ui.chart(fig, "replay")
        sc = px.line(fr, x=fr["balls_bowled"] / 6, y="score", title="Score progression", labels={"x": "Overs", "score": "Runs"})
        sc.add_hline(y=row["first_innings_score"] + 1, line_dash="dash", annotation_text="Target")
        ui.chart(sc, "replay_score")
        st.caption("Note: the deployed model is trained on all matches, so replays of past matches are in-sample. "
                   "See the 'Model Report' tab for the real accuracy (2023+ test matches).")

# ============================================================ 3. MODEL REPORT
with tabs[2]:
    if not metrics:
        st.info("Metrics file not found. Please retrain the model.")
    else:
        t, sp = metrics["test"], metrics["split"]
        st.success(f"Best model: **{metrics['best_model']}** (chosen by validation log-loss) | trained {metrics['trained_at']}")
        ui.kpis([("Test Accuracy", f"{t['accuracy']:.1%}"), ("ROC-AUC", f"{t['roc_auc']:.3f}"),
                 ("Log loss", f"{t['log_loss']:.3f}"), ("Brier score", f"{t['brier']:.3f}")])
        st.info(f"**Validation setup (time-based, no leakage):** train {sp['train']} | validation {sp['validation']} | "
                f"test {sp['test']} ({sp['test_matches']} matches, {sp['test_rows']:,} ball-states). "
                f"A random split was not used, because balls from the same match would land in both train and test and inflate the accuracy. "
                f"Baseline (always predicting the majority class) = {metrics['baseline_accuracy']:.1%}.")
        comp = pd.DataFrame(metrics["comparison"])
        st.subheader("Model comparison")
        show = comp[["model", "val_accuracy", "val_roc_auc", "val_log_loss", "test_accuracy", "test_roc_auc", "test_log_loss"]]
        ui.table(show.rename(columns={"model": "Model", "val_accuracy": "Val Acc", "val_roc_auc": "Val AUC", "val_log_loss": "Val LogLoss",
                                      "test_accuracy": "Test Acc", "test_roc_auc": "Test AUC", "test_log_loss": "Test LogLoss"}))
        st.caption("The model is chosen by log-loss on the validation season (2022), not on the test set, to avoid cherry-picking.")
        c1, c2 = st.columns(2)
        with c1:
            stg = pd.DataFrame(metrics["by_stage"])
            ui.chart(px.bar(stg, x="stage", y="accuracy", text=stg["accuracy"].map("{:.0%}".format), hover_data=["rows"],
                            title="Accuracy by match stage (test set)").update_yaxes(range=[0, 1], tickformat=".0%"), "m1")
        with c2:
            roc = metrics["roc"]
            fig = go.Figure([go.Scatter(x=roc["fpr"], y=roc["tpr"], mode="lines", name="Model"),
                             go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color="gray"), name="Random")])
            fig.update_layout(title=f"ROC curve (AUC = {t['roc_auc']:.3f})", xaxis_title="False positive rate", yaxis_title="True positive rate")
            ui.chart(fig, "m2")
        c1, c2 = st.columns(2)
        with c1:
            cm = metrics["confusion_matrix"]
            ui.chart(px.imshow(cm, text_auto=True, x=["Pred: Lose", "Pred: Win"], y=["Actual: Lose", "Actual: Win"],
                               color_continuous_scale="Blues", title="Confusion matrix (threshold 0.5)"), "m3")
        with c2:
            cal = pd.DataFrame(metrics["calibration"])
            fig = go.Figure([go.Scatter(x=cal["pred"], y=cal["actual"], mode="lines+markers", name="Model"),
                             go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color="gray"), name="Perfect")])
            fig.update_layout(title="Calibration: predicted vs actual win rate", xaxis_title="Predicted probability", yaxis_title="Actual win rate")
            ui.chart(fig, "m4")
        imp = pd.DataFrame(metrics["importance"])
        ui.chart(px.bar(imp.sort_values("importance"), x="importance", y="feature", orientation="h",
                        title="Feature importance (permutation, log-loss drop)"), "m5")
        st.caption("Early in a chase (first 5 overs) the outcome is uncertain, so accuracy is lower and rises as the match progresses. This reflects cricket itself, not a weakness of the model.")
