import logging
import queue
import threading
from collections.abc import Callable, Sequence
from functools import partial

from backend.allowlist.client import ApiAllowlistClient, create_api_client
from backend.allowlist.store import SqliteAllowlistStore, load_saved_or_empty
from backend.allowlist.sync import AllowlistSyncer, LiveAllowlist, run_allowlist_sync
from backend.camera import CameraSource, Frame, open_camera_source
from backend.config import Settings, get_settings
from backend.events.outbox import SqliteEventOutbox
from backend.events.upload import ApiEventClient, EventUploader, run_event_upload
from backend.gate_config import CameraSource as CameraConfig
from backend.gate_pipeline import GateFrameHandler
from backend.gates import ConfiguredGate, configure_gates, describe_gate
from backend.plate_reader import PlateReader, create_fast_alpr_reader

logger = logging.getLogger("plate-recognition")

FrameHandler = Callable[[Frame], None]
GateRunner = Callable[[ConfiguredGate], None]
ReaderFactory = Callable[[], PlateReader]
SourceOpener = Callable[[CameraConfig], CameraSource]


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


def run_pipeline(source: CameraSource, handle_frame: FrameHandler) -> None:
    for frame in source.frames():
        handle_frame(frame)


def build_gate_runner(
    create_reader: ReaderFactory,
    allowlist: LiveAllowlist,
    outbox: SqliteEventOutbox,
    open_source: SourceOpener = open_camera_source,
) -> GateRunner:
    def run_gate(gate: ConfiguredGate) -> None:
        handler = GateFrameHandler(gate, create_reader(), allowlist, outbox)
        run_pipeline(open_source(gate.config.camera), handler)

    return run_gate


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
    create_reader = partial(
        create_fast_alpr_reader, settings.plate_detector_model, settings.plate_ocr_model
    )
    run_gates(gates, build_gate_runner(create_reader, allowlist, outbox))


if __name__ == "__main__":
    main()
