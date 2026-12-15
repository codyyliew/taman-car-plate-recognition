import dataclasses
import functools
import json
import logging
import threading
from contextlib import suppress

import pytest
from fakes import FakeCaptureFactory, make_frame
from pydantic import ValidationError

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.sync import LiveAllowlist
from backend.camera import Frame, open_camera_source
from backend.config import get_settings
from backend.events.outbox import SqliteEventOutbox
from backend.gate_rules import GateAction
from backend.gate_watch import GATE_OPEN_PULSE_MS
from backend.gates import ConfiguredGate, configure_gates
from backend.main import (
    GateStoppedError,
    build_gate_runner,
    build_startup_message,
    run_gates,
)
from backend.plate_reader import BoundingBox, PlateRead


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


REGISTERED_PLATE = "WXY1234"


class RecordingPlateReader:
    def __init__(self) -> None:
        self.read_frames: list[Frame] = []

    def read(self, frame: Frame) -> list[PlateRead]:
        self.read_frames.append(frame)
        return [PlateRead(REGISTERED_PLATE, 0.97, BoundingBox(x1=2, y1=2, x2=20, y2=12))]


class RecordingActuator:
    def __init__(self) -> None:
        self.pulses_ms: list[int] = []

    def open(self, pulse_ms: int) -> None:
        self.pulses_ms.append(pulse_ms)


@pytest.fixture
def outbox(tmp_path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", max_bytes=10_000_000)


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
def test_each_gate_reads_every_frame_from_the_source_type_chosen_by_config(
    service_environment, three_gates, outbox, camera, expected_location
):
    three_gates[0]["camera"] = camera
    service_environment.setenv("GATES", json.dumps(three_gates))
    factory = FakeCaptureFactory([[make_frame(1), make_frame(2)]])
    open_source = functools.partial(
        open_camera_source, open_capture=factory, sleep=stop_on_reconnect
    )
    reader = RecordingPlateReader()
    allowlist = LiveAllowlist(AllowlistSnapshot(None, ()))
    run = build_gate_runner(reader, allowlist, outbox, open_source)

    with suppress(StreamStoppedError):
        run(configure_gates(get_settings().gates)[0])

    assert factory.opened_locations == [expected_location]
    assert [int(frame[0, 0, 0]) for frame in reader.read_frames] == [1, 2]


def test_a_registered_vehicle_on_camera_opens_the_resident_gate_and_is_queued(
    service_environment, three_gates, outbox
):
    three_gates[0]["camera"] = {"kind": "file", "path": "/videos/gate.mp4"}
    service_environment.setenv("GATES", json.dumps(three_gates))
    factory = FakeCaptureFactory([[make_frame(level) for level in (10, 20, 30)]])
    open_source = functools.partial(open_camera_source, open_capture=factory)
    allowlist = LiveAllowlist(AllowlistSnapshot('"v1"', (REGISTERED_PLATE,)))
    gate = dataclasses.replace(
        configure_gates(get_settings().gates)[0], actuator=RecordingActuator()
    )

    build_gate_runner(RecordingPlateReader(), allowlist, outbox, open_source)(gate)

    assert gate.actuator.pulses_ms == [GATE_OPEN_PULSE_MS]
    pending = outbox.oldest()
    assert pending is not None
    assert pending.event.decision == GateAction.OPEN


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
