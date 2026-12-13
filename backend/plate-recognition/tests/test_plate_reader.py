import math

import numpy as np
import pytest
from fast_alpr import ALPRResult
from fast_alpr.base import OcrResult
from open_image_models.detection.core.base import BoundingBox as DetectorBox
from open_image_models.detection.core.base import DetectionResult

from backend.plate_reader import (
    BoundingBox,
    FastAlprPlateReader,
    Frame,
    PlateRead,
    UnreadableFrameError,
)

BLANK_FRAME = np.zeros((480, 640, 3), dtype=np.uint8)


class FakeRecognizer:
    def __init__(self, results: list[ALPRResult]) -> None:
        self.results = results
        self.frames_seen: list[Frame] = []

    def predict(self, frame: Frame) -> list[ALPRResult]:
        self.frames_seen.append(frame)
        return self.results


def detected_plate(ocr: OcrResult | None) -> ALPRResult:
    detection = DetectionResult(
        label="License Plate",
        confidence=0.9,
        bounding_box=DetectorBox(x1=10, y1=20, x2=110, y2=60),
    )
    return ALPRResult(detection=detection, ocr=ocr)


def read_one(result: ALPRResult) -> list[PlateRead]:
    return FastAlprPlateReader(FakeRecognizer([result])).read(BLANK_FRAME)


def test_read_returns_text_confidence_and_bounding_box_per_plate():
    result = detected_plate(OcrResult(text="WXY1234", confidence=[0.99, 0.95, 0.97]))

    assert read_one(result) == [
        PlateRead(
            text="WXY1234",
            confidence=0.9,
            bounding_box=BoundingBox(x1=10, y1=20, x2=110, y2=60),
        )
    ]


def test_confidence_is_the_weakest_character():
    result = detected_plate(OcrResult(text="WXY1234", confidence=[0.99, 0.42, 0.97]))

    assert read_one(result)[0].confidence == 0.42


def test_confidence_accepts_a_single_ocr_score():
    result = detected_plate(OcrResult(text="WXY1234", confidence=0.8))

    assert read_one(result)[0].confidence == 0.8


def test_missing_character_scores_read_as_zero_confidence():
    result = detected_plate(OcrResult(text="WXY1234", confidence=[]))

    assert read_one(result)[0].confidence == 0.0


def test_plate_without_ocr_text_is_dropped():
    assert read_one(detected_plate(None)) == []
    assert read_one(detected_plate(OcrResult(text="", confidence=[0.9]))) == []


def test_every_plate_in_the_frame_is_read_from_that_frame():
    recognizer = FakeRecognizer(
        [
            detected_plate(OcrResult(text="WXY1234", confidence=[0.95])),
            detected_plate(OcrResult(text="JKL88", confidence=[0.93])),
        ]
    )

    reads = FastAlprPlateReader(recognizer).read(BLANK_FRAME)

    assert [read.text for read in reads] == ["WXY1234", "JKL88"]
    assert len(recognizer.frames_seen) == 1
    assert recognizer.frames_seen[0] is BLANK_FRAME


@pytest.mark.parametrize("bad_score", [math.nan, math.inf, -0.1, 1.5])
def test_an_invalid_character_score_reads_as_zero_confidence(bad_score):
    for scores in ([bad_score, 0.99], [0.99, bad_score]):
        result = detected_plate(OcrResult(text="WXY1234", confidence=scores))

        assert read_one(result)[0].confidence == 0.0


@pytest.mark.parametrize(
    "unreadable_frame",
    [
        np.zeros((480, 640, 4), dtype=np.uint8),
        np.zeros((480, 640), dtype=np.uint8),
        np.zeros((0, 0, 3), dtype=np.uint8),
        np.zeros((480, 640, 3), dtype=np.float32),
    ],
    ids=["four_channels", "grayscale", "empty", "float"],
)
def test_read_refuses_a_frame_that_is_not_a_bgr_image(unreadable_frame: Frame):
    recognizer = FakeRecognizer([])

    with pytest.raises(UnreadableFrameError):
        FastAlprPlateReader(recognizer).read(unreadable_frame)

    assert recognizer.frames_seen == []
