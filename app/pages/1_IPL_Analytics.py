"""
Page 1 - IPL ANALYTICS
6 sections: Overall | Toss Impact | Batting | Bowling | Venue & Ground | Match Phases
The sidebar filters (season range + team) apply to the whole page.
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
from src.data import PHASES, TEAM_COLOR, get_balls, get_innings, get_matches

ui.header("IPL", "Explore historical IPL data, team performance, player statistics, match trends and venue insights.", accent="Analytics", label="Page 1")

# ------------------------------------------------------------------ filters
seasons = ui.sidebar_season_range()
teams = ui.sidebar_teams()
st.sidebar.caption("These filters apply to the whole page. Every table has a CSV download.")

M_ALL, B_ALL = get_matches(), get_balls()
m = stats.filter_matches(M_ALL, seasons, teams)
if m.empty:
    st.warning("No matches found for this filter. Change the season range or the team.")
    st.stop()


@st.cache_data(show_spinner=False)
def bat_table(seasons, teams):
    return stats.batting_summary(stats.filter_balls(B_ALL, list(seasons), list(teams), side="bat"))


@st.cache_data(show_spinner=False)
def bowl_table(seasons, teams):
    return stats.bowling_summary(stats.filter_balls(B_ALL, list(seasons), list(teams), side="bowl"))


@st.cache_data(show_spinner=False)
def caps(seasons, teams):
    return stats.season_caps(stats.filter_balls(B_ALL, list(seasons), list(teams), side="bat"))[0], \
           stats.season_caps(stats.filter_balls(B_ALL, list(seasons), list(teams), side="bowl"))[1]


@st.cache_data(show_spinner=False)
def phase_tables(seasons, teams):
    b = stats.filter_balls(B_ALL, list(seasons), list(teams), side="bat")
    return stats.phase_summary(b), stats.phase_summary(b, by="team_bat")


sk, tk = tuple(seasons), tuple(teams)
tabs = st.tabs(["Overall", "Toss Impact", "Batting", "Bowling", "Venue & Ground", "Match Phases"])

# =============================================================== 1. OVERALL
with tabs[0]:
    b_f = stats.filter_balls(B_ALL, seasons, teams, side="bat")
    inn = get_innings()
    inn = inn[inn["match_id"].isin(m["match_id"])]
    if teams:
        inn = inn[inn["team"].isin(teams)]
    ts = stats.team_summary(m)
    best_team = ts.iloc[0]["Team"] if len(ts) else "-"
    players = len(set(b_f["batter"]) | set(b_f["bowler"]))
    ui.kpis([("Total Matches", int(len(m))), ("Total Seasons", int(m["season"].nunique())),
             ("Total Teams", int(len(set(m["team1_name"]) | set(m["team2_name"])))), ("Total Players", int(players))])
    ui.kpis([("Total Runs", int(b_f["total_runs"].sum())), ("Total Wickets", int(b_f["out_flag"].sum())),
             ("Highest Team Score", int(inn["runs"].max())), ("Most Successful Team", best_team)])

    ss = stats.season_summary(m, b_f)
    c1, c2 = st.columns(2)
    with c1:
        ui.chart(px.bar(ss, x="Season", y="Matches", title="Season-wise total matches", text="Matches"), "ov1")
    with c2:
        ui.chart(px.bar(ss, x="Season", y="Runs", title="Season-wise total runs"), "ov2")
    c1, c2 = st.columns(2)
    with c1:
        wins = ts.sort_values("Won", ascending=True)
        ui.chart(px.bar(wins, x="Won", y="Team", orientation="h", color="Team", color_discrete_map=TEAM_COLOR,
                        title="Team-wise wins comparison").update_layout(showlegend=False), "ov3")
    with c2:
        fig = px.line(ss, x="Season", y="Avg 1st Inns", markers=True, title="Season-wise average 1st innings score")
        ui.chart(fig, "ov4")
    c1, c2 = st.columns(2)
    top_hi = inn.sort_values("runs", ascending=False).head(10).copy()
    top_lo = inn[inn["balls"] >= 60].sort_values("runs").head(10).copy()      # at least 10 overs faced
    for d in (top_hi, top_lo):
        d["Match"] = d["team"] + " (" + d["season"].astype(str) + ")"
    with c1:
        ui.chart(px.bar(top_hi, x="runs", y="Match", orientation="h", title="Highest team scores (top 10)",
                        color="team", color_discrete_map=TEAM_COLOR).update_layout(showlegend=False, yaxis=dict(autorange="reversed")), "ov5")
    with c2:
        ui.chart(px.bar(top_lo, x="runs", y="Match", orientation="h", title="Lowest team scores (top 10, min 10 overs)",
                        color="team", color_discrete_map=TEAM_COLOR).update_layout(showlegend=False, yaxis=dict(autorange="reversed")), "ov6")
    trend = ss.melt("Season", ["Runs / Match", "Sixes / Match"], var_name="Metric", value_name="Value")
    ui.chart(px.line(trend, x="Season", y="Value", color="Metric", markers=True, title="Year-wise IPL performance trends"), "ov7")
    st.subheader("Team table")
    ui.table(ts)
    ui.download(ts, "team_summary.csv", key="dl_ts")
    ui.download(ss, "season_summary.csv", key="dl_ss")

# ================================================================ 2. TOSS
with tabs[1]:
    tz = stats.toss_summary(m)
    s = tz["summary"]
    ui.kpis([("Toss winner won match", f"{s['toss_win_match_win_pct']}%"), ("Bat first win %", f"{s['bat_first_win_pct']}%"),
             ("Chase win %", f"{s['chase_win_pct']}%")])
    d = m[m["decided"]]
    c1, c2 = st.columns(2)
    with c1:
        v = pd.DataFrame({"Result": ["Toss winner won", "Toss winner lost"],
                          "Matches": [int((d["toss_winner_won"] == 1).sum()), int((d["toss_winner_won"] == 0).sum())]})
        ui.chart(px.pie(v, names="Result", values="Matches", hole=0.5, title="Toss winner vs match winner"), "t1")
    with c2:
        v = pd.DataFrame({"Strategy": ["Batting first", "Chasing"],
                          "Win %": [s["bat_first_win_pct"], s["chase_win_pct"]]})
        ui.chart(px.bar(v, x="Strategy", y="Win %", text="Win %", title="Bat first vs chase success"), "t2")
    c1, c2 = st.columns(2)
    with c1:
        dd = d["toss_decision"].value_counts().reset_index()
        dd.columns = ["Decision", "Matches"]
        ui.chart(px.pie(dd, names="Decision", values="Matches", title="Toss decision distribution"), "t3")
    with c2:
        ui.chart(px.bar(tz["by_decision"], x="Decision", y="Win % after winning toss", text="Win % after winning toss",
                        title="Bat first vs field first: success after winning toss"), "t4")
    c1, c2 = st.columns(2)
    with c1:
        bs = tz["by_season"].melt("season", var_name="Metric", value_name="Win %")
        bs["Metric"] = bs["Metric"].map({"toss_win_pct": "Toss winner won %", "bat_first_pct": "Bat first won %"})
        ui.chart(px.line(bs, x="season", y="Win %", color="Metric", markers=True, title="Season-wise toss impact"), "t5")
    with c2:
        bt = tz["by_team"].sort_values("Win % after toss")
        ui.chart(px.bar(bt, x="Win % after toss", y="Team", orientation="h", color="Team", color_discrete_map=TEAM_COLOR,
                        title="Team-wise: win % after winning toss").update_layout(showlegend=False), "t6")
    st.caption("Only matches with a result (ties and no-results excluded). 50% means the toss has no effect.")
    ui.download(tz["by_team"], "toss_by_team.csv", key="dl_toss")

# ============================================================== 3. BATTING
with tabs[2]:
    bt = bat_table(sk, tk)
    c1, c2, c3 = st.columns(3)
    min_inn = c1.slider("Min innings (for leaderboards)", 1, 100, 20, key="bat_min")
    sel = c2.multiselect("Player filter", bt["Player"].tolist(), key="bat_players")
    topn = c3.slider("Top N", 5, 25, 10, key="bat_topn")
    view = bt[bt["Innings"] >= min_inn]
    if sel:
        view = bt[bt["Player"].isin(sel)]
    if view.empty:
        st.info("No players found for this filter.")
    else:
        ui.kpis([("Total Runs", int(view["Runs"].sum())), ("Batting Average", f"{(view['Runs'].sum() / max(view['Outs'].sum(), 1)):.2f}"),
                 ("Strike Rate", f"{(view['Runs'].sum() * 100 / max(view['Balls'].sum(), 1)):.1f}"), ("Highest Score", int(view["HS"].max()))])
        ui.kpis([("Total Fours", int(view["4s"].sum())), ("Total Sixes", int(view["6s"].sum())),
                 ("Centuries", int(view["100s"].sum())), ("Fifties", int(view["50s"].sum()))])
        top = view.head(topn)
        c1, c2 = st.columns(2)
        with c1:
            ui.chart(px.bar(top.sort_values("Runs"), x="Runs", y="Player", orientation="h", text="Runs",
                            title=f"Top {topn} run scorers"), "b1")
        with c2:
            sr = view[view["Balls"] >= 500].sort_values("SR", ascending=False).head(topn)
            ui.chart(px.bar(sr.sort_values("SR"), x="SR", y="Player", orientation="h", text="SR",
                            title="Highest strike rates (min 500 balls)"), "b2")
        c1, c2 = st.columns(2)
        with c1:
            av = view[view["Outs"] >= 10].sort_values("Average", ascending=False).head(topn)
            ui.chart(px.bar(av.sort_values("Average"), x="Average", y="Player", orientation="h", text="Average",
                            title="Best batting averages (min 10 dismissals)"), "b3")
        with c2:
            mm = view[view["Balls"] >= 300]
            ui.chart(px.scatter(mm, x="SR", y="Average", size="Runs", hover_name="Player", title="Average vs Strike rate (size = runs)"), "b4")
        c1, c2 = st.columns(2)
        with c1:
            bd = pd.DataFrame({"Runs from": ["Fours", "Sixes", "Other (1s, 2s, 3s)"],
                               "Runs": [int(view["4s"].sum() * 4), int(view["6s"].sum() * 6),
                                        int(view["Runs"].sum() - view["4s"].sum() * 4 - view["6s"].sum() * 6)]})
            ui.chart(px.pie(bd, names="Runs from", values="Runs", hole=0.45, title="Boundary distribution"), "b5")
        with c2:
            mf = view.assign(Milestones=view["100s"] * 2 + view["50s"]).sort_values("Milestones", ascending=False).head(topn)
            mf = mf.melt("Player", ["100s", "50s"], var_name="Type", value_name="Count")
            ui.chart(px.bar(mf, x="Count", y="Player", color="Type", orientation="h", title="Most centuries and fifties")
                     .update_layout(yaxis=dict(autorange="reversed")), "b6")
    orange, _ = caps(sk, tk)
    c1, c2 = st.columns(2)
    with c1:
        ui.chart(px.bar(orange, x="Season", y="Runs", hover_name="Orange Cap", text="Orange Cap", title="Season-wise Orange Cap winners")
                 .update_traces(textangle=-90), "b7")
    with c2:
        pick = sel[:5] if sel else bt.head(5)["Player"].tolist()
        rs = stats.filter_balls(B_ALL, seasons, teams, side="bat")
        rs = rs[rs["batter"].isin(pick)].groupby(["season", "batter"])["batter_runs"].sum().reset_index()
        ui.chart(px.line(rs, x="season", y="batter_runs", color="batter", markers=True,
                         title="Runs scored across seasons (selected / top 5 players)"), "b8")
    st.subheader("Orange Cap leaderboard")
    ui.table(view.head(50))
    ui.download(view, "batting_stats.csv", key="dl_bat")
    st.subheader("Most consistent batsmen")
    cons = stats.consistency_table(stats.filter_balls(B_ALL, seasons, teams, side="bat"), min_innings=min_inn)
    st.caption("Consistency = average score / standard deviation. Higher means fewer ups and downs.")
    ui.table(cons.head(15))

# ============================================================== 4. BOWLING
with tabs[3]:
    bw = bowl_table(sk, tk)
    c1, c2, c3 = st.columns(3)
    min_b = c1.slider("Min overs bowled", 1, 300, 50, key="bw_min")
    selb = c2.multiselect("Bowler filter", bw["Player"].tolist(), key="bw_players")
    topb = c3.slider("Top N", 5, 25, 10, key="bw_topn")
    vb = bw[bw["Overs"] >= min_b]
    if selb:
        vb = bw[bw["Player"].isin(selb)]
    if vb.empty:
        st.info("No bowlers found for this filter.")
    else:
        runs, wk, balls = int(vb["Runs"].sum()), int(vb["Wickets"].sum()), int((vb["Overs"] // 1 * 6 + (vb["Overs"] % 1) * 10).round().sum())
        best = vb.sort_values(["Wickets"], ascending=False).iloc[0]
        ui.kpis([("Total Wickets", wk), ("Economy Rate", f"{runs * 6 / max(balls, 1):.2f}"),
                 ("Bowling Average", f"{runs / max(wk, 1):.2f}"), ("Bowling SR", f"{balls / max(wk, 1):.1f}")])
        bf = vb.assign(w=vb["Best"].str.split("/").str[0].astype(int), r=vb["Best"].str.split("/").str[1].astype(int)) \
            .sort_values(["w", "r"], ascending=[False, True]).iloc[0]
        ui.kpis([("Best Figures", f"{bf['Best']} ({bf['Player']})"), ("Most Dot Balls", f"{int(vb['Dots'].max()):,}"),
                 ("Avg Dot %", f"{vb['Dot %'].mean():.1f}%"), ("4W+ hauls", int(vb["4W+"].sum()))])
        c1, c2 = st.columns(2)
        with c1:
            ui.chart(px.bar(vb.head(topb).sort_values("Wickets"), x="Wickets", y="Player", orientation="h", text="Wickets",
                            title=f"Top {topb} wicket takers"), "w1")
        with c2:
            ui.chart(px.scatter(vb, x="Wickets", y="Economy", size="Overs", hover_name="Player",
                                title="Economy vs Wickets (size = overs bowled)"), "w2")
        c1, c2 = st.columns(2)
        with c1:
            av = vb[vb["Wickets"] >= 20].sort_values("Average").head(topb)
            ui.chart(px.bar(av.sort_values("Average", ascending=False), x="Average", y="Player", orientation="h", text="Average",
                            title="Best bowling averages (min 20 wickets)"), "w3")
        with c2:
            dt = vb.sort_values("Dot %", ascending=False).head(topb)
            ui.chart(px.bar(dt.sort_values("Dot %"), x="Dot %", y="Player", orientation="h", text="Dot %",
                            title="Dot ball percentage"), "w4")
    _, purple = caps(sk, tk)
    c1, c2 = st.columns(2)
    with c1:
        ui.chart(px.bar(purple, x="Season", y="Wickets", text="Purple Cap", title="Season-wise Purple Cap winners")
                 .update_traces(textangle=-90), "w5")
    with c2:
        tb = stats.filter_balls(B_ALL, seasons, teams, side="bowl").groupby("team_bowl").agg(
            Wickets=("bowler_wkt", "sum"), Runs=("bowler_runs", "sum"), Balls=("legal", "sum")).reset_index()
        tb["Economy"] = (tb["Runs"] * 6 / tb["Balls"]).round(2)
        ui.chart(px.scatter(tb, x="Economy", y="Wickets", color="team_bowl", color_discrete_map=TEAM_COLOR, text="team_bowl",
                            title="Team-wise bowling performance").update_traces(textposition="top center", marker_size=14)
                 .update_layout(showlegend=False), "w6")
    st.subheader("Purple Cap leaderboard")
    ui.table(vb.head(50))
    ui.download(vb, "bowling_stats.csv", key="dl_bowl")
    st.subheader("Most dot balls")
    ui.table(bw.sort_values("Dots", ascending=False).head(10)[["Player", "Matches", "Overs", "Dots", "Dot %", "Economy"]])

# ================================================================ 5. VENUES
with tabs[4]:
    vm = m
    vs = stats.venue_summary(vm)
    c1, c2 = st.columns(2)
    min_m = c1.slider("Min matches at venue", 1, 60, 10, key="v_min")
    selv = c2.multiselect("Venue filter", vs["Venue"].tolist(), key="v_sel")
    vv = vs[vs["Matches"] >= min_m]
    if selv:
        vv = vs[vs["Venue"].isin(selv)]
    if vv.empty:
        st.info("No venues found for this filter.")
    else:
        ui.kpis([("Venues", int(len(vv))), ("Matches", int(vv["Matches"].sum())),
                 ("Highest score", int(vv["Highest"].max())), ("Avg 1st innings", f"{np.average(vv['Avg 1st Inns'].fillna(0), weights=vv['Matches']):.1f}")])
        c1, c2 = st.columns(2)
        with c1:
            a = vv.sort_values("Matches", ascending=False).head(15).melt("Venue", ["Avg 1st Inns", "Avg 2nd Inns"], var_name="Innings", value_name="Avg score")
            ui.chart(px.bar(a, x="Avg score", y="Venue", color="Innings", barmode="group", orientation="h",
                            title="Venue-wise average scores").update_layout(yaxis=dict(autorange="reversed")), "v1")
        with c2:
            ui.chart(px.bar(vv.sort_values("Matches", ascending=False).head(15), x="Matches", y="Venue", orientation="h",
                            title="Venue-wise match distribution").update_layout(yaxis=dict(autorange="reversed")), "v2")
        c1, c2 = st.columns(2)
        with c1:
            bc = vv.sort_values("Matches", ascending=False).head(12).melt("Venue", ["Bat First Win %", "Chase Win %"], var_name="Strategy", value_name="Win %")
            ui.chart(px.bar(bc, x="Venue", y="Win %", color="Strategy", barmode="stack", title="Batting first vs chasing").update_xaxes(tickangle=-40), "v3")
        with c2:
            ts_ = vv.sort_values("Avg 1st Inns", ascending=False).head(10)
            ui.chart(px.bar(ts_.sort_values("Avg 1st Inns"), x="Avg 1st Inns", y="Venue", orientation="h", text="Avg 1st Inns",
                            title="Top scoring venues (avg 1st innings)"), "v4")
        pick_v = st.selectbox("Team performance at venue", vv["Venue"].tolist(), key="v_pick")
        mv = vm[vm["venue"] == pick_v]
        tv = stats.team_summary(mv)
        ui.chart(px.bar(tv, x="Team", y="Won", color="Team", color_discrete_map=TEAM_COLOR, text="Win %",
                        title=f"Team wins at {pick_v} (label = win %)").update_layout(showlegend=False), "v5")
        ui.table(vv)
        ui.download(vv, "venue_stats.csv", key="dl_venue")

# ================================================================= 6. PHASES
with tabs[5]:
    st.caption("Powerplay = overs 1-6, Middle = overs 7-15, Death = overs 16-20 (super overs are excluded).")
    ph, ph_team = phase_tables(sk, tk)
    ui.kpis([(f"{r['Phase']} avg runs", f"{r['Avg_Runs']} (RR {r['Run Rate']})") for _, r in ph.iterrows()])
    c1, c2, c3 = st.columns(3)
    with c1:
        ui.chart(px.bar(ph, x="Phase", y="Avg_Runs", text="Avg_Runs", title="Phase-wise average runs per innings"), "p1")
    with c2:
        ui.chart(px.bar(ph, x="Phase", y="Run Rate", text="Run Rate", title="Phase-wise run rate"), "p2")
    with c3:
        ui.chart(px.bar(ph, x="Phase", y="Avg_Wickets", text="Avg_Wickets", title="Phase-wise wickets per innings"), "p3")
    metric = st.radio("Team-wise phase metric", ["Run Rate", "Avg_Runs", "Avg_Wickets", "Dot %"], horizontal=True, key="p_metric")
    pt = ph_team.copy()
    pt["Phase"] = pt["Phase"].astype(str)
    ui.chart(px.bar(pt, x="team_bat", y=metric, color="Phase", barmode="group", title=f"Team-wise phase performance ({metric})",
                    category_orders={"Phase": PHASES}), "p4")
    bsel = stats.filter_balls(B_ALL, seasons, teams)
    c1, c2 = st.columns(2)
    with c1:
        batters = bat_table(sk, tk)["Player"].head(150).tolist()
        pb = st.selectbox("Batsman across phases", batters, key="p_bat")
        bp = stats.batter_phase(bsel, pb)
        ui.chart(px.bar(bp, x="Phase", y="SR", text="SR", hover_data=["Runs", "Balls"], title=f"{pb}: strike rate by phase"), "p5")
    with c2:
        bowlers = bowl_table(sk, tk)["Player"].head(150).tolist()
        pw = st.selectbox("Bowler across phases", bowlers, key="p_bowl")
        bwp = stats.bowler_phase(stats.filter_balls(B_ALL, seasons, teams, side="bowl"), pw)
        ui.chart(px.bar(bwp, x="Phase", y="Economy", text="Economy", hover_data=["Wickets", "Balls"], title=f"{pw}: economy by phase"), "p6")
    ui.table(ph_team.assign(Phase=ph_team["Phase"].astype(str)))
    ui.download(ph_team.assign(Phase=ph_team["Phase"].astype(str)), "phase_stats.csv", key="dl_phase")
