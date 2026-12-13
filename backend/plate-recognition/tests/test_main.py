from contextlib import suppress

import pytest
from fakes import FakeCaptureFactory, make_frame
from pydantic import ValidationError

from backend.camera import Frame, open_camera_source
from backend.config import get_settings
from backend.main import build_startup_message, run_pipeline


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


class StreamStoppedError(Exception):
    pass


def stop_on_reconnect(_seconds: float) -> None:
    raise StreamStoppedError


@pytest.mark.parametrize(
    ("camera_source", "expected_location"),
    [
        ("1", 1),
        ("http://phone.local:8080/video", "http://phone.local:8080/video"),
        ("/videos/gate.mp4", "/videos/gate.mp4"),
    ],
)
def test_pipeline_runs_on_every_source_type_chosen_by_config(
    monkeypatch, camera_source, expected_location
):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "test-key")
    monkeypatch.setenv("CAMERA_SOURCE", camera_source)
    factory = FakeCaptureFactory([[make_frame(1), make_frame(2)]])
    source = open_camera_source(get_settings().camera_source, factory, stop_on_reconnect)
    handled_frames: list[Frame] = []

    with suppress(StreamStoppedError):
        run_pipeline(source, handled_frames.append)

    assert factory.opened_locations == [expected_location]
    assert [int(frame[0, 0, 0]) for frame in handled_frames] == [1, 2]


def test_camera_source_defaults_to_the_first_webcam(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "test-key")
    monkeypatch.delenv("CAMERA_SOURCE", raising=False)
    assert get_settings().camera_source == "0"
