import json
import logging
import threading
from contextlib import suppress

import pytest
from fakes import FakeCaptureFactory, make_frame
from pydantic import ValidationError

from backend.camera import Frame, open_camera_source
from backend.config import get_settings
from backend.gates import ConfiguredGate, configure_gates
from backend.main import GateStoppedError, build_startup_message, run_gates, run_pipeline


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


class StreamStoppedError(Exception):
    pass


def stop_on_reconnect(_seconds: float) -> None:
    raise StreamStoppedError


@pytest.mark.parametrize(
    ("camera", "expected_location"),
    [
        ({"kind": "webcam", "device_index": 1}, 1),
        (
            {"kind": "stream", "url": "http://phone.local:8080/video"},
            "http://phone.local:8080/video",
        ),
        ({"kind": "file", "path": "/videos/gate.mp4"}, "/videos/gate.mp4"),
    ],
)
def test_pipeline_runs_on_every_source_type_chosen_by_config(
    service_environment, three_gates, camera, expected_location
):
    three_gates[0]["camera"] = camera
    service_environment.setenv("GATES", json.dumps(three_gates))
    factory = FakeCaptureFactory([[make_frame(1), make_frame(2)]])
    gate_camera = get_settings().gates[0].camera
    source = open_camera_source(gate_camera, factory, stop_on_reconnect)
    handled_frames: list[Frame] = []

    with suppress(StreamStoppedError):
        run_pipeline(source, handled_frames.append)

    assert factory.opened_locations == [expected_location]
    assert [int(frame[0, 0, 0]) for frame in handled_frames] == [1, 2]


def test_every_configured_gate_runs_its_own_pipeline(service_environment):
    gates = configure_gates(get_settings().gates)
    started_gate_ids: list[str] = []
    lock = threading.Lock()

    def record_gate(gate: ConfiguredGate) -> None:
        with lock:
            started_gate_ids.append(gate.config.id)

    run_gates(gates, run=record_gate)

    assert sorted(started_gate_ids) == ["exit-main", "resident-main", "visitor-main"]


class CameraGoneError(RuntimeError):
    pass


def test_a_gate_that_stops_stops_the_service_and_is_logged(service_environment, caplog):
    gates = configure_gates(get_settings().gates)
    keep_running = threading.Event()

    def fail_one_gate(gate: ConfiguredGate) -> None:
        if gate.config.id == "exit-main":
            raise CameraGoneError("no frames")
        keep_running.wait()

    with (
        caplog.at_level(logging.ERROR, logger="plate-recognition"),
        pytest.raises(GateStoppedError) as stopped,
    ):
        run_gates(gates, run=fail_one_gate)

    assert isinstance(stopped.value.__cause__, CameraGoneError)
    assert any("exit-main" in record.getMessage() for record in caplog.records)
