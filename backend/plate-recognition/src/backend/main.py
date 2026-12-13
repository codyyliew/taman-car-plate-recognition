import logging
from collections.abc import Callable

from backend.camera import CameraSource, Frame, open_camera_source
from backend.config import Settings, get_settings

logger = logging.getLogger("plate-recognition")

FrameHandler = Callable[[Frame], None]


def build_startup_message(settings: Settings) -> str:
    return f"plate-recognition ready, api {settings.api_url}"


def run_pipeline(source: CameraSource, handle_frame: FrameHandler) -> None:
    for frame in source.frames():
        handle_frame(frame)


def log_frame(frame: Frame) -> None:
    logger.debug("frame %s", frame.shape)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    logger.info(build_startup_message(settings))
    run_pipeline(open_camera_source(settings.camera_source), log_frame)


if __name__ == "__main__":
    main()
