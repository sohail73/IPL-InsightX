"""
API smoke test:   python -m pytest tests -q     (ya)   python tests/test_api.py
Checks the whole developer flow: register -> key -> data endpoints -> usage -> limits -> revoke.
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["IPL_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from api import main  # noqa: E402
from api.spec import ENDPOINTS  # noqa: E402
from src.live_model import MODEL_PATH  # noqa: E402

client = TestClient(main.app)


def _fill(path, params):
    for p in params:
        if p["in"] == "path":
            path = path.replace("{" + p["name"] + "}", str(p["example"]))
    return path


def test_full_flow():
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/teams").status_code == 401                       # without a key
    assert client.get("/api/teams", headers={"X-API-Key": "bad"}).status_code == 401

    r = client.post("/auth/register", json={"email": "dev@test.com", "password": "password123", "name": "Dev"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "dev@test.com", "password": "password123"}).status_code == 409
    assert client.post("/auth/register", json={"email": "bad", "password": "password123"}).status_code == 422
    assert client.post("/auth/login", json={"email": "dev@test.com", "password": "wrong-pass"}).status_code == 401
    tok = client.post("/auth/login", json={"email": "dev@test.com", "password": "password123"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}

    assert client.get("/account/key", headers=H).json()["has_key"] is False
    k = client.post("/account/key", headers=H).json()
    key = k["api_key"]
    assert key.startswith("ipx_live_")
    assert client.post("/account/key", headers=H).status_code == 409
    assert key not in client.get("/account/key", headers=H).text            # the key is never shown again
    K = {"X-API-Key": key}

    # call every documented endpoint
    for ep in ENDPOINTS:
        path = _fill(ep["path"], ep["params"])
        if ep["method"] == "POST":
            body = {p["name"]: p["example"] for p in ep["params"] if p["in"] == "body"}
            res = client.post(path, json=body, headers=K)
        else:
            q = {p["name"]: p["example"] for p in ep["params"] if p["in"] == "query" and p["example"] is not None}
            res = client.get(path, params=q, headers=K)
        if ep["path"] == "/api/predict/win" and not MODEL_PATH.exists():
            assert res.status_code == 503          # 503 when the model is not trained (correct behaviour)
            continue
        assert res.status_code == 200, (ep["path"], res.status_code, res.text[:200])

    # error cases
    assert client.get("/api/players/Nobody Here", headers=K).status_code == 404
    assert client.get("/api/seasons/1999", headers=K).status_code == 404
    assert client.get("/api/matches?limit=9999", headers=K).status_code == 422
    assert client.post("/api/predict/win", json={"batting_team": "MI"}, headers=K).status_code == 422

    u = client.get("/account/usage", headers=H).json()
    assert u["used_this_month"] >= len(ENDPOINTS) and u["error_requests"] >= 3
    assert u["recent"] and u["top_endpoints"] and u["daily"]

    # rate limit
    main.RATE_PER_MIN = 3
    codes = [client.get("/api/teams", headers=K).status_code for _ in range(5)]
    assert 429 in codes
    main.RATE_PER_MIN = 30

    # regenerate / revoke
    new = client.post("/account/key/regenerate", headers=H).json()["api_key"]
    assert client.get("/api/teams", headers=K).status_code == 401           # the old key is disabled
    assert client.get("/api/teams", headers={"X-API-Key": new}).status_code in (200, 429)
    assert client.delete("/account/key", headers=H).json() == {"revoked": True}
    assert client.get("/api/teams", headers={"X-API-Key": new}).status_code == 401
    assert client.get("/status").json()["endpoints"] == len(ENDPOINTS)


def test_auth_rate_limit():
    """Register/login are limited per IP (protection against signup spam and password guessing)."""
    main.AUTH_ATTEMPTS_PER_MIN = 3
    codes = [client.post("/auth/login", json={"email": "nobody@test.com", "password": "wrong-pass-1"}).status_code for _ in range(8)]
    main.AUTH_ATTEMPTS_PER_MIN = 10
    assert 429 in codes and codes[0] in (401, 429)


if __name__ == "__main__":
    test_full_flow()
    test_auth_rate_limit()
    print("API flow OK")
