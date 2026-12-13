import time
from urllib.error import URLError

import cv2
import numpy as np
import pytest

from backend.config import Settings
from backend.plate_reader import FastAlprPlateReader, Frame, create_fast_alpr_reader

PLATE_TEXT = "WXY1234"
PLATE_LEFT, PLATE_TOP, PLATE_RIGHT, PLATE_BOTTOM = 140, 190, 500, 290
MIN_USABLE_FPS = 5.0
TIMED_FRAMES = 30


def generate_plate_frame() -> Frame:
    frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    cv2.rectangle(frame, (100, 90), (540, 390), (40, 40, 40), -1)
    cv2.rectangle(frame, (PLATE_LEFT, PLATE_TOP), (PLATE_RIGHT, PLATE_BOTTOM), (0, 0, 0), -1)
    text_origin = (PLATE_LEFT + 15, PLATE_BOTTOM - 25)
    cv2.putText(frame, PLATE_TEXT, text_origin, cv2.FONT_HERSHEY_SIMPLEX, 2.0, (255, 255, 255), 5)
    return frame


@pytest.fixture(scope="module")
def default_reader() -> FastAlprPlateReader:
    detector_model = Settings.model_fields["plate_detector_model"].default
    ocr_model = Settings.model_fields["plate_ocr_model"].default
    try:
        return create_fast_alpr_reader(detector_model, ocr_model)
    except URLError as error:
        pytest.skip(f"plate models not downloadable offline: {error.reason}")


def measure_frames_per_second(reader: FastAlprPlateReader, frame: Frame) -> float:
    reader.read(frame)
    started = time.perf_counter()
    for _ in range(TIMED_FRAMES):
        reader.read(frame)
    return TIMED_FRAMES / (time.perf_counter() - started)


def test_default_models_read_a_generated_plate(default_reader):
    reads = default_reader.read(generate_plate_frame())

    assert [read.text for read in reads] == [PLATE_TEXT]
    box = reads[0].bounding_box
    assert box.x1 <= PLATE_LEFT + 20 and box.x2 >= PLATE_RIGHT - 20
    assert box.y1 <= PLATE_TOP + 20 and box.y2 >= PLATE_BOTTOM - 20
    assert 0.0 < reads[0].confidence <= 1.0


def test_default_models_read_at_a_usable_frame_rate_on_cpu(default_reader, record_property):
    frames_per_second = measure_frames_per_second(default_reader, generate_plate_frame())
    record_property("frames_per_second", round(frames_per_second, 1))
    print(f"plate reader: {frames_per_second:.1f} frames per second on CPU")

    assert frames_per_second >= MIN_USABLE_FPS
