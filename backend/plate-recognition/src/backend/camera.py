import logging
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import cv2
from cv2.typing import MatLike as Frame

from backend.gate_config import CameraSource as CameraConfig
from backend.gate_config import StreamSource, VideoFileSource, WebcamSource

logger = logging.getLogger("plate-recognition.camera")

RECONNECT_DELAY_SECONDS = 2.0


class CameraUnavailableError(RuntimeError):
    pass


class Capture(Protocol):
    def read(self) -> tuple[bool, Frame | None]: ...

    def release(self) -> None: ...


CaptureFactory = Callable[[int | str], Capture]
Sleep = Callable[[float], None]


class CameraSource(Protocol):
    def frames(self) -> Iterator[Frame]: ...


def read_frames(open_capture: CaptureFactory, location: int | str) -> Iterator[Frame]:
    capture = open_capture(location)
    try:
        while True:
            is_read, frame = capture.read()
            if not is_read or frame is None:
                return
            yield frame
    finally:
        capture.release()


def describe_location(location: int | str) -> str:
    if isinstance(location, int):
        return f"webcam {location}"
    parts = urlsplit(location)
    host = parts.netloc.rpartition("@")[2]
    return f"{parts.scheme}://{host}{parts.path}"


class FileSource:
    def __init__(self, path: Path, open_capture: CaptureFactory) -> None:
        self._path = path
        self._open_capture = open_capture

    def frames(self) -> Iterator[Frame]:
        frame_count = 0
        for frame in read_frames(self._open_capture, str(self._path)):
            frame_count += 1
            yield frame
        if frame_count == 0:
            raise CameraUnavailableError(f"no frames in video file {self._path}")


class LiveSource:
    def __init__(self, location: int | str, open_capture: CaptureFactory, sleep: Sleep) -> None:
        self._location = location
        self._open_capture = open_capture
        self._sleep = sleep

    def frames(self) -> Iterator[Frame]:
        description = describe_location(self._location)
        has_dropped = False
        while True:
            for frame in read_frames(self._open_capture, self._location):
                if has_dropped:
                    logger.info("camera %s reconnected", description)
                    has_dropped = False
                yield frame
            has_dropped = True
            logger.warning(
                "camera %s dropped, reconnecting in %.0fs", description, RECONNECT_DELAY_SECONDS
            )
            self._sleep(RECONNECT_DELAY_SECONDS)


def live_location(config: WebcamSource | StreamSource) -> int | str:
    if isinstance(config, WebcamSource):
        return config.device_index
    return str(config.url)


def open_camera_source(
    config: CameraConfig,
    open_capture: CaptureFactory = cv2.VideoCapture,
    sleep: Sleep = time.sleep,
) -> CameraSource:
    if isinstance(config, VideoFileSource):
        return FileSource(config.path, open_capture)
    return LiveSource(live_location(config), open_capture, sleep)
