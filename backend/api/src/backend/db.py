from sqlalchemy import Engine, create_engine

from backend.config import get_settings


def make_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)
