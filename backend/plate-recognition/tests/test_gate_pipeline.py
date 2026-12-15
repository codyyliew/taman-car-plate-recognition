import socket
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fakes import RecordingActuator, ScriptedReader

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.sync import LiveAllowlist
from backend.config import get_settings
from backend.events.outbound import JPEG_START, PendingEvent
from backend.events.outbox import SqliteEventOutbox
from backend.gate_pipeline import GateFrameHandler
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate, configure_gates
from backend.plate_reader import Frame, PlateRead, UnreadableFrameError

REGISTERED_PLATE = "WXY1234"
UNREGISTERED_PLATE = "QAA9999"
FRAMES_PER_PASS = 3
FRAME_INTERVAL_SECONDS = 0.2
START_TIME = 1_797_000_000.0


class SteppingClock:
    def __init__(self) -> None:
        self._times: Iterator[float] = (
            START_TIME + step * FRAME_INTERVAL_SECONDS for step in range(1_000)
        )

    def __call__(self) -> float:
        return next(self._times)


@pytest.fixture
def gates_by_id(service_environment, three_gates) -> dict[str, ConfiguredGate]:
    gates = configure_gates(
        get_settings().gates,
        actuator_factories={"simulated": lambda _gate: RecordingActuator()},
    )
    return {gate.config.id: gate for gate in gates}


@pytest.fixture
def allowlist() -> LiveAllowlist:
    return LiveAllowlist(AllowlistSnapshot(entity_tag="v1", plates=(REGISTERED_PLATE,)))


@pytest.fixture
def outbox(tmp_path: Path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", 10 * 1024 * 1024)


def camera_frame() -> Frame:
    return np.full((480, 640, 3), 90, dtype=np.uint8)


def drive_one_pass(
    gate: ConfiguredGate, plate_text: str, allowlist: LiveAllowlist, outbox: SqliteEventOutbox
) -> None:
    handler = GateFrameHandler(gate, ScriptedReader(plate_text), allowlist, outbox, SteppingClock())
    for _ in range(FRAMES_PER_PASS):
        handler(camera_frame())


def queued_events(outbox: SqliteEventOutbox) -> list[PendingEvent]:
    events: list[PendingEvent] = []
    while batch := outbox.oldest():
        events.extend(batch)
        outbox.remove([pending.row_id for pending in batch])
    return events


def pulses_of(gate: ConfiguredGate) -> list[int]:
    actuator = gate.actuator
    assert isinstance(actuator, RecordingActuator)
    return actuator.pulses


def test_a_registered_plate_opens_the_resident_gate_once_and_queues_one_event(
    gates_by_id, allowlist, outbox
):
    resident = gates_by_id["resident-main"]

    drive_one_pass(resident, REGISTERED_PLATE, allowlist, outbox)

    assert pulses_of(resident) == [1000]
    [event] = queued_events(outbox)
    assert event.event.decision == GateAction.OPEN
    assert event.event.plate_read == REGISTERED_PLATE
    assert event.snapshot_jpeg is not None
    assert event.snapshot_jpeg.startswith(JPEG_START)


def test_the_gate_opens_for_its_configured_pulse(gates_by_id, allowlist, outbox):
    resident = gates_by_id["resident-main"]
    config = resident.config.model_copy(update={"pulse_ms": 2500})
    gate = ConfiguredGate(config=config, rule=resident.rule, actuator=resident.actuator)

    drive_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert pulses_of(resident) == [2500]


def test_an_unregistered_plate_alerts_at_the_resident_gate_without_opening(
    gates_by_id, allowlist, outbox
):
    resident = gates_by_id["resident-main"]

    drive_one_pass(resident, UNREGISTERED_PLATE, allowlist, outbox)

    assert pulses_of(resident) == []
    assert [event.event.decision for event in queued_events(outbox)] == [GateAction.ALERT]


@pytest.mark.parametrize("gate_id", ["visitor-main", "exit-main"])
@pytest.mark.parametrize("plate_text", [REGISTERED_PLATE, UNREGISTERED_PLATE])
def test_visitor_and_exit_gates_never_open(gates_by_id, allowlist, outbox, gate_id, plate_text):
    gate = gates_by_id[gate_id]

    drive_one_pass(gate, plate_text, allowlist, outbox)

    assert pulses_of(gate) == []
    assert len(queued_events(outbox)) == 1


def test_a_gate_decides_and_queues_with_the_network_unavailable(
    gates_by_id, allowlist, outbox, monkeypatch
):
    def refuse_network(*_args: object) -> None:
        raise AssertionError("the decision path opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    resident = gates_by_id["resident-main"]

    drive_one_pass(resident, REGISTERED_PLATE, allowlist, outbox)

    assert pulses_of(resident) == [1000]
    assert len(queued_events(outbox)) == 1


def test_a_failed_queue_still_opens_and_keeps_the_gate_deciding(
    gates_by_id, allowlist, tmp_path, caplog
):
    not_a_directory = tmp_path / "file"
    not_a_directory.write_bytes(b"")
    broken_outbox = SqliteEventOutbox(not_a_directory / "outbox.sqlite3", 1024)
    resident = gates_by_id["resident-main"]

    drive_one_pass(resident, REGISTERED_PLATE, allowlist, broken_outbox)
    drive_one_pass(resident, REGISTERED_PLATE, allowlist, broken_outbox)

    assert pulses_of(resident) == [1000, 1000]
    assert "could not queue" in caplog.text


def test_a_plate_added_to_the_live_list_opens_on_the_next_pass(gates_by_id, outbox):
    resident = gates_by_id["resident-main"]
    live = LiveAllowlist(AllowlistSnapshot(entity_tag="v1", plates=()))

    drive_one_pass(resident, REGISTERED_PLATE, live, outbox)
    live.replace(AllowlistSnapshot(entity_tag="v2", plates=(REGISTERED_PLATE,)))
    drive_one_pass(resident, REGISTERED_PLATE, live, outbox)

    assert pulses_of(resident) == [1000]
    assert [event.event.decision for event in queued_events(outbox)] == [
        GateAction.ALERT,
        GateAction.OPEN,
    ]


class BrokenRelayError(OSError):
    pass


class FailingActuator:
    def open(self, pulse_ms: int) -> None:
        raise BrokenRelayError(pulse_ms)


def test_a_failed_open_still_queues_its_event(gates_by_id, allowlist, outbox):
    resident = gates_by_id["resident-main"]
    gate = ConfiguredGate(config=resident.config, rule=resident.rule, actuator=FailingActuator())

    with pytest.raises(BrokenRelayError):
        drive_one_pass(gate, REGISTERED_PLATE, allowlist, outbox)

    assert [event.event.decision for event in queued_events(outbox)] == [GateAction.OPEN]


class OneBadFrameReader(ScriptedReader):
    def __init__(self, plate_text: str) -> None:
        super().__init__(plate_text)
        self.frames_seen = 0

    def read(self, frame: Frame) -> list[PlateRead]:
        self.frames_seen += 1
        if self.frames_seen == 1:
            raise UnreadableFrameError("grayscale frame")
        return super().read(frame)


def test_an_unreadable_frame_is_skipped_and_the_gate_keeps_deciding(gates_by_id, allowlist, outbox):
    resident = gates_by_id["resident-main"]
    handler = GateFrameHandler(
        resident, OneBadFrameReader(REGISTERED_PLATE), allowlist, outbox, SteppingClock()
    )

    for _ in range(FRAMES_PER_PASS + 1):
        handler(camera_frame())

    assert pulses_of(resident) == [1000]
