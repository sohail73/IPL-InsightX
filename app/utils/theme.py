"""
app/utils/theme.py  -  DESIGN SYSTEM (CampusX One style)
=========================================================
Colors are sampled from the reference screenshot:
  heading #0F0F14 | subtitle #374151 | accent purple #6C5CE7 | pill bg #F3F2FD / text #4338CA
  button blue #317AE7 | tick green #059988 on #E6F4F0
Fonts: Inter (all text) + JetBrains Mono (small labels and code)

This file contains:
  * CSS that restyles Streamlit widgets (fonts, buttons, pill-style tabs, cards)  -> apply()
  * The default Plotly template (look of every chart)                              -> registered on import
  * Small HTML components (pill label, page title, stats row, chips)              -> pill(), title_html(), stats(), chips()
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

INK = "#0F0F14"
SLATE = "#374151"
MUTED = "#6B7280"
PURPLE = "#6C5CE7"
PURPLE_SOFT = "#F3F2FD"
INDIGO = "#4338CA"
BLUE = "#317AE7"
GREEN = "#059988"
GREEN_SOFT = "#E6F4F0"
RED = "#E62229"
AMBER = "#F59E0B"
LINE = "#E5E7EB"
COLORWAY = [PURPLE, BLUE, RED, GREEN, AMBER, "#A79DF1", INK, "#8F8F91"]

# ----------------------------------------------------------------------------
# Plotly template (default look of all charts)
# ----------------------------------------------------------------------------
_axis = dict(automargin=True, gridcolor="#EEF0F4", linecolor=LINE, zeroline=False, ticks="outside", tickcolor=LINE,
             title=dict(font=dict(size=12, color=MUTED)))
_tmpl = go.layout.Template(layout=dict(
    font=dict(family="Inter, Segoe UI, Arial, sans-serif", color=SLATE, size=13),
    colorway=COLORWAY, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
    title=dict(font=dict(size=16, color=INK, family="Inter, Segoe UI, Arial, sans-serif"), x=0.01, xanchor="left"),
    xaxis=_axis, yaxis=_axis,
    legend=dict(bgcolor="rgba(255,255,255,0)", font=dict(size=12)),
    hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=LINE, font=dict(color=INK)),
    colorscale=dict(sequential=[[0, "#F3F2FD"], [0.5, "#A79DF1"], [1, PURPLE]]),
))
pio.templates["campusx"] = _tmpl
pio.templates.default = "campusx"

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

/* ---------- global font: Inter everywhere (icons and code are excluded) ---------- */
html, body, .stApp, [data-testid="stAppViewContainer"], button, input, textarea, select {
  font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
}
.stApp :is(p, span, div, label, a, li, button, input, textarea, select, h1, h2, h3, h4, h5, h6, td, th, small, summary):not([data-testid="stIconMaterial"]):not([class*="material"]) {
  font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
}
.stApp { background: #FFFFFF; color: __INK__; }
.block-container { padding-top: 3.6rem; padding-bottom: 4rem; max-width: 1240px; }

/* ---------- top bar and sidebar ---------- */
header[data-testid="stHeader"] { background: rgba(255,255,255,0.92); backdrop-filter: blur(6px); border-bottom: 1px solid #EEF0F4; }
section[data-testid="stSidebar"] { background: #FAFAFF; border-right: 1px solid #EEF0F4; }

/* ---------- headings ---------- */
h1, h2, h3, h4 { color: __INK__; letter-spacing: -0.02em; font-weight: 800; }
h2 { font-size: 1.7rem; } h3 { font-size: 1.25rem; font-weight: 700; }
[data-testid="stCaptionContainer"], .stCaption { color: __MUTED__; }

/* ---------- pill label ---------- */
.cx-pill { display: inline-flex; align-items: center; gap: 10px; background: __SOFT__; border: 1px solid #E4E1FB;
  color: __INDIGO__; border-radius: 999px; padding: 9px 20px; font-size: 0.82rem; font-weight: 500;
  letter-spacing: 0.18em; text-transform: uppercase; }
.cx-dot { width: 9px; height: 9px; border-radius: 50%; background: #5ED394; box-shadow: 0 0 0 4px rgba(94,211,148,0.25); }
.cx-pill.off .cx-dot { background: #F87171; box-shadow: 0 0 0 4px rgba(248,113,113,0.22); }

/* ---------- page title and hero title ---------- */
.cx-head h1 { font-size: 3rem; line-height: 1.08; margin: 18px 0 8px 0; font-weight: 800; }
.cx-head.hero h1 { font-size: 4.6rem; line-height: 1.02; margin: 22px 0 14px 0; }
.cx-badge { display: inline-block; background: __PURPLE__; color: #fff; border-radius: 16px; padding: 0 20px 6px 20px; margin-left: 10px; }
.cx-sub { color: __SLATE__; font-size: 1.15rem; line-height: 1.5; max-width: 760px; margin: 0 0 6px 0; }
.cx-head.hero .cx-sub { font-size: 2.3rem; font-weight: 500; line-height: 1.25; max-width: 760px; margin-bottom: 28px; letter-spacing: -0.01em; }
.cx-note { font-size: 0.82rem; color: __MUTED__; margin-top: 18px; }

/* ---------- stats row, chips, tags ---------- */
.cx-stats { display: grid; grid-template-columns: repeat(6, 1fr); gap: 14px; margin: 38px 0 12px 0; }
.cx-stat { border: 1px solid __LINE__; border-radius: 18px; padding: 20px 14px; text-align: center; background: #fff; }
.cx-stat b { display: block; font-size: 1.9rem; font-weight: 800; color: __PURPLE__; letter-spacing: -0.02em; }
.cx-stat span { font-size: 0.75rem; color: __MUTED__; text-transform: uppercase; letter-spacing: 0.08em; }
.cx-chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 16px 0; }
.cx-chip { background: __SOFT__; color: __INDIGO__; border-radius: 999px; padding: 4px 12px; font-size: 0.78rem; font-weight: 600; }
.cx-tag { display: inline-block; font-size: 0.72rem; letter-spacing: 0.12em; text-transform: uppercase; font-weight: 500;
  color: __INDIGO__; background: __SOFT__; border-radius: 999px; padding: 3px 10px; }
.cx-tag.hot { background: __PURPLE__; color: #fff; }
.cx-price { font-size: 2.4rem; font-weight: 800; letter-spacing: -0.03em; color: __INK__; }
.cx-checks { display: grid; grid-template-columns: 1fr; gap: 14px; margin: 6px 0 18px 0; }
.cx-check { display: flex; align-items: center; gap: 12px; font-size: 0.95rem; color: #3F3F46; }
.cx-tick { flex: 0 0 32px; height: 32px; border-radius: 50%; background: __GSOFT__; display: grid; place-items: center; }
.cx-tick svg { width: 15px; height: 15px; }

/* monospace labels (higher specificity, so they win over the global Inter rule) */
.stApp .cx-pill, .stApp .cx-pill *, .stApp .cx-note, .stApp .cx-stat span, .stApp .cx-tag,
.stApp [data-testid="stMetricLabel"] p, .stApp code, .stApp pre, .stApp pre * { font-family: 'JetBrains Mono', monospace; }

/* ---------- cards ---------- */
[data-testid="stVerticalBlockBorderWrapper"] { border-color: __LINE__ !important; }
[data-testid="stMetric"] { padding: 2px 4px; }
[data-testid="stMetricLabel"] p { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.07em; color: __MUTED__; }
[data-testid="stMetricValue"] { font-weight: 800; letter-spacing: -0.02em; color: __INK__; }

/* ---------- buttons: pill style ---------- */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button, a[data-testid="stPageLink-NavLink"] {
  border-radius: 999px; font-weight: 600; padding: 0.5rem 1.4rem; border: 1px solid #D5D8E0; background: #fff; color: __INK__; }
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover { border-color: __PURPLE__; color: __PURPLE__; }
button[data-testid="stBaseButton-primary"], button[kind="primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: __BLUE__ !important; border-color: __BLUE__ !important; color: #fff !important; }
button[data-testid="stBaseButton-primary"]:hover, button[kind="primary"]:hover { background: #2767C4 !important; color: #fff !important; }
.st-key-cta1 a, .st-key-cta2 a { justify-content: center; padding: 0.8rem 1.8rem; font-size: 1.05rem; }
.st-key-cta1 a { background: __BLUE__ !important; color: #fff !important; border-color: __BLUE__ !important; }
.st-key-cta1 a * { color: #fff !important; }
.st-key-cta1 a:hover { background: #2767C4 !important; }

/* ---------- tabs shown as pill buttons (works for new react-aria DOM and older baseweb DOM) ---------- */
[role="tablist"] { gap: 10px; flex-wrap: wrap; border-bottom: none !important; box-shadow: none !important; padding: 2px 0 14px 0; }
[data-testid="stTabs"] > div:first-child, [data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] [role="tablist"]::before { border-bottom: none !important; box-shadow: none !important; background: transparent !important; }
[role="tab"] { border: 1px solid __LINE__; border-radius: 999px; padding: 8px 20px; height: auto; background: #fff; cursor: pointer; }
[role="tab"], [role="tab"] * { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }
[role="tab"] p { color: __SLATE__; font-weight: 600; font-size: 0.95rem; margin: 0; }
[role="tab"]:hover { border-color: __PURPLE__; }
[role="tab"]:hover p { color: __PURPLE__; }
[role="tab"][aria-selected="true"] { background: __PURPLE__; border-color: __PURPLE__; }
[role="tab"][aria-selected="true"] p { color: #fff; }
[role="tab"][aria-selected="true"]:hover p { color: #fff; }
.react-aria-SelectionIndicator, div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none !important; }

/* ---------- misc widgets ---------- */
[data-testid="stExpander"] { border-radius: 14px; border-color: __LINE__; }
div[data-testid="stAlert"] { border-radius: 14px; }
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="base-input"] { border-radius: 12px; }
hr { border-color: #EEF0F4; }

@media (max-width: 900px) {
  .cx-head.hero h1 { font-size: 3rem; } .cx-head.hero .cx-sub { font-size: 1.5rem; }
  .cx-stats { grid-template-columns: repeat(2, 1fr); }
}
"""


def apply():
    """Inject the CSS. Called from Home.py (the entry file runs before every page)."""
    css = (CSS.replace("__INK__", INK).replace("__SLATE__", SLATE).replace("__MUTED__", MUTED)
              .replace("__PURPLE__", PURPLE).replace("__SOFT__", PURPLE_SOFT).replace("__INDIGO__", INDIGO)
              .replace("__BLUE__", BLUE).replace("__GSOFT__", GREEN_SOFT).replace("__LINE__", LINE))
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# HTML components
# ----------------------------------------------------------------------------
_TICK = (f'<svg viewBox="0 0 24 24" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round" '
         f'stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')


def pill(text: str, live: bool = True) -> str:
    return f'<span class="cx-pill{"" if live else " off"}"><span class="cx-dot"></span>{text}</span>'


def title_html(title: str, accent: str | None = None, sub: str = "", label: str | None = None, hero: bool = False) -> str:
    badge = f'<span class="cx-badge">{accent}</span>' if accent else ""
    lab = pill(label) if label else ""
    return (f'<div class="cx-head{" hero" if hero else ""}">{lab}<h1>{title}{badge}</h1>'
            f'<p class="cx-sub">{sub}</p></div>')


def checks(items: list[str], single: bool = True) -> str:
    return '<div class="cx-checks">' + "".join(
        f'<div class="cx-check"><span class="cx-tick">{_TICK}</span><span>{t}</span></div>' for t in items) + "</div>"


def stats(items: list[tuple[str, str]]) -> str:
    return '<div class="cx-stats">' + "".join(f'<div class="cx-stat"><b>{v}</b><span>{l}</span></div>' for v, l in items) + "</div>"


def chips(items: list[str]) -> str:
    return '<div class="cx-chips">' + "".join(f'<span class="cx-chip">{c}</span>' for c in items) + "</div>"


def html(block: str):
    st.markdown(block, unsafe_allow_html=True)
