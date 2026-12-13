from dataclasses import dataclass
from typing import Protocol

import numpy as np
from fast_alpr import ALPR, ALPRResult
from fast_alpr.base import OcrResult
from fast_plate_ocr.inference.hub import OcrModel
from numpy.typing import NDArray
from open_image_models.detection.core.base import DetectionResult
from open_image_models.detection.core.hub import PlateDetectorModel

Frame = NDArray[np.uint8]

BGR_CHANNELS = 3


class UnreadableFrameError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class BoundingBox:
    x1: int
    y1: int
    x2: int
    y2: int


@dataclass(frozen=True, slots=True)
class PlateRead:
    text: str
    confidence: float
    bounding_box: BoundingBox


class PlateReader(Protocol):
    def read(self, frame: Frame) -> list[PlateRead]: ...


class PlateRecognizer(Protocol):
    def predict(self, frame: Frame) -> list[ALPRResult]: ...


def is_probability(score: float) -> bool:
    return 0.0 <= score <= 1.0


def weakest_confidence(detection: DetectionResult, ocr: OcrResult) -> float:
    character_confidences = ocr.confidence if isinstance(ocr.confidence, list) else [ocr.confidence]
    scores = [detection.confidence, *character_confidences]
    if not character_confidences or not all(is_probability(score) for score in scores):
        return 0.0
    return min(scores)


def is_bgr_image(frame: Frame) -> bool:
    return (
        frame.dtype == np.uint8
        and frame.ndim == 3
        and frame.shape[2] == BGR_CHANNELS
        and frame.size > 0
    )


def require_bgr_image(frame: Frame) -> None:
    if not is_bgr_image(frame):
        raise UnreadableFrameError(
            f"frame must be a non-empty uint8 BGR image, got shape {frame.shape} {frame.dtype}"
        )


def to_plate_read(detection: DetectionResult, ocr: OcrResult) -> PlateRead:
    box = detection.bounding_box
    return PlateRead(
        text=ocr.text,
        confidence=weakest_confidence(detection, ocr),
        bounding_box=BoundingBox(x1=box.x1, y1=box.y1, x2=box.x2, y2=box.y2),
    )


class FastAlprPlateReader:
    def __init__(self, recognizer: PlateRecognizer) -> None:
        self._recognizer = recognizer

    def read(self, frame: Frame) -> list[PlateRead]:
        require_bgr_image(frame)
        return [
            to_plate_read(result.detection, result.ocr)
            for result in self._recognizer.predict(frame)
            if result.ocr is not None and result.ocr.text
        ]


def create_fast_alpr_reader(
    detector_model: PlateDetectorModel, ocr_model: OcrModel
) -> FastAlprPlateReader:
    recognizer = ALPR(detector_model=detector_model, ocr_model=ocr_model, ocr_device="cpu")
    return FastAlprPlateReader(recognizer)
