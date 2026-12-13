from typing import Annotated

from pydantic import AfterValidator, Field, HttpUrl
from pydantic_settings import BaseSettings

from backend.gate_config import GateConfig, require_unique_gate_ids


class Settings(BaseSettings):
    api_url: HttpUrl
    device_key: str
    gates: Annotated[list[GateConfig], Field(min_length=1), AfterValidator(require_unique_gate_ids)]


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
