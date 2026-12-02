"""Pytest fixtures for the SKYQUAKE X API and science-engine test suite.

The suite runs against a dedicated temporary SQLite database and temporary data
directory so tests never mutate the development database in `data/`. The
environment is configured before any `backend` import because the engine and
settings are created at import time.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)

_TEST_DIR = Path(tempfile.mkdtemp(prefix="skyquake-test-"))
_TEST_DIR.mkdir(parents=True, exist_ok=True)
(_TEST_DIR / "observations").mkdir(exist_ok=True)
(_TEST_DIR / "reports").mkdir(exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'skyquake_test.db').as_posix()}"
os.environ["DATA_DIR"] = str(_TEST_DIR)
os.environ["AUTO_SEED"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    """TestClient with lifespan (table creation + deterministic local seeding)."""
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def admin_headers(client: TestClient) -> dict:
    """Administrator credentials are generated locally during seeding."""
    credentials = Path(os.environ["DATA_DIR"]) / "demo_credentials.txt"
    email, password = None, None
    for line in credentials.read_text(encoding="utf-8").splitlines():
        if line.startswith("Admin email:"):
            email = line.split(":", 1)[1].strip()
        if line.startswith("Admin password:"):
            password = line.split(":", 1)[1].strip()
    assert email and password, "Seeding must write local admin credentials"
    return _login(client, email, password)


@pytest.fixture(scope="session")
def viewer_headers(client: TestClient) -> dict:
    """Short-lived demo viewer token issued by /api/auth/demo."""
    response = client.post("/api/auth/demo")
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def synthetic_observation_id(client: TestClient, viewer_headers: dict) -> int:
    """First observation that actually has a stored waveform (synthetic scenario)."""
    response = client.get("/api/observations?limit=500", headers=viewer_headers)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    with_waveform = [item for item in items if item.get("has_waveform") and item.get("is_synthetic")]
    assert with_waveform, "Seeding must create synthetic observations with stored waveforms"
    return with_waveform[0]["id"]


@pytest.fixture(scope="session")
def synthetic_event_id(client: TestClient, viewer_headers: dict) -> int:
    response = client.get("/api/events?synthetic=true&limit=10", headers=viewer_headers)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items, "Seeding must create synthetic events"
    return items[0]["id"]
