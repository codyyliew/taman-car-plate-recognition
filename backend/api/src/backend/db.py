from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from backend.config import get_database_settings


def make_engine() -> Engine:
    return create_engine(get_database_settings().database_url, pool_pre_ping=True)


def open_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session
