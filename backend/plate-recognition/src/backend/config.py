from fast_plate_ocr.inference.hub import OcrModel
from open_image_models.detection.core.hub import PlateDetectorModel
from pydantic import HttpUrl
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    api_url: HttpUrl
    device_key: str
    plate_detector_model: PlateDetectorModel = "yolo-v9-t-384-license-plate-end2end"
    plate_ocr_model: OcrModel = "cct-xs-v2-global-model"


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
