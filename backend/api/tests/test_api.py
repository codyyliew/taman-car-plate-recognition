import pytest
from fastapi.testclient import TestClient

from backend.api import create_app


@pytest.fixture(autouse=True)
def settings_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")


def test_healthz_reports_ok_when_database_answers():
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_only_admin_web_origin():
    with TestClient(create_app()) as client:
        allowed = client.options("/healthz", headers=preflight_headers("http://admin.test"))
        refused = client.options("/healthz", headers=preflight_headers("http://evil.test"))
    assert allowed.headers.get("access-control-allow-origin") == "http://admin.test"
    assert "access-control-allow-origin" not in refused.headers


def preflight_headers(origin: str) -> dict[str, str]:
    return {"Origin": origin, "Access-Control-Request-Method": "GET"}
