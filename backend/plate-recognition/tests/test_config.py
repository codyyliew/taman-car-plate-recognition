import pytest
from pydantic import ValidationError

from backend.config import get_settings


@pytest.fixture(autouse=True)
def required_settings(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "test-key")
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
