import logging
from collections.abc import Iterator
from itertools import islice
from pathlib import Path

import cv2
import numpy as np
import pytest

from backend.camera import CameraUnavailableError, Frame, open_camera_source

FRAME_SIZE = (32, 24)


def make_frame(brightness: int) -> Frame:
    return np.full((FRAME_SIZE[1], FRAME_SIZE[0], 3), brightness, dtype=np.uint8)


class FakeCapture:
    def __init__(self, frames: list[Frame]) -> None:
        self._frames = iter(frames)
        self.is_released = False

    def read(self) -> tuple[bool, Frame | None]:
        frame = next(self._frames, None)
        return frame is not None, frame

    def release(self) -> None:
        self.is_released = True


class FakeCaptureFactory:
    def __init__(self, frames_per_connection: list[list[Frame]]) -> None:
        self._frames_per_connection = iter(frames_per_connection)
        self.opened_locations: list[int | str] = []
        self.captures: list[FakeCapture] = []

    def __call__(self, location: int | str) -> FakeCapture:
        self.opened_locations.append(location)
        capture = FakeCapture(next(self._frames_per_connection, []))
        self.captures.append(capture)
        return capture


def write_video(path: Path, frame_count: int) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"MJPG"), 5.0, FRAME_SIZE)
    for brightness in range(frame_count):
        writer.write(make_frame(brightness * 10))
    writer.release()


def take(frames: Iterator[Frame], count: int) -> list[Frame]:
    return list(islice(frames, count))


@pytest.mark.parametrize(
    ("camera_source", "expected_location"),
    [
        ("0", 0),
        ("2", 2),
        ("rtsp://cam.local:554/live", "rtsp://cam.local:554/live"),
        ("http://192.168.1.5:8080/video", "http://192.168.1.5:8080/video"),
    ],
)
def test_live_sources_open_the_configured_camera(camera_source, expected_location):
    factory = FakeCaptureFactory([[make_frame(1), make_frame(2)]])
    source = open_camera_source(camera_source, factory, sleep=lambda _: None)

    frames = take(source.frames(), 2)

    assert factory.opened_locations == [expected_location]
    assert [int(frame[0, 0, 0]) for frame in frames] == [1, 2]


def test_video_file_source_reads_every_frame_then_ends(tmp_path):
    video_path = tmp_path / "gate.avi"
    write_video(video_path, frame_count=4)

    frames = list(open_camera_source(str(video_path)).frames())

    assert len(frames) == 4
    assert frames[0].shape[:2] == (FRAME_SIZE[1], FRAME_SIZE[0])


def test_unreadable_video_file_raises(tmp_path):
    source = open_camera_source(str(tmp_path / "missing.avi"))

    with pytest.raises(CameraUnavailableError):
        list(source.frames())


def test_empty_camera_source_is_refused():
    with pytest.raises(ValueError):
        open_camera_source("  ")


def test_stream_drop_reconnects_and_logs(caplog):
    factory = FakeCaptureFactory([[make_frame(1)], [], [make_frame(2)]])
    sleeps: list[float] = []
    source = open_camera_source("rtsp://cam.local/live", factory, sleep=sleeps.append)

    with caplog.at_level(logging.INFO, logger="plate-recognition.camera"):
        frames = take(source.frames(), 2)

    assert [int(frame[0, 0, 0]) for frame in frames] == [1, 2]
    assert len(factory.opened_locations) == 3
    assert all(capture.is_released for capture in factory.captures[:2])
    assert len(sleeps) == 2
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 2
    assert any("reconnected" in record.getMessage() for record in caplog.records)


def test_reconnect_log_hides_stream_credentials(caplog):
    factory = FakeCaptureFactory([[], [make_frame(1)]])
    source = open_camera_source(
        "rtsp://admin:hunter2@cam.local/live?token=abc", factory, sleep=lambda _: None
    )

    with caplog.at_level(logging.INFO, logger="plate-recognition.camera"):
        take(source.frames(), 1)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "cam.local/live" in logged
    assert "hunter2" not in logged
    assert "token" not in logged
