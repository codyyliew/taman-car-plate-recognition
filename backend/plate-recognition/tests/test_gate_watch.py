import dataclasses
import itertools
import socket
from collections.abc import Iterator

import pytest
from fakes import make_frame

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.sync import LiveAllowlist
from backend.camera import Frame
from backend.events.outbound import OutboundEvent
from backend.events.outbox import SqliteEventOutbox
from backend.gate_config import GateConfig, GateType
from backend.gate_rules import GateAction
from backend.gate_watch import GATE_OPEN_PULSE_MS, GateWatcher
from backend.gates import ConfiguredGate, configure_gates
from backend.plate_reader import BoundingBox, PlateRead, UnreadableFrameError

REGISTERED_PLATE = "WXY1234"
UNREGISTERED_PLATE = "QQQ9876"
FRAMES_PER_PASS = 3
START_TIME = 1_797_000_000.0


class RecordingActuator:
    def __init__(self) -> None:
        self.pulses_ms: list[int] = []

    def open(self, pulse_ms: int) -> None:
        self.pulses_ms.append(pulse_ms)


class FixedPlateReader:
    def __init__(self, plate: str, confidence: float = 0.97) -> None:
        self.plate = plate
        self.confidence = confidence

    def read(self, frame: Frame) -> list[PlateRead]:
        return [PlateRead(self.plate, self.confidence, BoundingBox(x1=2, y1=2, x2=20, y2=12))]


class FramesSource:
    def __init__(self, count: int) -> None:
        self._count = count

    def frames(self) -> Iterator[Frame]:
        return iter([make_frame(100 + index) for index in range(self._count)])


def ticking_clock() -> Iterator[float]:
    return (START_TIME + step * 0.1 for step in itertools.count())


@pytest.fixture
def gates_by_type(three_gates) -> dict[GateType, ConfiguredGate]:
    configured = configure_gates([GateConfig.model_validate(gate) for gate in three_gates])
    return {
        gate.config.type: dataclasses.replace(gate, actuator=RecordingActuator())
        for gate in configured
    }


@pytest.fixture
def allowlist() -> LiveAllowlist:
    return LiveAllowlist(AllowlistSnapshot('"v1"', (REGISTERED_PLATE,)))


@pytest.fixture
def outbox(tmp_path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", max_bytes=10_000_000)


def watch_one_pass(
    gate: ConfiguredGate, plate: str, allowlist: LiveAllowlist, outbox: SqliteEventOutbox
) -> None:
    clock = ticking_clock()
    watcher = GateWatcher(gate, FixedPlateReader(plate), allowlist, outbox, lambda: next(clock))
    watcher.watch(FramesSource(FRAMES_PER_PASS))


def queued_events(outbox: SqliteEventOutbox) -> list[OutboundEvent]:
    events = []
    while pending := outbox.oldest():
        events.append(pending.event)
        outbox.remove(pending.row_id)
    return events


def test_a_registered_vehicle_opens_the_resident_gate_once_and_queues_the_decision(
    gates_by_type, allowlist, outbox
):
    gate = gates_by_type[GateType.RESIDENT]
    watch_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert gate.actuator.pulses_ms == [GATE_OPEN_PULSE_MS]
    [event] = queued_events(outbox)
    assert (event.decision, event.plate_read) == (GateAction.OPEN, REGISTERED_PLATE)
    assert event.occurred_at.utcoffset() is not None


def test_the_queued_decision_carries_a_jpeg_snapshot_of_the_vehicle(
    gates_by_type, allowlist, outbox
):
    watch_one_pass(gates_by_type[GateType.RESIDENT], REGISTERED_PLATE, allowlist, outbox)

    pending = outbox.oldest()
    assert pending is not None
    assert pending.snapshot_jpeg is not None
    assert pending.snapshot_jpeg.startswith(b"\xff\xd8\xff")


def test_an_unregistered_vehicle_alerts_and_never_opens_the_resident_gate(
    gates_by_type, allowlist, outbox
):
    gate = gates_by_type[GateType.RESIDENT]
    watch_one_pass(gate, UNREGISTERED_PLATE, allowlist, outbox)

    assert gate.actuator.pulses_ms == []
    assert [event.decision for event in queued_events(outbox)] == [GateAction.ALERT]


@pytest.mark.parametrize(
    "case",
    [
        (GateType.VISITOR, REGISTERED_PLATE, GateAction.LOG),
        (GateType.VISITOR, UNREGISTERED_PLATE, GateAction.ALERT),
        (GateType.EXIT, REGISTERED_PLATE, GateAction.LOG),
        (GateType.EXIT, UNREGISTERED_PLATE, GateAction.LOG),
    ],
)
def test_visitor_and_exit_gates_never_open(gates_by_type, allowlist, outbox, case):
    gate_type, plate, expected_action = case
    gate = gates_by_type[gate_type]
    watch_one_pass(gate, plate, allowlist, outbox)

    assert gate.actuator.pulses_ms == []
    assert [event.decision for event in queued_events(outbox)] == [expected_action]


def test_a_plate_removed_by_a_sync_stops_opening_the_gate(gates_by_type, allowlist, outbox):
    gate = gates_by_type[GateType.RESIDENT]
    allowlist.replace(AllowlistSnapshot('"v2"', ()))
    watch_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert gate.actuator.pulses_ms == []
    assert [event.decision for event in queued_events(outbox)] == [GateAction.ALERT]


def test_a_low_confidence_read_never_opens_the_gate(gates_by_type, allowlist, outbox):
    gate = gates_by_type[GateType.RESIDENT]
    clock = ticking_clock()
    reader = FixedPlateReader(REGISTERED_PLATE, confidence=0.5)
    GateWatcher(gate, reader, allowlist, outbox, lambda: next(clock)).watch(FramesSource(5))

    assert gate.actuator.pulses_ms == []
    assert [event.decision for event in queued_events(outbox)] == [GateAction.ALERT]


def test_the_gate_decides_and_opens_with_the_network_down_and_keeps_the_event_queued(
    gates_by_type, allowlist, outbox, monkeypatch
):
    def refuse_network(*_args: object) -> None:
        raise OSError("network is down")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    gate = gates_by_type[GateType.RESIDENT]
    watch_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert gate.actuator.pulses_ms == [GATE_OPEN_PULSE_MS]
    assert [event.decision for event in queued_events(outbox)] == [GateAction.OPEN]


class BrokenActuator:
    def open(self, pulse_ms: int) -> None:
        raise OSError("relay offline")


def test_a_failing_actuator_still_queues_the_decision_before_the_gate_stops(
    gates_by_type, allowlist, outbox
):
    gate = dataclasses.replace(gates_by_type[GateType.RESIDENT], actuator=BrokenActuator())

    with pytest.raises(OSError, match="relay offline"):
        watch_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert [event.decision for event in queued_events(outbox)] == [GateAction.OPEN]


class ReaderWithOneBadFrame(FixedPlateReader):
    def __init__(self, plate: str) -> None:
        super().__init__(plate)
        self.calls = 0

    def read(self, frame: Frame) -> list[PlateRead]:
        self.calls += 1
        if self.calls == 2:
            raise UnreadableFrameError("frame must be a non-empty uint8 BGR image")
        return super().read(frame)


def test_an_unreadable_frame_is_skipped_and_the_gate_keeps_deciding(
    gates_by_type, allowlist, outbox
):
    gate = gates_by_type[GateType.RESIDENT]
    clock = ticking_clock()
    reader = ReaderWithOneBadFrame(REGISTERED_PLATE)

    GateWatcher(gate, reader, allowlist, outbox, lambda: next(clock)).watch(FramesSource(5))

    assert reader.calls == 5
    assert gate.actuator.pulses_ms == [GATE_OPEN_PULSE_MS]
