import logging
import queue
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

import cv2

from backend.allowlist.client import ApiAllowlistClient, create_api_client
from backend.allowlist.store import SqliteAllowlistStore, load_saved_or_empty
from backend.allowlist.sync import (
    AllowlistSyncer,
    Clock,
    LiveAllowlist,
    run_allowlist_sync,
    utc_now,
)
from backend.camera import CameraSource, Frame, open_camera_source
from backend.config import Settings, get_settings
from backend.events.outbox import SqliteEventOutbox
from backend.events.recorder import DecisionRecorder
from backend.events.upload import ApiEventClient, EventUploader, run_event_upload
from backend.gate_config import CameraSource as CameraConfig
from backend.gate_decisions import VehicleRead, decide_gate_action
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate, configure_gates, describe_gate
from backend.plate_reader import PlateReader, create_fast_alpr_reader
from backend.plates.vehicle_pass import FrameReads, PlatePassVoter, VehiclePass

logger = logging.getLogger("plate-recognition")

GATE_OPEN_PULSE_MS = 1000

GateRunner = Callable[[ConfiguredGate], None]
CameraOpener = Callable[[CameraConfig], CameraSource]


def build_startup_message(settings: Settings) -> str:
    return f"plate-recognition ready, api {settings.api_url}"


def start_allowlist_sync(
    settings: Settings, client: ApiAllowlistClient, stop: threading.Event
) -> LiveAllowlist:
    store = SqliteAllowlistStore(settings.allowlist_path)
    live = LiveAllowlist(load_saved_or_empty(store))
    syncer = AllowlistSyncer(client, store, live)
    threading.Thread(
        target=run_allowlist_sync,
        args=(syncer, settings.allowlist_sync_interval_seconds, stop),
        name="allowlist-sync",
        daemon=True,
    ).start()
    return live


def start_event_upload(
    settings: Settings, client: ApiEventClient, stop: threading.Event
) -> SqliteEventOutbox:
    outbox = SqliteEventOutbox(settings.event_outbox_path, settings.event_outbox_max_bytes)
    threading.Thread(
        target=run_event_upload,
        args=(EventUploader(outbox, client), outbox, stop),
        name="event-upload",
        daemon=True,
    ).start()
    return outbox


def start_decision_recorder(outbox: SqliteEventOutbox) -> DecisionRecorder:
    recorder = DecisionRecorder(outbox)
    threading.Thread(target=recorder.write_forever, name="decision-writer", daemon=True).start()
    return recorder


class SnapshotEncodingError(RuntimeError):
    pass


def encode_jpeg(frame: Frame) -> bytes:
    is_encoded, encoded = cv2.imencode(".jpg", frame)
    if not is_encoded:
        raise SnapshotEncodingError(f"could not encode a {frame.shape} snapshot as JPEG")
    return encoded.tobytes()


def encode_snapshot_or_none(frame: Frame) -> bytes | None:
    try:
        return encode_jpeg(frame)
    except Exception:
        logger.exception("could not encode a %s snapshot, recording without one", frame.shape)
        return None


def vehicle_read_from(vehicle_pass: VehiclePass, seen_at: datetime) -> VehicleRead:
    return VehicleRead(
        plate_text=vehicle_pass.plate,
        confidence=vehicle_pass.confidence,
        snapshot_jpeg=None,
        seen_at=seen_at,
    )


def open_gate(gate: ConfiguredGate) -> None:
    try:
        gate.actuator.open(GATE_OPEN_PULSE_MS)
    except Exception:
        logger.exception("gate %s: the actuator failed to open", gate.config.id)


@dataclass(frozen=True)
class GateRuntime:
    reader: PlateReader
    allowlist: LiveAllowlist
    recorder: DecisionRecorder
    open_camera: CameraOpener = open_camera_source
    clock: Clock = utc_now

    def run(self, gate: ConfiguredGate) -> None:
        voter = PlatePassVoter()
        for frame in self.open_camera(gate.config.camera).frames():
            seen_at = self.clock()
            frame_reads = FrameReads(seen_at.timestamp(), frame, self.reader.read(frame))
            self._act_on_passes(gate, voter.observe(frame_reads), seen_at)
        self._act_on_passes(gate, voter.flush(), self.clock())

    def _act_on_passes(
        self, gate: ConfiguredGate, passes: Iterable[VehiclePass], seen_at: datetime
    ) -> None:
        for vehicle_pass in passes:
            self._act_on_pass(gate, vehicle_pass, seen_at)

    def _act_on_pass(
        self, gate: ConfiguredGate, vehicle_pass: VehiclePass, seen_at: datetime
    ) -> None:
        decision = decide_gate_action(
            gate, self.allowlist.matcher, vehicle_read_from(vehicle_pass, seen_at)
        )
        if decision.action == GateAction.OPEN:
            open_gate(gate)
        logger.info("gate %s: %s (%s)", gate.config.id, decision.action, decision.reason)
        snapshot_jpeg = encode_snapshot_or_none(vehicle_pass.snapshot.frame)
        self.recorder.record(replace(decision, snapshot_jpeg=snapshot_jpeg))


class GateStoppedError(RuntimeError):
    pass


GateOutcomes = queue.SimpleQueue[Exception | None]


def run_and_report(gate: ConfiguredGate, run: GateRunner, outcomes: GateOutcomes) -> None:
    try:
        run(gate)
    except Exception as error:
        logger.exception("gate %s stopped", gate.config.id)
        outcomes.put(error)
        return
    outcomes.put(None)


def run_gates(gates: Sequence[ConfiguredGate], run: GateRunner) -> None:
    outcomes: GateOutcomes = queue.SimpleQueue()
    for gate in gates:
        threading.Thread(
            target=run_and_report, args=(gate, run, outcomes), name=gate.config.id, daemon=True
        ).start()
    for _ in gates:
        error = outcomes.get()
        if error is not None:
            raise GateStoppedError("a gate stopped; restart the service") from error


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    gates = configure_gates(settings.gates)
    for gate in gates:
        logger.info(describe_gate(gate))
    logger.info(build_startup_message(settings))
    api_client = ApiAllowlistClient(create_api_client(str(settings.api_url), settings.device_key))
    allowlist = start_allowlist_sync(settings, api_client, threading.Event())
    event_client = ApiEventClient(create_api_client(str(settings.api_url), settings.device_key))
    outbox = start_event_upload(settings, event_client, threading.Event())
    reader = create_fast_alpr_reader(settings.plate_detector_model, settings.plate_ocr_model)
    runtime = GateRuntime(reader, allowlist, start_decision_recorder(outbox))
    run_gates(gates, run=runtime.run)


if __name__ == "__main__":
    main()
