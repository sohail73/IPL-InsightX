"""
app/Home.py  -  App entry point
Run from the project root:   streamlit run app/Home.py

* st.navigation builds the top bar (page names and icons are defined here)
* The Home page follows the CampusX One landing page: pill label, large heading with a purple badge,
  subtitle, two call-to-action buttons, a stats row and feature cards.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="IPL InsightX", page_icon=":material/sports_cricket:", layout="wide")

from app.utils import theme                    # noqa: E402
from api.spec import ENDPOINT_COUNT            # noqa: E402
from src.data import get_balls, get_matches    # noqa: E402

theme.apply()
try:
    st.logo(str(ROOT / "app" / "assets" / "logo.svg"), icon_image=str(ROOT / "app" / "assets" / "icon.svg"), size="large")
except Exception:       # st.logo is not available in older Streamlit versions
    pass


def box(key, **kw):
    """Keyed container (so CSS can target it). Falls back to a plain container on older Streamlit."""
    try:
        return st.container(key=key, **kw)
    except TypeError:
        return st.container(**kw)


def home():
    m, b = get_matches(), get_balls()

    # ------------------------------------------------------------------ hero
    theme.html(theme.title_html("IPL", "InsightX", "All of IPL analytics in 1 platform.",
                                label="DATA 2008 - 2026", hero=True))
    c1, c2, _ = st.columns([0.22, 0.24, 0.54])
    with c1, box("cta1"):
        st.page_link(pages[0], label="Open Analytics  →")
    with c2, box("cta2"):
        st.page_link(pages[1], label="Try Live Prediction")

    # ------------------------------------------------------------ stats row
    theme.html(theme.stats([
        (f"{len(m):,}", "Matches"), (f"{m['season'].nunique()}", "Seasons"), (f"{len(b) / 1000:,.0f}K", "Deliveries"),
        (f"{len(set(b['batter']) | set(b['bowler'])):,}", "Players"), (f"{m['venue'].nunique()}", "Venues"),
        (f"{ENDPOINT_COUNT}", "API endpoints")]))

    # ----------------------------------------------------- platform sections
    st.markdown("## Everything in one platform")
    st.caption("Four pages built on one clean data layer.")
    cards = [
        ("Analytics", "IPL Analytics",
         "Overall, toss, batting, bowling, venue and match-phase analytics with season and team filters, KPI cards and CSV downloads.",
         ["Orange Cap", "Purple Cap", "Powerplay / Death", "Toss impact"], 0, "Open Analytics"),
        ("Machine learning", "Prediction Zone",
         "Live win probability during a chase, ball-by-ball replay of past matches and a complete model report.",
         ["Logistic Regression", "XGBoost", "ROC / Calibration", "Time-based split"], 1, "Open Prediction Zone"),
        ("Explore", "Custom Explorer",
         "Compare teams, players, seasons and venues, or build your own charts with custom filters and export them.",
         ["Head-to-head", "Radar compare", "Custom builder"], 2, "Open Custom Explorer"),
        ("For developers", "Developer API",
         "API documentation, an interactive tester, API key management, a usage dashboard and an integration guide.",
         ["REST + JSON", "API keys", "Rate limits"], 3, "Open Developer API"),
    ]
    for row in (cards[:2], cards[2:]):
        cols = st.columns(2, gap="medium")
        for col, (tag, name, desc, tags, idx, label) in zip(cols, row):
            with col, st.container(border=True):
                theme.html(f'<span class="cx-tag">{tag}</span>')
                st.subheader(name)
                st.write(desc)
                theme.html(theme.chips(tags))
                st.page_link(pages[idx], label=label + "  →")

    theme.html('<div class="cx-note">IPL InsightX | Python, Pandas, Scikit-learn, Plotly, Streamlit, FastAPI</div>')


pages = [
    st.Page("pages/1_IPL_Analytics.py", title="IPL Analytics", icon=":material/bar_chart:"),
    st.Page("pages/2_Prediction_Zone.py", title="Prediction Zone", icon=":material/online_prediction:"),
    st.Page("pages/3_Custom_Explorer.py", title="Custom Explorer", icon=":material/explore:"),
    st.Page("pages/4_Developer_API.py", title="Developer API", icon=":material/api:"),
]
all_pages = [st.Page(home, title="Home", icon=":material/home:", default=True)] + pages
try:
    nav = st.navigation(all_pages, position="top")
except TypeError:           # older Streamlit has no top navigation -> falls back to the sidebar
    nav = st.navigation(all_pages)
nav.run()
