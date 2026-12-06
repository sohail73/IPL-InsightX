"""
app/utils/ui.py  -  Shared Streamlit helpers (every page imports from here)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd            # noqa: E402
import plotly.express as px    # noqa: E402
import streamlit as st         # noqa: E402

from app.utils import theme  # noqa: E402  (the Plotly template is registered here)
from src.data import TEAM_COLOR, TEAM_FULL, get_matches, seasons_list  # noqa: E402


def header(title: str, subtitle: str, accent: str | None = None, label: str | None = "LIVE DATA"):
    """Page title block: pill label + large heading (accent word in a purple badge) + subtitle."""
    theme.apply()      # safe to call twice; makes a page look right even if it is opened without Home.py
    theme.html(theme.title_html(title, accent, subtitle, label))


def chart(fig, key=None):
    """Render a Plotly chart (works across Streamlit versions). theme=None keeps our own Plotly template."""
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10), legend_title_text="")
    try:
        st.plotly_chart(fig, width="stretch", key=key, theme=None)
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, key=key, theme=None)


def table(df: pd.DataFrame, height=None, **kw):
    if height is not None:
        kw["height"] = height
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)


def download(df: pd.DataFrame, filename: str, label="Download CSV", key=None):
    st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=filename,
                       mime="text/csv", key=key or f"dl_{filename}")


def kpis(items: list[tuple]):
    """items = [(label, value), ...] -> one row of cards."""
    cols = st.columns(len(items))
    for col, (label, value) in zip(cols, items):
        with col.container(border=True):
            st.metric(label, f"{value:,}" if isinstance(value, (int,)) else value)


def team_label(short: str) -> str:
    return f"{short} - {TEAM_FULL.get(short, short)}"


def all_teams() -> list[str]:
    m = get_matches()
    return sorted(set(m["team1_name"]) | set(m["team2_name"]))


def sidebar_season_range(default_all=True):
    s = seasons_list()
    lo, hi = st.sidebar.select_slider("Season range", options=s, value=(s[0], s[-1]))
    if hi == s[-1]:
        st.sidebar.caption(f"Note: {s[-1]} season is incomplete (data until 1 May 2026).")
    return [x for x in s if lo <= x <= hi]


def sidebar_teams(label="Team (empty = all)"):
    return st.sidebar.multiselect(label, all_teams(), format_func=team_label)


def bar(df, x, y, color=None, title="", orientation="v", **kw):
    fig = px.bar(df, x=x, y=y, color=color, title=title, orientation=orientation, **kw)
    return fig


def team_color_map():
    return TEAM_COLOR
