import logging
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

import cv2

from backend.allowlist.sync import LiveAllowlist
from backend.camera import CameraSource
from backend.events.outbox import SqliteEventOutbox, queue_decision
from backend.gate_decisions import GateDecision, VehicleRead, decide_gate_action
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate
from backend.plate_reader import Frame, PlateReader, UnreadableFrameError
from backend.plates.vehicle_pass import FrameReads, PlatePassVoter, VehiclePass

GATE_OPEN_PULSE_MS = 1000

logger = logging.getLogger("plate-recognition.gate")

Clock = Callable[[], float]


class SnapshotEncodingError(RuntimeError):
    pass


def encode_jpeg(frame: Frame) -> bytes:
    is_encoded, encoded = cv2.imencode(".jpg", frame)
    if not is_encoded:
        raise SnapshotEncodingError(f"could not encode a {frame.shape} snapshot as JPEG")
    return encoded.tobytes()


def to_vehicle_read(vehicle_pass: VehiclePass) -> VehicleRead:
    return VehicleRead(
        plate_text=vehicle_pass.plate,
        confidence=vehicle_pass.confidence,
        snapshot_jpeg=encode_jpeg(vehicle_pass.snapshot.frame),
        seen_at=datetime.fromtimestamp(vehicle_pass.first_seen, UTC),
    )


class GateWatcher:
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

    def watch(self, source: CameraSource) -> None:
        for frame in source.frames():
            self._observe(frame)
        self._decide_each(self._voter.flush())

    def _observe(self, frame: Frame) -> None:
        captured_at = self._clock()
        try:
            reads = self._reader.read(frame)
        except UnreadableFrameError as error:
            logger.warning("gate %s skipped an unreadable frame: %s", self._gate.config.id, error)
            return
        self._decide_each(self._voter.observe(FrameReads(captured_at, frame, reads)))

    def _decide_each(self, vehicle_passes: Iterable[VehiclePass]) -> None:
        for vehicle_pass in vehicle_passes:
            self._decide(vehicle_pass)

    def _decide(self, vehicle_pass: VehiclePass) -> GateDecision:
        decision = decide_gate_action(
            self._gate, self._allowlist.matcher, to_vehicle_read(vehicle_pass)
        )
        try:
            if decision.action == GateAction.OPEN:
                self._gate.actuator.open(GATE_OPEN_PULSE_MS)
        finally:
            queue_decision(self._outbox, decision)
        logger.info(
            "gate %s: %s -> %s (%s)",
            decision.gate_id,
            decision.read_plate,
            decision.action,
            decision.reason,
        )
        return decision
