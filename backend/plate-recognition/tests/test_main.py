import pytest
from pydantic import ValidationError

from backend.config import get_settings
from backend.main import build_startup_message


def test_startup_message_names_the_api(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "test-key")
    assert (
        build_startup_message(get_settings())
        == "plate-recognition ready, api http://api.test:8000/"
    )


def test_settings_refuse_a_missing_device_key(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.delenv("DEVICE_KEY", raising=False)
    with pytest.raises(ValidationError):
        get_settings()


def test_startup_message_never_contains_the_device_key(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "secret-key")
    assert "secret-key" not in build_startup_message(get_settings())
