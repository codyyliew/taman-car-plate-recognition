from pathlib import Path
from typing import Annotated

from fast_plate_ocr.inference.hub import OcrModel
from open_image_models.detection.core.hub import PlateDetectorModel
from pydantic import AfterValidator, Field, HttpUrl, PositiveFloat, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.gate_config import GateConfig, require_unique_gate_ids


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    api_url: HttpUrl
    device_key: str
    gates: Annotated[list[GateConfig], Field(min_length=1), AfterValidator(require_unique_gate_ids)]
    plate_detector_model: PlateDetectorModel = "yolo-v9-t-384-license-plate-end2end"
    plate_ocr_model: OcrModel = "cct-xs-v2-global-model"
    allowlist_sync_interval_seconds: PositiveFloat = 60.0
    allowlist_path: Path = Path("allowlist.sqlite3")
    event_outbox_path: Path = Path("event-outbox.sqlite3")
    event_outbox_max_bytes: PositiveInt = 1024 * 1024 * 1024


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
