import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import make_frame

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.sync import LiveAllowlist
from backend.camera import CameraSource, Frame
from backend.config import get_settings
from backend.events.outbound import OutboundEvent, PendingEvent
from backend.events.outbox import SqliteEventOutbox
from backend.gate_actuators import GateActuator
from backend.gate_config import CameraSource as CameraConfig
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate, configure_gates
from backend.main import (
    GATE_OPEN_PULSE_MS,
    GateRuntime,
    encode_snapshot_or_none,
    run_gates,
    start_decision_recorder,
)
from backend.plate_reader import BoundingBox, PlateRead

REGISTERED = "WXY1234"
OTHER_REGISTERED = "JKL5678"
UNREGISTERED = "QQQ9999"
FRAMES_PER_PASS = 3
ROOMY_MAX_BYTES = 10 * 1024 * 1024
WAIT_SECONDS = 5.0
PLATE_BOX = BoundingBox(x1=4, y1=4, x2=28, y2=16)


class RecordingActuator:
    def __init__(self) -> None:
        self.pulses: list[int] = []

    def open(self, pulse_ms: int) -> None:
        self.pulses.append(pulse_ms)


class FakeCamera:
    def __init__(self, frame_count: int, frame_maker: Callable[[int], Frame] = make_frame) -> None:
        self._frame_count = frame_count
        self._frame_maker = frame_maker

    def frames(self) -> Iterator[Frame]:
        for index in range(self._frame_count):
            yield self._frame_maker(index)


class PlateByFrameReader:
    def __init__(self, plates: list[str]) -> None:
        self._plates = iter(plates)

    def read(self, frame: Frame) -> list[PlateRead]:
        return [PlateRead(text=next(self._plates), confidence=0.97, bounding_box=PLATE_BOX)]


class BlockingOutbox(SqliteEventOutbox):
    def __init__(self, path: Path, max_bytes: int) -> None:
        super().__init__(path, max_bytes)
        self.release = threading.Event()

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        self.release.wait()
        super().add(event, snapshot_jpeg)


class RaisingOutbox(SqliteEventOutbox):
    def __init__(self, path: Path, max_bytes: int) -> None:
        super().__init__(path, max_bytes)
        self.attempted_plates: list[str | None] = []
        self.has_seen_two = threading.Event()

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        self.attempted_plates.append(event.plate_read)
        if len(self.attempted_plates) == 2:
            self.has_seen_two.set()
        raise sqlite3.OperationalError("database is locked")


def gate_with(gate_type: str, actuator: GateActuator) -> ConfiguredGate:
    [config] = [gate for gate in get_settings().gates if gate.type == gate_type]
    [configured] = configure_gates([config], actuator_factories={"simulated": lambda _: actuator})
    return configured


def camera_for(frame_count: int) -> Callable[[CameraConfig], CameraSource]:
    return lambda _config: FakeCamera(frame_count)


def runtime_for(plates: list[str], outbox: SqliteEventOutbox) -> GateRuntime:
    return GateRuntime(
        reader=PlateByFrameReader(plates),
        allowlist=LiveAllowlist(AllowlistSnapshot("etag-1", (REGISTERED, OTHER_REGISTERED))),
        recorder=start_decision_recorder(outbox),
        open_camera=camera_for(len(plates)),
    )


def drain_when_queued(outbox: SqliteEventOutbox, expected_count: int) -> list[PendingEvent]:
    drained: list[PendingEvent] = []
    deadline = time.monotonic() + WAIT_SECONDS
    while len(drained) < expected_count and time.monotonic() < deadline:
        pending = outbox.oldest()
        if pending is None:
            time.sleep(0.01)
            continue
        drained.append(pending)
        outbox.remove(pending.row_id)
    return drained


def run_in_thread(runtime: GateRuntime, gate: ConfiguredGate) -> threading.Thread:
    thread = threading.Thread(target=run_gates, args=([gate], runtime.run), daemon=True)
    thread.start()
    thread.join(WAIT_SECONDS)
    return thread


@pytest.fixture
def outbox(tmp_path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)


@pytest.mark.parametrize(
    ("gate_type", "plate", "expected_action"),
    [
        ("resident", REGISTERED, GateAction.OPEN),
        ("resident", UNREGISTERED, GateAction.ALERT),
        ("visitor", REGISTERED, GateAction.LOG),
        ("visitor", UNREGISTERED, GateAction.ALERT),
        ("exit", REGISTERED, GateAction.LOG),
        ("exit", UNREGISTERED, GateAction.LOG),
    ],
)
def test_each_gate_decides_a_vehicle_pass_acts_on_it_and_queues_it(
    service_environment, outbox, gate_type, plate, expected_action
):
    actuator = RecordingActuator()
    gate = gate_with(gate_type, actuator)

    run_gates([gate], run=runtime_for([plate] * FRAMES_PER_PASS, outbox).run)

    [queued] = drain_when_queued(outbox, 1)
    assert queued.event.decision == expected_action
    assert queued.event.plate_read == plate
    assert queued.snapshot_jpeg is not None
    assert queued.snapshot_jpeg.startswith(b"\xff\xd8\xff")
    assert len(actuator.pulses) == (1 if expected_action == GateAction.OPEN else 0)


def test_queued_decisions_carry_an_aware_timestamp(service_environment, outbox):
    gate = gate_with("resident", RecordingActuator())
    started_at = time.time()

    run_gates([gate], run=runtime_for([REGISTERED] * FRAMES_PER_PASS, outbox).run)

    [queued] = drain_when_queued(outbox, 1)
    assert queued.event.occurred_at.utcoffset() is not None
    assert queued.event.occurred_at.timestamp() >= started_at


def test_a_blocked_outbox_neither_delays_the_open_nor_stops_the_gate(service_environment, tmp_path):
    outbox = BlockingOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)
    actuator = RecordingActuator()
    gate = gate_with("resident", actuator)
    plates = [REGISTERED] * FRAMES_PER_PASS + [OTHER_REGISTERED] * FRAMES_PER_PASS

    gate_thread = run_in_thread(runtime_for(plates, outbox), gate)

    assert not gate_thread.is_alive()
    assert len(actuator.pulses) == 2
    outbox.release.set()
    queued = drain_when_queued(outbox, 2)
    assert [pending.event.plate_read for pending in queued] == [REGISTERED, OTHER_REGISTERED]


def test_a_raising_outbox_neither_stops_the_open_nor_the_gate(service_environment, tmp_path):
    outbox = RaisingOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)
    actuator = RecordingActuator()
    gate = gate_with("resident", actuator)
    plates = [REGISTERED] * FRAMES_PER_PASS + [OTHER_REGISTERED] * FRAMES_PER_PASS

    run_gates([gate], run=runtime_for(plates, outbox).run)

    assert len(actuator.pulses) == 2
    assert outbox.has_seen_two.wait(WAIT_SECONDS)
    assert outbox.attempted_plates == [REGISTERED, OTHER_REGISTERED]


def frame_too_wide_to_encode(index: int) -> Frame:
    return np.full((24, 65501, 3), index, dtype=np.uint8)


def frame_with_too_many_channels(index: int) -> Frame:
    return np.full((24, 32, 5), index, dtype=np.uint8)


@pytest.mark.parametrize("frame_maker", [frame_too_wide_to_encode, frame_with_too_many_channels])
def test_an_unencodable_snapshot_neither_blocks_the_open_nor_drops_the_decision(
    service_environment, outbox, frame_maker
):
    actuator = RecordingActuator()
    gate = gate_with("resident", actuator)
    runtime = replace(
        runtime_for([REGISTERED] * FRAMES_PER_PASS, outbox),
        open_camera=lambda _config: FakeCamera(FRAMES_PER_PASS, frame_maker),
    )

    run_gates([gate], run=runtime.run)

    assert actuator.pulses == [GATE_OPEN_PULSE_MS]
    [queued] = drain_when_queued(outbox, 1)
    assert queued.event.decision == GateAction.OPEN
    assert queued.event.plate_read == REGISTERED
    assert queued.snapshot_jpeg is None


def test_an_empty_frame_encodes_to_no_snapshot():
    assert encode_snapshot_or_none(np.zeros((0, 0, 3), dtype=np.uint8)) is None


class RaisingActuator:
    def __init__(self) -> None:
        self.attempts = 0

    def open(self, pulse_ms: int) -> None:
        self.attempts += 1
        raise OSError("relay unplugged")


def test_a_raising_actuator_neither_drops_the_decision_nor_stops_the_gate(
    service_environment, outbox
):
    actuator = RaisingActuator()
    gate = gate_with("resident", actuator)
    plates = [REGISTERED] * FRAMES_PER_PASS + [OTHER_REGISTERED] * FRAMES_PER_PASS

    run_gates([gate], run=runtime_for(plates, outbox).run)

    assert actuator.attempts == 2
    queued = drain_when_queued(outbox, 2)
    assert [pending.event.plate_read for pending in queued] == [REGISTERED, OTHER_REGISTERED]
    assert {pending.event.decision for pending in queued} == {GateAction.OPEN}


def test_each_gate_opens_its_own_configured_camera(service_environment, outbox):
    gates = configure_gates(get_settings().gates)
    opened_cameras: list[CameraConfig] = []

    def open_recorded_camera(config: CameraConfig) -> CameraSource:
        opened_cameras.append(config)
        return FakeCamera(0)

    runtime = replace(runtime_for([], outbox), open_camera=open_recorded_camera)

    run_gates(gates, run=runtime.run)

    assert set(opened_cameras) == {gate.config.camera for gate in gates}
    assert len(opened_cameras) == len(gates)
