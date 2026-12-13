import logging
import threading
from collections.abc import Callable, Sequence

from backend.camera import CameraSource, Frame, open_camera_source
from backend.config import Settings, get_settings
from backend.gates import ConfiguredGate, configure_gates, describe_gate

logger = logging.getLogger("plate-recognition")

FrameHandler = Callable[[Frame], None]
GateRunner = Callable[[ConfiguredGate], None]


def build_startup_message(settings: Settings) -> str:
    return f"plate-recognition ready, api {settings.api_url}"


def run_pipeline(source: CameraSource, handle_frame: FrameHandler) -> None:
    for frame in source.frames():
        handle_frame(frame)


def log_frame(frame: Frame) -> None:
    logger.debug("frame %s", frame.shape)


def run_gate(gate: ConfiguredGate) -> None:
    run_pipeline(open_camera_source(gate.config.camera), log_frame)


def run_gates(gates: Sequence[ConfiguredGate], run: GateRunner = run_gate) -> None:
    threads = [
        threading.Thread(target=run, args=(gate,), name=gate.config.id, daemon=True)
        for gate in gates
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    gates = configure_gates(settings.gates)
    for gate in gates:
        logger.info(describe_gate(gate))
    logger.info(build_startup_message(settings))
    run_gates(gates)


if __name__ == "__main__":
    main()
