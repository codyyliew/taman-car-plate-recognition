import logging
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC, datetime

import cv2

from backend.allowlist.sync import LiveAllowlist
from backend.camera import Frame
from backend.events.outbox import SqliteEventOutbox, queue_decision
from backend.gate_decisions import GateDecision, VehicleRead, decide_gate_action
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate
from backend.plate_reader import PlateReader, UnreadableFrameError
from backend.plates.vehicle_pass import FrameReads, PlatePassVoter, VehiclePass

logger = logging.getLogger("plate-recognition.gate")

QUEUE_FAILURES = (sqlite3.Error, OSError)

Clock = Callable[[], float]


class SnapshotEncodingError(RuntimeError):
    pass


def encode_jpeg(frame: Frame) -> bytes:
    is_encoded, encoded = cv2.imencode(".jpg", frame)
    if not is_encoded:
        raise SnapshotEncodingError("could not encode the pass snapshot as JPEG")
    return encoded.tobytes()


def read_from_pass(vehicle_pass: VehiclePass) -> VehicleRead:
    return VehicleRead(
        plate_text=vehicle_pass.plate,
        confidence=vehicle_pass.confidence,
        snapshot_jpeg=encode_jpeg(vehicle_pass.snapshot.frame),
        seen_at=datetime.fromtimestamp(vehicle_pass.last_seen, UTC),
    )


def open_if_decided(gate: ConfiguredGate, decision: GateDecision) -> None:
    if decision.action == GateAction.OPEN:
        gate.actuator.open(gate.config.pulse_ms)


def queue_without_stopping(outbox: SqliteEventOutbox, decision: GateDecision) -> None:
    try:
        queue_decision(outbox, decision)
    except QUEUE_FAILURES as error:
        logger.error(
            "gate %s could not queue its %s event (%s); the gate keeps deciding",
            decision.gate_id,
            decision.action,
            type(error).__name__,
        )


class GateFrameHandler:
    def __init__(
        self,
        gate: ConfiguredGate,
        reader: PlateReader,
        allowlist: LiveAllowlist,
        outbox: SqliteEventOutbox,
        clock: Clock = time.time,
    ) -> None:
        self._gate = gate
        self._reader = reader
        self._allowlist = allowlist
        self._outbox = outbox
        self._clock = clock
        self._voter = PlatePassVoter()

    def __call__(self, frame: Frame) -> None:
        try:
            plate_reads = self._reader.read(frame)
        except UnreadableFrameError:
            logger.warning("gate %s skipped a frame it could not read", self._gate.config.id)
            return
        frame_reads = FrameReads(self._clock(), frame, plate_reads)
        for vehicle_pass in self._voter.observe(frame_reads):
            self.decide_and_act(read_from_pass(vehicle_pass))

    def decide_and_act(self, vehicle_read: VehicleRead) -> GateDecision:
        decision = decide_gate_action(self._gate, self._allowlist.matcher, vehicle_read)
        logger.info(
            "gate %s: %s -> %s (%s)",
            decision.gate_id,
            decision.read_plate,
            decision.action,
            decision.reason,
        )
        try:
            open_if_decided(self._gate, decision)
        finally:
            queue_without_stopping(self._outbox, decision)
        return decision
