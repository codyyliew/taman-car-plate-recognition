import json
import logging
import threading
from collections.abc import Iterator
from contextlib import suppress

import numpy as np
import pytest
from fakes import FakeCaptureFactory, RecordingActuator, ScriptedReader, make_frame
from pydantic import ValidationError

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.sync import LiveAllowlist
from backend.camera import Frame, open_camera_source
from backend.config import get_settings
from backend.events.outbox import SqliteEventOutbox
from backend.gate_config import CameraSource as CameraConfig
from backend.gate_config import GateConfig
from backend.gates import ConfiguredGate, configure_gates
from backend.main import (
    GateStoppedError,
    build_gate_runner,
    build_startup_message,
    run_gates,
    run_pipeline,
)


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


class StillCamera:
    def __init__(self, frame_count: int) -> None:
        self._frame_count = frame_count

    def frames(self) -> Iterator[Frame]:
        for _ in range(self._frame_count):
            yield np.full((480, 640, 3), 90, dtype=np.uint8)


def test_each_gate_runner_reads_decides_opens_and_queues(service_environment, tmp_path):
    actuators: dict[str, RecordingActuator] = {}

    def record_actuator(gate: GateConfig) -> RecordingActuator:
        return actuators.setdefault(gate.id, RecordingActuator())

    gates = configure_gates(get_settings().gates, actuator_factories={"simulated": record_actuator})
    allowlist = LiveAllowlist(AllowlistSnapshot(entity_tag="v1", plates=("WXY1234",)))
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", 10 * 1024 * 1024)
    opened_cameras: list[CameraConfig] = []

    def open_still_camera(camera: CameraConfig) -> StillCamera:
        opened_cameras.append(camera)
        return StillCamera(frame_count=3)

    run = build_gate_runner(lambda: ScriptedReader("WXY1234"), allowlist, outbox, open_still_camera)
    run_gates(gates, run=run)

    assert {gate_id: actuator.pulses for gate_id, actuator in actuators.items()} == {
        "resident-main": [1000],
        "visitor-main": [],
        "exit-main": [],
    }
    assert sorted(map(repr, opened_cameras)) == sorted(repr(gate.config.camera) for gate in gates)
    queued = 0
    while batch := outbox.oldest():
        outbox.remove([pending.row_id for pending in batch])
        queued += len(batch)
    assert queued == 3
