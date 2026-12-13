from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    admin_web_origin: str


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
