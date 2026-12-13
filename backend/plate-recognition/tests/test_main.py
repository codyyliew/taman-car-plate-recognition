import pytest
from pydantic import ValidationError

from backend.config import get_settings
from backend.main import build_startup_message


def test_startup_message_names_the_api(service_environment):
    assert (
        build_startup_message(get_settings())
        == "plate-recognition ready, api http://api.test:8000/"
    )


def test_settings_refuse_a_missing_device_key(service_environment):
    service_environment.delenv("DEVICE_KEY")
    with pytest.raises(ValidationError):
        get_settings()


def test_startup_message_never_contains_the_device_key(service_environment):
    service_environment.setenv("DEVICE_KEY", "secret-key")
    assert "secret-key" not in build_startup_message(get_settings())
