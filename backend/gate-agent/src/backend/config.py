from pydantic import HttpUrl
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    api_url: HttpUrl
    device_key: str


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
