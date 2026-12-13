import logging
from collections.abc import Iterator
from itertools import islice
from pathlib import Path

import cv2
import pytest
from fakes import FRAME_SIZE, FakeCaptureFactory, make_frame
from pydantic import ValidationError

from backend.camera import CameraUnavailableError, Frame, open_camera_source
from backend.gate_config import StreamSource, VideoFileSource, WebcamSource


def write_video(path: Path, frame_count: int) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"MJPG"), 5.0, FRAME_SIZE)
    for brightness in range(frame_count):
        writer.write(make_frame(brightness * 10))
    writer.release()


def stream(url: str) -> StreamSource:
    return StreamSource(kind="stream", url=url)


def video_file(path: Path) -> VideoFileSource:
    return VideoFileSource(kind="file", path=path)


def take(frames: Iterator[Frame], count: int) -> list[Frame]:
    return list(islice(frames, count))


@pytest.mark.parametrize(
    ("camera", "expected_location"),
    [
        (WebcamSource(kind="webcam", device_index=0), 0),
        (WebcamSource(kind="webcam", device_index=2), 2),
        (stream("rtsp://cam.local:554/live"), "rtsp://cam.local:554/live"),
        (stream("http://192.168.1.5:8080/video"), "http://192.168.1.5:8080/video"),
    ],
)
def test_live_sources_open_the_configured_camera(camera, expected_location):
    factory = FakeCaptureFactory([[make_frame(1), make_frame(2)]])
    source = open_camera_source(camera, factory, sleep=lambda _: None)

    frames = take(source.frames(), 2)

    assert factory.opened_locations == [expected_location]
    assert [int(frame[0, 0, 0]) for frame in frames] == [1, 2]


def test_video_file_source_reads_every_frame_then_ends(tmp_path):
    video_path = tmp_path / "gate.avi"
    write_video(video_path, frame_count=4)

    frames = list(open_camera_source(video_file(video_path)).frames())

    assert len(frames) == 4
    assert frames[0].shape[:2] == (FRAME_SIZE[1], FRAME_SIZE[0])


def test_unreadable_video_file_raises(tmp_path):
    source = open_camera_source(video_file(tmp_path / "missing.avi"))

    with pytest.raises(CameraUnavailableError):
        list(source.frames())


def test_stream_drop_reconnects_and_logs(caplog):
    factory = FakeCaptureFactory([[make_frame(1)], [], [make_frame(2)]])
    sleeps: list[float] = []
    source = open_camera_source(stream("rtsp://cam.local/live"), factory, sleep=sleeps.append)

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
        stream("rtsp://admin:hunter2@cam.local/live?token=abc"), factory, sleep=lambda _: None
    )

    with caplog.at_level(logging.INFO, logger="plate-recognition.camera"):
        take(source.frames(), 1)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "rtsp://cam.local" in logged
    assert "hunter2" not in logged
    assert "token" not in logged


@pytest.mark.parametrize(
    "url",
    [
        "rtsp://admin:pa%2Fss%3Fx%23y@cam.local/live",
        "rtsp://ad@min:hunter@2@cam.local/live",
    ],
)
def test_reconnect_log_hides_credentials_with_url_delimiters(caplog, url):
    factory = FakeCaptureFactory([[], [make_frame(1)]])
    source = open_camera_source(stream(url), factory, sleep=lambda _: None)

    with caplog.at_level(logging.INFO, logger="plate-recognition.camera"):
        take(source.frames(), 1)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "rtsp://cam.local" in logged
    assert "admin" not in logged
    assert "hunter" not in logged
    assert "%2F" not in logged


@pytest.mark.parametrize(
    "url",
    ["rtsp://cam.local:554/stream/SECRETTOKEN", "rtsp://cam.local:554/live;user=admin:SECRETTOKEN"],
)
def test_reconnect_log_names_only_the_stream_host(caplog, url):
    factory = FakeCaptureFactory([[], [make_frame(1)]])
    source = open_camera_source(stream(url), factory, sleep=lambda _: None)

    with caplog.at_level(logging.INFO, logger="plate-recognition.camera"):
        take(source.frames(), 1)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "rtsp://cam.local:554" in logged
    assert "SECRETTOKEN" not in logged


@pytest.mark.parametrize(
    "url",
    ["rtsp://admin:pa/ss@cam.local/live", "rtmp://admin:secret@cam.local/live"],
)
def test_unparseable_or_unsupported_stream_url_is_refused_without_echoing_it(url):
    with pytest.raises(ValidationError) as refusal:
        stream(url)

    assert "admin" not in str(refusal.value)
