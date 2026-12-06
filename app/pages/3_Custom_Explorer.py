"""
Page 3 - CUSTOM CROSS-SECTION EXPLORER
A Team Comparison | B Player Comparison | C Season Comparison | D Venue Comparison | E Custom Filters
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.utils import ui
from src import stats
from src.data import PHASES, TEAM_COLOR, get_balls, get_matches, seasons_list

ui.header("Custom", "Explore, filter, compare and export IPL data with complete user control.", accent="Explorer", label="Page 3")

M, B = get_matches(), get_balls()
SEASONS = seasons_list()
TEAMS = ui.all_teams()

tabs = st.tabs(["Team", "Player", "Season", "Venue", "Custom Filters"])


@st.cache_data(show_spinner=False)
def career_bat():
    return stats.batting_summary(B)


@st.cache_data(show_spinner=False)
def career_bowl():
    return stats.bowling_summary(B)


# ================================================================ A. TEAMS
with tabs[0]:
    c1, c2, c3 = st.columns(3)
    t1 = c1.selectbox("Team 1", TEAMS, index=TEAMS.index("CSK"), format_func=ui.team_label, key="ta")
    t2 = c2.selectbox("Team 2", [t for t in TEAMS if t != t1], index=[t for t in TEAMS if t != t1].index("MI"),
                      format_func=ui.team_label, key="tb")
    rng = c3.select_slider("Season range", SEASONS, value=(SEASONS[0], SEASONS[-1]), key="t_rng")
    seas = [s for s in SEASONS if rng[0] <= s <= rng[1]]
    ms = stats.filter_matches(M, seas)
    ts = stats.team_summary(ms)
    pair = ts[ts["Team"].isin([t1, t2])].set_index("Team")
    h2h = stats.head_to_head(ms, t1, t2)
    if len(pair) < 2:
        st.info("No matches between these two teams in the selected seasons.")
    else:
        ui.kpis([(f"{t1} win %", f"{pair.loc[t1, 'Win %']}%"), (f"{t2} win %", f"{pair.loc[t2, 'Win %']}%"),
                 ("Head-to-head matches", h2h["matches"]), ("H2H record", f"{h2h[t1]} - {h2h[t2]}")])
        c1, c2 = st.columns(2)
        with c1:
            hh = pd.DataFrame({"Team": [t1, t2], "Wins": [h2h[t1], h2h[t2]]})
            ui.chart(px.bar(hh, x="Team", y="Wins", color="Team", color_discrete_map=TEAM_COLOR, text="Wins",
                            title="Head-to-head wins").update_layout(showlegend=False), "ta1")
        with c2:
            cmp_ = pair.reset_index().melt("Team", ["Avg Score", "Avg Conceded"], var_name="Metric", value_name="Runs")
            ui.chart(px.bar(cmp_, x="Metric", y="Runs", color="Team", barmode="group", color_discrete_map=TEAM_COLOR,
                            title="Batting vs bowling: average score and conceded"), "ta2")
        bb = stats.filter_balls(B, seas)
        rows = []
        for t in (t1, t2):
            bat = bb[bb["team_bat"] == t]
            bowl = bb[bb["team_bowl"] == t]
            nm = max(len(ms[(ms["team1_name"] == t) | (ms["team2_name"] == t)]), 1)
            rows.append({"Team": t, "Run Rate (bat)": round(bat["total_runs"].sum() * 6 / max(bat["legal"].sum(), 1), 2),
                         "Economy (bowl)": round(bowl["total_runs"].sum() * 6 / max(bowl["legal"].sum(), 1), 2),
                         "Sixes / match": round(bat["is_six"].sum() / nm, 1), "Wickets / match": round(bowl["out_flag"].sum() / nm, 1)})
        det = pd.DataFrame(rows)
        c1, c2 = st.columns(2)
        with c1:
            ui.chart(px.bar(det.melt("Team", var_name="Metric", value_name="Value"), x="Metric", y="Value", color="Team", barmode="group",
                            color_discrete_map=TEAM_COLOR, title="Batting and bowling comparison"), "ta3")
        with c2:
            ph = stats.phase_summary(bb[bb["team_bat"].isin([t1, t2])], by="team_bat")
            ph["Phase"] = ph["Phase"].astype(str)
            ui.chart(px.bar(ph, x="Phase", y="Run Rate", color="team_bat", barmode="group", color_discrete_map=TEAM_COLOR,
                            category_orders={"Phase": PHASES}, title="Run rate by phase"), "ta4")
        # venue-wise
        both = stats.team_long(ms)
        both = both[both["team"].isin([t1, t2])]
        vtab = both.groupby(["venue", "team"]).agg(Played=("won", "size"), Won=("won", "sum")).reset_index()
        top_v = vtab.groupby("venue")["Played"].sum().sort_values(ascending=False).head(10).index
        vtab = vtab[vtab["venue"].isin(top_v)]
        vtab["Win %"] = (vtab["Won"] * 100 / vtab["Played"]).round(1)
        ui.chart(px.bar(vtab, x="venue", y="Win %", color="team", barmode="group", color_discrete_map=TEAM_COLOR,
                        title="Venue-wise win % (top 10 venues)").update_xaxes(tickangle=-40), "ta5")
        yr = both.groupby(["season", "team"]).agg(Played=("won", "size"), Won=("won", "sum")).reset_index()
        yr["Win %"] = (yr["Won"] * 100 / yr["Played"]).round(1)
        ui.chart(px.line(yr, x="season", y="Win %", color="team", markers=True, color_discrete_map=TEAM_COLOR,
                         title="Season-wise win %"), "ta6")
        ui.table(pair.reset_index())
        ui.download(pair.reset_index(), f"{t1}_vs_{t2}.csv", key="dl_team")

# =============================================================== B. PLAYERS
with tabs[1]:
    kind = st.radio("Compare", ["Batsman vs Batsman", "Bowler vs Bowler"], horizontal=True, key="pk")
    if kind.startswith("Bat"):
        tbl, name_col, defaults = career_bat(), "Player", ["V Kohli", "RG Sharma"]
        pool = tbl[tbl["Innings"] >= 10]["Player"].tolist()
        metrics = ["Runs", "Average", "SR", "Boundary %", "50s", "100s", "HS"]
    else:
        tbl, name_col, defaults = career_bowl(), "Player", ["JJ Bumrah", "YS Chahal"]
        pool = tbl[tbl["Matches"] >= 10]["Player"].tolist()
        metrics = ["Wickets", "Economy", "Average", "SR", "Dot %", "4W+"]
    sel = st.multiselect("Players (2 to 4)", pool, default=[d for d in defaults if d in pool], max_selections=4, key="pp")
    if len(sel) < 2:
        st.info("Select at least 2 players.")
    else:
        view = tbl[tbl["Player"].isin(sel)].set_index("Player").loc[sel]
        ui.table(view.reset_index())
        ui.download(view.reset_index(), "player_comparison.csv", key="dl_pc")
        c1, c2 = st.columns(2)
        with c1:
            # radar: every metric is normalised to 0-100 using the pool (5th-95th percentile). For Economy/Average/SR (bowling) lower is better, so the scale is inverted.
            lower_better = {"Economy", "Average", "SR"} if not kind.startswith("Bat") else set()
            ref = tbl[tbl["Player"].isin(pool)]
            fig = go.Figure()
            for p in sel:
                vals = []
                for mt in metrics:
                    lo, hi = ref[mt].quantile(0.05), ref[mt].quantile(0.95)
                    v = np.clip((view.loc[p, mt] - lo) / (hi - lo + 1e-9), 0, 1)
                    vals.append(round((1 - v if mt in lower_better else v) * 100, 1))
                fig.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=metrics + metrics[:1], fill="toself", name=p))
            fig.update_layout(title="Overall profile (0-100, higher is better)", polar=dict(radialaxis=dict(range=[0, 100])))
            ui.chart(fig, "pl1")
        with c2:
            long = view.reset_index().melt("Player", metrics[:4], var_name="Metric", value_name="Value")
            ui.chart(px.bar(long, x="Metric", y="Value", color="Player", barmode="group", title="Key metrics"), "pl2")
        if kind.startswith("Bat"):
            sb = B[B["batter"].isin(sel)].groupby(["season", "batter"])["batter_runs"].sum().reset_index()
            ui.chart(px.line(sb, x="season", y="batter_runs", color="batter", markers=True, title="Runs per season"), "pl3")
        else:
            sb = B[B["bowler"].isin(sel)].groupby(["season", "bowler"])["bowler_wkt"].sum().reset_index()
            ui.chart(px.line(sb, x="season", y="bowler_wkt", color="bowler", markers=True, title="Wickets per season"), "pl3")

# ============================================================== C. SEASONS
with tabs[2]:
    default_s = [s for s in (2015, 2019, 2025) if s in SEASONS]
    sel_s = st.multiselect("Seasons (2 or more)", SEASONS, default=default_s, key="ss")
    if len(sel_s) < 2:
        st.info("Select at least 2 seasons.")
    else:
        ms = M[M["season"].isin(sel_s)]
        bs = B[B["season"].isin(sel_s)]
        ss = stats.season_summary(ms, bs)
        ui.table(ss)
        ui.download(ss, "season_comparison.csv", key="dl_sc")
        ss["Season"] = ss["Season"].astype(str)
        c1, c2 = st.columns(2)
        with c1:
            ui.chart(px.bar(ss, x="Season", y=["Runs / Match", "Avg 1st Inns"], barmode="group", title="Scoring trends"), "sc1")
        with c2:
            ui.chart(px.bar(ss, x="Season", y="Sixes / Match", text="Sixes / Match", title="Sixes per match"), "sc2")
        tp = stats.team_long(ms).groupby(["season", "team"]).agg(Played=("won", "size"), Won=("won", "sum")).reset_index()
        tp["Win %"] = (tp["Won"] * 100 / tp["Played"]).round(1)
        tp["season"] = tp["season"].astype(str)
        ui.chart(px.bar(tp, x="team", y="Win %", color="season", barmode="group", title="Team performance changes (win %)"), "sc3")
        ph = stats.phase_summary(bs.assign(season=bs["season"].astype(str)), by="season")
        ph["Phase"] = ph["Phase"].astype(str)
        ui.chart(px.bar(ph, x="Phase", y="Run Rate", color="season", barmode="group", category_orders={"Phase": PHASES},
                        title="Batting trends: run rate by phase"), "sc4")
        orange, _ = stats.season_caps(bs)
        _, purple = stats.season_caps(bs)
        c1, c2 = st.columns(2)
        c1.write("**Orange Cap**")
        c1.dataframe(orange, hide_index=True)
        c2.write("**Purple Cap**")
        c2.dataframe(purple, hide_index=True)

# =============================================================== D. VENUES
with tabs[3]:
    vs = stats.venue_summary(M)
    top3 = vs.head(3)["Venue"].tolist()
    selv = st.multiselect("Venues (2 or more)", vs["Venue"].tolist(), default=top3, key="vv")
    if len(selv) < 2:
        st.info("Select at least 2 venues.")
    else:
        v = vs[vs["Venue"].isin(selv)].copy()
        league = M["first_innings_score"].mean()
        v["Type"] = np.where(v["Avg 1st Inns"] > league + 5, "Batting-friendly",
                             np.where(v["Avg 1st Inns"] < league - 5, "Bowling-friendly", "Balanced"))
        ui.kpis([("League avg 1st innings", f"{league:.1f}"), ("Venues compared", len(v))])
        c1, c2 = st.columns(2)
        with c1:
            a = v.melt("Venue", ["Avg 1st Inns", "Avg 2nd Inns"], var_name="Innings", value_name="Avg score")
            ui.chart(px.bar(a, x="Venue", y="Avg score", color="Innings", barmode="group", title="Average scores").update_xaxes(tickangle=-30), "vn1")
        with c2:
            ui.chart(px.bar(v, x="Venue", y="Chase Win %", color="Type", text="Chase Win %", title="Chasing success").update_xaxes(tickangle=-30), "vn2")
        ui.chart(px.scatter(vs[vs["Matches"] >= 10], x="Avg 1st Inns", y="Chase Win %", size="Matches", hover_name="Venue",
                            title="All venues (min 10 matches): scoring vs chasing success")
                 .add_vline(x=league, line_dash="dot"), "vn3")
        ui.table(v)
        ui.download(v, "venue_comparison.csv", key="dl_vn")
        st.caption("Batting-friendly = avg 1st innings more than 5 runs above the league average; bowling-friendly = more than 5 below.")

# ================================================================= E. CUSTOM
with tabs[4]:
    st.write("Apply your filters, then choose the chart type and metric.")
    c1, c2, c3 = st.columns(3)
    fs = c1.multiselect("Season", SEASONS, key="cs")
    ft = c2.multiselect("Team (batting)", TEAMS, format_func=ui.team_label, key="ct")
    fv = c3.multiselect("Venue", sorted(M["venue"].unique()), key="cv")
    c1, c2, c3 = st.columns(3)
    dmin, dmax = M["match_date"].min().date(), M["match_date"].max().date()
    dr = c1.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax, key="cd")
    fph = c2.multiselect("Match phase", PHASES, key="cp")
    pl_all = sorted(set(B["batter"]) | set(B["bowler"]))
    fpl = c3.multiselect("Player (batter ya bowler)", pl_all, key="cpl")
    b = stats.filter_balls(B, fs, ft, fv, dr if len(dr) == 2 else None, fph)
    if fpl:
        b = b[b["batter"].isin(fpl) | b["bowler"].isin(fpl)]
    if b.empty:
        st.warning("No data for this combination of filters.")
    else:
        ui.kpis([("Balls", int(len(b))), ("Runs", int(b["total_runs"].sum())), ("Wickets", int(b["out_flag"].sum())),
                 ("Matches", int(b["match_id"].nunique()))])
        c1, c2, c3, c4 = st.columns(4)
        grp = c1.selectbox("Group by", list(stats.GROUPS.keys()), key="cg")
        metric = c2.selectbox("Metric", list(stats.METRICS.keys()) + ["Run Rate", "Strike Rate", "Economy"], key="cm")
        ctype = c3.selectbox("Chart", ["Bar", "Line", "Pie"], key="cc")
        topn = c4.slider("Top N", 3, 30, 12, key="cn")
        res = stats.custom_metric(b, grp, metric)
        res = res.sort_values(metric, ascending=False)
        res = res.sort_values(grp) if (grp in ("Season", "Phase") and ctype == "Line") else res.head(topn)
        if ctype == "Bar":
            fig = px.bar(res, x=grp, y=metric, title=f"{metric} by {grp}")
        elif ctype == "Line":
            fig = px.line(res, x=grp, y=metric, markers=True, title=f"{metric} by {grp}")
        else:
            fig = px.pie(res, names=grp, values=metric, title=f"{metric} by {grp}")
        ui.chart(fig, "cu1")
        ui.table(res)
        ui.download(res, "custom_result.csv", key="dl_cu")
