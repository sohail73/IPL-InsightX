"""Runs the whole API flow against a real throw-away PostgreSQL server (needs `pip install pgserver`)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")
psycopg = pytest.importorskip("psycopg_pool")

ROOT = Path(__file__).resolve().parents[1]


def test_api_flow_on_postgres():
    with tempfile.TemporaryDirectory() as tmp:
        server = pgserver.get_server(Path(tmp) / "pgdata")
        try:
            env = {**os.environ, "DATABASE_URL": server.get_uri()}
            out = subprocess.run([sys.executable, str(ROOT / "tests" / "test_api.py")], env=env, cwd=ROOT,
                                 capture_output=True, text=True, timeout=240)
            assert out.returncode == 0, out.stderr[-1500:]
            assert "API flow OK" in out.stdout
        finally:
            server.cleanup()
