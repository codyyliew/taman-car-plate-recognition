from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    database_url: str


class Settings(DatabaseSettings):
    admin_web_origin: str


class ObjectStorageSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OBJECT_STORAGE_")

    endpoint: str
    public_endpoint: str
    bucket: str
    access_key: str
    secret_key: str
    region: str = "us-east-1"


def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()  # type: ignore[call-arg]


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def get_object_storage_settings() -> ObjectStorageSettings:
    return ObjectStorageSettings()  # type: ignore[call-arg]
