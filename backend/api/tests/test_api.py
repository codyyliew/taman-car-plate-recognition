import pytest
from fastapi.testclient import TestClient

from backend.api import create_app

OBJECT_STORAGE_ENV = {
    "OBJECT_STORAGE_ENDPOINT": "http://object-storage.internal:8333",
    "OBJECT_STORAGE_PUBLIC_ENDPOINT": "http://127.0.0.1:8333",
    "OBJECT_STORAGE_BUCKET": "snapshots",
    "OBJECT_STORAGE_ACCESS_KEY": "test-access-key",
    "OBJECT_STORAGE_SECRET_KEY": "test-secret-key",
}


@pytest.fixture(autouse=True)
def settings_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    for name, value in OBJECT_STORAGE_ENV.items():
        monkeypatch.setenv(name, value)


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


def test_cors_preflight_allows_resuming_the_alert_stream():
    resume_preflight = preflight_headers("http://admin.test") | {
        "Access-Control-Request-Headers": "last-event-id"
    }
    with TestClient(create_app()) as client:
        response = client.options("/alerts/stream", headers=resume_preflight)
    assert response.status_code == 200
    assert "last-event-id" in response.headers["access-control-allow-headers"].lower()
