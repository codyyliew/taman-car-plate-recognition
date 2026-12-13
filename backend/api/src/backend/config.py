from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    database_url: str


class Settings(DatabaseSettings):
    admin_web_origin: str


def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()  # type: ignore[call-arg]


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
