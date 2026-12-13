# IPL InsightX

An end-to-end project on IPL data (2008 - 2026): an **analytics dashboard**, a **live win probability model** and a **developer API** (API keys, rate limits, usage tracking).

**Stack:** Python, Pandas, Scikit-learn, XGBoost, Plotly, Streamlit, FastAPI, SQLite

---

## 1. Project structure

```
IPL-InsightX/
├── data/
│   ├── raw/                  # original Kaggle files (not committed to git)
│   └── processed/            # matches.csv, balls.csv, players.csv  <- the app reads from here
├── notebooks/                # cleaning, EDA, feature engineering and modeling notebooks
├── src/                      # CORE LOGIC (used by the app, the API and the training script)
│   ├── data.py               # loads and cleans the CSVs (teams, venues, super overs, derived columns)
│   ├── stats.py              # batting / bowling / venue / team / phase / toss aggregations
│   └── live_model.py         # live win model: dataset, training, evaluation, prediction, replay
├── scripts/
│   └── train_live_model.py   # trains the model and saves it to models/
├── models/                   # live_win_pipeline.pkl + live_win_metrics.json (created by training)
├── api/                      # FastAPI backend
│   ├── main.py               # routes, auth, API key check, rate limit, usage log
│   ├── services.py           # business logic (returns JSON-safe dicts)
│   ├── spec.py               # endpoint documentation registry (docs, tester and counts use it)
│   ├── db.py                 # database layer: SQLite locally, PostgreSQL when DATABASE_URL is set
│   └── security.py           # password and API key hashing
├── app/                      # Streamlit frontend
│   ├── Home.py               # entry point, top navigation and the landing page
│   ├── pages/                # 1_IPL_Analytics, 2_Prediction_Zone, 3_Custom_Explorer, 4_Developer_API
│   ├── assets/               # logo.svg, icon.svg
│   └── utils/
│       ├── theme.py          # design system: colors, fonts, CSS, Plotly template, HTML components
│       └── ui.py             # shared UI helpers: page header, charts, tables, KPI cards, CSV download
├── .streamlit/config.toml    # Streamlit theme
├── requirements.txt          # Streamlit app dependencies (Streamlit Cloud)
├── requirements-api.txt      # FastAPI backend dependencies (Render)
├── requirements-dev.txt      # everything + training and test tools
├── render.yaml               # Render Blueprint for the public API
└── tests/                    # API flow, data sanity and model tests
```

## 2. Data flow

```
data/processed/*.csv
      │  src/data.py   (clean: team ids -> names, 59 venue names -> ~37 stadiums, super overs separated,
      │                 legal ball / bowler runs / wicket credit / phase / 4s-6s columns)
      ▼
 clean tables (matches, balls, innings, players)
      ├── src/stats.py ───────────► Streamlit Page 1 (Analytics) and Page 3 (Explorer)
      │                           └► FastAPI services (players, teams, matches, venues, leaderboards)
      └── src/live_model.py ──────► scripts/train_live_model.py ─► models/*.pkl + metrics.json
                                      ├► Streamlit Page 2 (Prediction Zone)
                                      └► FastAPI  POST /api/predict/win
```
Cleaning happens in **one place only** (`src/data.py`), so the app and the API always show the same numbers.

## 3. How to run (local)

```bash
pip install -r requirements-dev.txt        # app + API + training and test tools

# 1) put matches.csv, balls.csv and players.csv in data/processed/
# 2) train the model (30-60 seconds)
python scripts/train_live_model.py

# 3) API (terminal 1)       Swagger docs: http://localhost:8000/docs
uvicorn api.main:app --reload --port 8000

# 4) App (terminal 2)       opens http://localhost:8501
streamlit run app/Home.py

# 5) tests
python -m pytest tests -q
```
If the model is not trained yet, the Prediction Zone page shows a "Train model now" button.
Locally the API stores accounts in `data/api.db` (SQLite). Set `DATABASE_URL` to use PostgreSQL instead.

## 4. Pages

| Page | What it offers |
|---|---|
| **IPL Analytics** | 6 tabs: Overall, Toss Impact, Batting, Bowling, Venue & Ground, Match Phases. Season range and team filters, dynamic KPI cards, Plotly charts and a CSV download for every table |
| **Prediction Zone** | Live win predictor (enter a situation, get the win %), Match Replay (ball-by-ball win-probability graph of a past match) and a Model Report (accuracy, ROC, confusion matrix, calibration, feature importance) |
| **Custom Explorer** | Team, player, season and venue comparison, plus custom filters (season, team, player, venue, date range, phase) to build your own chart |
| **Developer API** | Overview, documentation (15 endpoints), interactive tester, register/login with API key generate/regenerate/revoke, integration guide (Python / JavaScript / React / cURL), usage dashboard and plans |

## 5. Design

The UI follows the CampusX One landing page: white background, `#0F0F14` headings, a purple `#6C5CE7` accent badge, blue `#317AE7` pill buttons, pill-shaped tabs, the Inter font and JetBrains Mono for small labels. All colors and CSS live in `app/utils/theme.py`, so changing them there restyles the whole app. The Plotly chart template is registered there as well. Navigation is a top bar (older Streamlit versions fall back to the sidebar).

## 6. Key decisions

1. **Pre-match winner and score prediction was dropped.** With a time-based split the base rate of "team 1 wins" was 49.5% and every model scored about 48-53% accuracy (ROC-AUC about 0.5). Pre-match features (team form, venue, toss) simply do not predict an IPL winner, so the focus moved to **live win probability**, where the data is informative.
2. **Time-based validation.** Train 2008-2021, validation 2022 (model selection happens here), test 2023+ (reported once). A random split is not used because balls from the same match would appear in both train and test (leakage). A random split shows about 80% accuracy; the honest number is **about 75.8%**.
3. **The model is selected on validation, not on test.** Logistic Regression was chosen (simple, fast, well calibrated). Random Forest scored slightly better on test, but the selection rule was fixed in advance, so it was not switched.
4. **Trivial rows are removed.** Rows where the result is already decided (target reached, all out, overs finished) are not used for training or evaluation.
5. **Data cleaning choices:** Deccan Chargers is merged into SRH (as in the aliases file); `match_winner` is wrongly filled for "no result" matches, so a winner is kept only for win/tie; duplicate venue names (for example "Wankhede Stadium" and "Wankhede Stadium, Mumbai") are merged.
6. **API security:** passwords are hashed with scrypt; the API key (`ipx_live_...`) is shown only once and only its SHA-256 hash is stored; limits are 30 requests/minute and 1,000 requests/month; every request is logged for the usage dashboard.

## 7. Limitations

* The 2026 season is incomplete (data until 1 May 2026).
* There is no data on playing XI, pitch or dew, so the model only uses the match state (score, wickets, balls, target, teams, city).
* The live model covers only the 10 current teams and 20-over matches (DLS-affected matches are excluded).
* Match Replay is in-sample for past matches (the deployed model is trained on all data). Use the Model Report for the real accuracy.
* Boundaries are counted from `batter_runs == 4 or 6` (rare cases such as overthrows may differ slightly).
* A free Render service sleeps when idle, so the first request after a pause is slow (the Developer API page has a "Wake up the API" button). Without `DATABASE_URL` the API falls back to SQLite, and accounts and keys are lost on every restart.

## 8. Deployment (public API + public app)

Three free services work together:

| Service | Runs | Free plan notes |
|---|---|---|
| **Neon** (PostgreSQL) | accounts, API keys, usage logs | no expiry, 1 GB, sleeps after 5 minutes idle |
| **Render** (web service) | the FastAPI backend (`api.main:app`) | 512 MB RAM, sleeps after 15 minutes idle (a cold start takes about a minute) |
| **Streamlit Community Cloud** | the dashboard (`app/Home.py`) | sleeps after 12 hours without traffic |

**Before deploying:** commit the 3 processed CSVs and the trained model (`.gitignore` already allows them), and keep the pinned versions in `requirements*.txt`.

1. **Neon:** create a project and copy the connection string (`postgresql://...?sslmode=require`).
2. **Render:** New > Blueprint > select this repository (it reads `render.yaml`) and paste the Neon string as `DATABASE_URL`. The service gets a public URL such as `https://ipl-insightx-api.onrender.com`. Check `/health` and `/docs`.
3. **Streamlit Cloud:** create the app (main file `app/Home.py`, Python 3.13), then in Settings > Secrets add `IPL_API_URL = "https://<your-render-url>"`.

Environment variables: `DATABASE_URL` (PostgreSQL), `IPL_DB_PATH` (SQLite file), `IPL_DATA_DIR` (data folder), `IPL_API_URL` (API address used by the app), `IPL_FREE_MONTHLY_LIMIT`, `IPL_RATE_PER_MIN`, `IPL_AUTH_ATTEMPTS_PER_MIN`.

The API protects itself on the public internet: hashed passwords and keys, per-key rate limit and monthly quota, and a per-IP limit on register/login attempts. It uses about 280 MB of RAM after serving every endpoint, so it fits the 512 MB free instance.

## 9. Next steps

* Player clustering (K-Means + PCA) and a similarity finder (cosine) from the original plan.
* SHAP explainability, a Pro plan, Postgres and Docker.
