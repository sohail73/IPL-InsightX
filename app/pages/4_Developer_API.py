"""
Page 4 - DEVELOPER API PORTAL  (IPL InsightX - Developer Portal)
This page is only the FRONTEND. The real API runs separately:   uvicorn api.main:app --reload --port 8000
Tabs: Overview | Documentation | API Tester | API Key | Integration Guide | Usage | Plans
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from api.spec import CATEGORIES, COMMON_ERRORS, ENDPOINT_COUNT, ENDPOINTS, curl_example, sample_response
from app.utils import theme, ui
from src.data import get_matches

ui.header("IPL InsightX", "Explore, test and integrate IPL data and machine learning APIs into your own applications.", accent="Developer API", label="Page 4")

def default_api_url() -> str:
    """API address: env var IPL_API_URL, then Streamlit secrets, then local development."""
    url = os.environ.get("IPL_API_URL", "")
    if not url:
        try:
            url = st.secrets.get("IPL_API_URL", "")
        except Exception:           # no secrets file
            url = ""
    return (url or "http://localhost:8000").rstrip("/")


API_URL = st.sidebar.text_input("API base URL", default_api_url()).rstrip("/")
IS_LOCAL = "localhost" in API_URL or "127.0.0.1" in API_URL
st.sidebar.caption("Local: `uvicorn api.main:app --reload --port 8000`")
ss = st.session_state


def call(method, path, headers=None, json_body=None, params=None, timeout=60):
    """Returns (ok, status, data, ms). ok=False on a network error."""
    t = time.time()
    try:
        r = requests.request(method, API_URL + path, headers=headers, json=json_body, params=params, timeout=timeout)
        try:
            data = r.json()
        except ValueError:
            data = {"raw": r.text[:500]}
        return True, r.status_code, data, round((time.time() - t) * 1000)
    except requests.RequestException as exc:
        return False, 0, {"error": f"Could not connect to the API: {exc.__class__.__name__}"}, 0


def err_text(data, default="Request failed"):
    """Extract the error message from an API response (handles dict or string)."""
    e = data.get("error", default) if isinstance(data, dict) else default
    return e.get("message", default) if isinstance(e, dict) else str(e)


@st.cache_data(ttl=10, show_spinner=False)
def api_status(url):
    ok, code, data, _ = call("GET", "/status", timeout=8)
    return data if ok and code == 200 else None


status = api_status(API_URL)
auth_headers = {"Authorization": f"Bearer {ss['token']}"} if ss.get("token") else None

tabs = st.tabs(["Overview", "Documentation", "API Tester", "API Key", "Integration Guide", "Usage", "Plans"])

# ============================================================== OVERVIEW
with tabs[0]:
    theme.html(theme.pill("API operational" if status else "API offline", live=bool(status)))
    m = get_matches()
    ui.kpis([("Total API Endpoints", ENDPOINT_COUNT), ("Available Seasons", int(m["season"].nunique())),
             ("Total Matches (dataset)", int(len(m))),
             ("API Status", "Operational" if status else "Offline")])
    ui.kpis([("API Version", status["version"] if status else "1.0.0"),
             ("Total API Requests", f"{status['total_requests']:,}" if status else "-"),
             ("Services", len(CATEGORIES)), ("ML Model", "Loaded" if status and status.get("model_loaded") else "Not loaded")])
    if not status:
        if IS_LOCAL:
            st.error(f"The API is not running at `{API_URL}`. Start it in a terminal with:  `uvicorn api.main:app --reload --port 8000`")
        else:
            st.warning(f"The API at `{API_URL}` did not answer. Free hosting puts a service to sleep when it is idle; "
                       "waking it up can take about a minute.")
            if st.button("Wake up the API", type="primary"):
                with st.spinner("Waking up the API..."):
                    call("GET", "/health", timeout=100)
                api_status.clear()
                st.rerun()
    elif status.get("database") == "sqlite" and not IS_LOCAL:
        st.info("This API uses a temporary SQLite file, so accounts and keys are lost when the server restarts. "
                "Set DATABASE_URL to a PostgreSQL database to keep them.")
    st.subheader("Available services")
    svc = pd.DataFrame([{"Service": c, "Endpoints": sum(1 for e in ENDPOINTS if e["category"] == c)} for c in CATEGORIES])
    ui.table(svc)
    st.markdown("**Quick start:** 1) Register in the *API Key* tab  2) Generate a key  3) Try it in the *API Tester*  "
                "4) Copy the code from the *Integration Guide* into your project.")

# ========================================================= DOCUMENTATION
with tabs[1]:
    st.write(f"**{ENDPOINT_COUNT} endpoints.** All `/api/*` endpoints require the header `X-API-Key: <your key>`.")
    cat = st.selectbox("Category", ["All"] + CATEGORIES, key="doc_cat")
    for i, ep in enumerate(ENDPOINTS):
        if cat != "All" and ep["category"] != cat:
            continue
        with st.expander(f"`{ep['method']}`  {ep['path']}  -  {ep['summary']}"):
            st.caption(ep["category"])
            if ep["params"]:
                pdf = pd.DataFrame([{"Parameter": p["name"], "In": p["in"], "Type": p["type"],
                                     "Required": "Yes" if p["required"] else "No", "Description": p["description"],
                                     "Example": str(p["example"])} for p in ep["params"]])
                ui.table(pdf)
            else:
                st.write("No parameters.")
            st.write("**Example request**")
            st.code(curl_example(ep, base=API_URL), language="bash")
            st.write("**Example JSON response** (generated from real data, long lists are shortened)")
            st.json(sample_response(ep), expanded=False)
            errs = {**ep["errors"], **COMMON_ERRORS}
            st.write("**Possible error responses**")
            ui.table(pd.DataFrame([{"Status": k, "Meaning": v} for k, v in sorted(errs.items())]))
            st.code('{"error": {"status": 404, "message": "Player \'X\' not found."}}', language="json")

# ============================================================ API TESTER
with tabs[2]:
    st.write("Try any endpoint without writing code.")
    c1, c2 = st.columns([1, 2])
    tcat = c1.selectbox("Category", CATEGORIES, key="t_cat")
    eps = [e for e in ENDPOINTS if e["category"] == tcat]
    ep = c2.selectbox("Endpoint", eps, format_func=lambda e: f"{e['method']} {e['path']}", key="t_ep")
    key_in = st.text_input("API Key", value=ss.get("last_api_key", ""), type="password", key="t_key",
                           help="Generate a key in the API Key tab. The key stays only in your browser session.")
    vals = {}
    cols = st.columns(3)
    for i, p in enumerate(ep["params"]):
        label = f"{p['name']} ({p['in']}{', required' if p['required'] else ''})"
        default = "" if not p["required"] else ("" if p["example"] is None else str(p["example"]))
        vals[p["name"]] = cols[i % 3].text_input(label, value=default, placeholder=str(p["example"]),
                                                 help=p["description"], key=f"tp_{ep['method']}_{ep['path']}_{p['name']}")
    if st.button("Send Request", type="primary", key="t_send"):
        path, query, body = ep["path"], {}, {}
        for p in ep["params"]:
            v = vals[p["name"]].strip()
            if p["in"] == "path":
                path = path.replace("{" + p["name"] + "}", requests.utils.quote(v, safe=""))
            elif v:
                cast = int(v) if p["type"] == "integer" and v.lstrip("-").isdigit() else v
                (query if p["in"] == "query" else body)[p["name"]] = cast
        headers = {"X-API-Key": key_in} if key_in else {}
        ok, code, data, ms = call(ep["method"], path, headers=headers, json_body=body or None, params=query or None)
        if not ok:
            st.error(err_text(data))
        else:
            (st.success if code < 300 else st.error)(f"HTTP {code}   |   {ms} ms")
            st.json(data, expanded=2)
            shown = curl_example({**ep, "params": [{**p, "example": vals[p["name"]] or p["example"]} for p in ep["params"]]},
                                 base=API_URL, key=key_in or "YOUR_API_KEY")
            st.write("Same request cURL me:")
            st.code(shown, language="bash")

# ============================================================== API KEY
with tabs[3]:
    st.write("Developer registration and login, API key generation, regeneration and revocation.")
    if not ss.get("token"):
        lt, rt = st.tabs(["Login", "Register"])
        with lt, st.form("login_form"):
            em = st.text_input("Email")
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Login"):
                ok, code, data, _ = call("POST", "/auth/login", json_body={"email": em, "password": pw})
                if ok and code == 200:
                    ss["token"], ss["email"] = data["token"], data["email"]
                    st.rerun()
                else:
                    st.error(err_text(data, "Login fail"))
        with rt, st.form("reg_form"):
            nm = st.text_input("Name")
            em2 = st.text_input("Email", key="reg_email")
            pw2 = st.text_input("Password (min 8 characters)", type="password", key="reg_pw")
            if st.form_submit_button("Create account"):
                ok, code, data, _ = call("POST", "/auth/register", json_body={"email": em2, "password": pw2, "name": nm})
                if ok and code == 201:
                    ss["token"], ss["email"] = data["token"], data["email"]
                    st.rerun()
                else:
                    st.error(err_text(data, "Register fail"))
    else:
        c1, c2 = st.columns([4, 1])
        c1.success(f"Logged in: {ss.get('email')}")
        if c2.button("Logout"):
            for k in ("token", "email", "last_api_key"):
                ss.pop(k, None)
            st.rerun()
        ok, code, info, _ = call("GET", "/account/key", headers=auth_headers)
        if not ok or code != 200:
            st.error("Your session has expired. Please log in again.")
            ss.pop("token", None)
        else:
            if ss.get("last_api_key"):
                st.warning("This key is shown only now. Copy it and store it somewhere safe (use the copy icon at the top right of the code box).")
                st.code(ss["last_api_key"], language="text")
                if st.button("I copied it, hide key"):
                    ss.pop("last_api_key")
                    st.rerun()
            if info["has_key"]:
                st.write(f"**Active key:** `{info['prefix']}`  |  created {info['created_at']} UTC  |  plan {info['plan']}")
                c1, c2 = st.columns(2)
                if c1.button("Regenerate key"):
                    _, _, d, _ = call("POST", "/account/key/regenerate", headers=auth_headers)
                    ss["last_api_key"] = d.get("api_key")
                    st.rerun()
                if c2.button("Revoke key"):
                    call("DELETE", "/account/key", headers=auth_headers)
                    ss.pop("last_api_key", None)
                    st.rerun()
                st.caption("Regenerating immediately disables the old key.")
            else:
                st.info("You do not have an active key yet.")
                if st.button("Generate API key", type="primary"):
                    _, code, d, _ = call("POST", "/account/key", headers=auth_headers)
                    ss["last_api_key"] = d.get("api_key")
                    st.rerun()
            st.caption(f"Free plan: {info['monthly_limit']:,} requests/month, {info['rate_limit_per_min']} requests/minute. "
                       "The server stores only a hash of the key, never the plain key.")

# =================================================== INTEGRATION GUIDE
with tabs[4]:
    st.write("Examples of using the API in your own project. `BASE_URL` is the address of the API shown in the sidebar.")
    py, js, rc, cu = st.tabs(["Python", "JavaScript", "React", "cURL"])
    with py:
        st.code('''import requests

BASE_URL = "__BASE_URL__"
headers = {"X-API-Key": "YOUR_API_KEY"}

# 1) Player stats
r = requests.get(f"{BASE_URL}/api/players/V Kohli/stats", params={"season": 2024}, headers=headers)
r.raise_for_status()
print(r.json())

# 2) Live win probability (POST)
body = {"batting_team": "MI", "bowling_team": "CSK", "city": "Mumbai", "target": 186,
        "current_score": 100, "overs_completed": 12, "balls_in_over": 0, "wickets_lost": 3}
print(requests.post(f"{BASE_URL}/api/predict/win", json=body, headers=headers).json())'''.replace("__BASE_URL__", API_URL), language="python")
    with js:
        st.code('''const BASE_URL = "__BASE_URL__";
const headers = { "X-API-Key": "YOUR_API_KEY" };

const res = await fetch(`${BASE_URL}/api/leaderboards/orange-cap?season=2024&limit=5`, { headers });
if (!res.ok) throw new Error((await res.json()).error.message);
console.log(await res.json());'''.replace("__BASE_URL__", API_URL), language="javascript")
    with rc:
        st.code('''import { useEffect, useState } from "react";

const BASE_URL = "__BASE_URL__";

export default function OrangeCap() {
  const [rows, setRows] = useState([]);
  useEffect(() => {
    fetch(`${BASE_URL}/api/leaderboards/orange-cap?season=2024&limit=5`, {
      headers: { "X-API-Key": process.env.REACT_APP_IPL_KEY },
    })
      .then((r) => r.json())
      .then((d) => setRows(d.leaders || []));
  }, []);
  return <ul>{rows.map((p) => <li key={p.Player}>{p.Player}: {p.Runs}</li>)}</ul>;
}'''.replace("__BASE_URL__", API_URL), language="javascript")
        st.caption("In production, do not put the key in frontend code; call the API from your own backend, otherwise the key becomes public.")
    with cu:
        st.code(curl_example(next(e for e in ENDPOINTS if e["path"] == "/api/players"), base=API_URL), language="bash")
    st.markdown("**Tips:** on a `429`, wait for the `Retry-After` header. Use `limit` and `offset` to paginate lists. "
                "Errors always use the format `{ \"error\": { \"status\", \"message\" } }`.")

# ================================================================ USAGE
with tabs[5]:
    if not ss.get("token"):
        st.info("Log in from the 'API Key' tab to see your usage.")
    else:
        if st.button("Refresh"):
            st.rerun()
        ok, code, u, _ = call("GET", "/account/usage", headers=auth_headers)
        if not ok or code != 200:
            st.error("Could not load usage. Please log in again.")
        else:
            ui.kpis([("Total requests (this month)", u["used_this_month"]), ("Remaining requests", u["remaining"]),
                     ("Monthly limit", u["monthly_limit"]), ("Error requests", u["error_requests"])])
            st.progress(min(u["used_this_month"] / u["monthly_limit"], 1.0),
                        text=f"{u['used_this_month']:,} / {u['monthly_limit']:,} used  ({u['plan']} plan)")
            c1, c2 = st.columns(2)
            with c1:
                if u["daily"]:
                    ui.chart(px.bar(pd.DataFrame(u["daily"]), x="date", y="requests", title="Daily API usage (last 30 days)"), "u1")
                else:
                    st.info("No requests yet.")
            with c2:
                if u["top_endpoints"]:
                    ui.chart(px.bar(pd.DataFrame(u["top_endpoints"]).sort_values("requests"), x="requests", y="endpoint",
                                    orientation="h", title="Most-used endpoints"), "u2")
            st.subheader("Recent API requests")
            ui.table(pd.DataFrame(u["recent"]) if u["recent"] else pd.DataFrame(columns=["time", "method", "endpoint", "status"]))
            st.subheader("Error requests")
            ui.table(pd.DataFrame(u["recent_errors"]) if u["recent_errors"] else pd.DataFrame(columns=["time", "method", "endpoint", "status"]))

# ================================================================ PLANS
with tabs[6]:
    st.write("The free API launches first. A paid plan is not required yet; the structure is ready for the future.")
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(border=True):
        theme.html('<span class="cx-tag hot">Available now</span>')
        st.subheader("Free")
        theme.html('<div class="cx-price">Rs 0</div>')
        st.write("For learning and small projects.")
        theme.html(theme.checks(["1,000 requests / month", "30 requests / minute", "All data endpoints", "Live win prediction (limited)"], single=True))
    with c2, st.container(border=True):
        theme.html('<span class="cx-tag">Future</span>')
        st.subheader("Pro")
        theme.html('<div class="cx-price">Coming later</div>')
        st.write("For apps with more traffic.")
        theme.html(theme.checks(["Higher monthly requests", "Higher rate limit", "More ML predictions", "Priority support"], single=True))
    st.subheader("Compare plans")
    ui.table(pd.DataFrame({
        "Feature": ["API Access", "Monthly Requests", "ML Predictions", "Rate Limit", "Support"],
        "Free": ["Yes", "1,000", "Limited", "30 / minute", "Basic"],
        "Pro (Future)": ["Yes", "Higher", "Higher", "Higher", "Priority"],
    }))
    st.subheader("FAQ")
    faqs = [("Where do I get an API key?", "Register in the API Key tab, then click Generate API key. The key is shown only once, so copy it and keep it safe."),
            ("What happens if I exceed the rate limit?", "You get a 429 error and the Retry-After header tells you how long to wait. The monthly quota resets next month."),
            ("What if my key leaks?", "Click Regenerate key. The old key stops working immediately."),
            ("How recent is the data?", "From 2008 to May 2026. The 2026 season is incomplete.")]
    for q, a in faqs:
        with st.expander(q):
            st.write(a)
