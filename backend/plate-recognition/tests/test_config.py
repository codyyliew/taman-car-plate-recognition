from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config import get_settings


@pytest.fixture(autouse=True)
def required_settings(service_environment):
    monkeypatch = service_environment
    monkeypatch.delenv("PLATE_DETECTOR_MODEL", raising=False)
    monkeypatch.delenv("PLATE_OCR_MODEL", raising=False)


def test_plate_models_default_to_yolo_v9_detector_and_global_ocr():
    settings = get_settings()

    assert settings.plate_detector_model == "yolo-v9-t-384-license-plate-end2end"
    assert settings.plate_ocr_model == "cct-xs-v2-global-model"


def test_plate_models_are_chosen_by_env(monkeypatch):
    monkeypatch.setenv("PLATE_DETECTOR_MODEL", "yolo-v9-s-608-license-plate-end2end")
    monkeypatch.setenv("PLATE_OCR_MODEL", "cct-s-v2-global-model")
    settings = get_settings()

    assert settings.plate_detector_model == "yolo-v9-s-608-license-plate-end2end"
    assert settings.plate_ocr_model == "cct-s-v2-global-model"


@pytest.mark.parametrize("variable", ["PLATE_DETECTOR_MODEL", "PLATE_OCR_MODEL"])
def test_settings_refuse_an_unknown_model_name(monkeypatch, variable):
    monkeypatch.setenv(variable, "not-a-model")

    with pytest.raises(ValidationError):
        get_settings()


def test_allowlist_sync_defaults_to_every_minute_into_a_local_file(monkeypatch):
    monkeypatch.delenv("ALLOWLIST_SYNC_INTERVAL_SECONDS", raising=False)
    monkeypatch.delenv("ALLOWLIST_PATH", raising=False)
    settings = get_settings()

    assert settings.allowlist_sync_interval_seconds == 60.0
    assert settings.allowlist_path == Path("allowlist.sqlite3")


def test_allowlist_sync_is_configured_by_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLOWLIST_SYNC_INTERVAL_SECONDS", "15")
    monkeypatch.setenv("ALLOWLIST_PATH", str(tmp_path / "plates.sqlite3"))
    settings = get_settings()

    assert settings.allowlist_sync_interval_seconds == 15.0
    assert settings.allowlist_path == tmp_path / "plates.sqlite3"


@pytest.mark.parametrize("interval", ["0", "-5", "soon"])
def test_settings_refuse_an_interval_that_is_not_positive(monkeypatch, interval):
    monkeypatch.setenv("ALLOWLIST_SYNC_INTERVAL_SECONDS", interval)

    with pytest.raises(ValidationError):
        get_settings()


def test_event_outbox_defaults_to_a_local_file_capped_at_one_gibibyte(monkeypatch):
    monkeypatch.delenv("EVENT_OUTBOX_PATH", raising=False)
    monkeypatch.delenv("EVENT_OUTBOX_MAX_BYTES", raising=False)
    settings = get_settings()

    assert settings.event_outbox_path == Path("event-outbox.sqlite3")
    assert settings.event_outbox_max_bytes == 1024 * 1024 * 1024


def test_event_outbox_is_configured_by_env(monkeypatch, tmp_path):
    monkeypatch.setenv("EVENT_OUTBOX_PATH", str(tmp_path / "events.sqlite3"))
    monkeypatch.setenv("EVENT_OUTBOX_MAX_BYTES", "5000000")
    settings = get_settings()

    assert settings.event_outbox_path == tmp_path / "events.sqlite3"
    assert settings.event_outbox_max_bytes == 5_000_000


@pytest.mark.parametrize("max_bytes", ["0", "-1", "lots"])
def test_settings_refuse_an_outbox_cap_that_is_not_positive(monkeypatch, max_bytes):
    monkeypatch.setenv("EVENT_OUTBOX_MAX_BYTES", max_bytes)

    with pytest.raises(ValidationError):
        get_settings()
