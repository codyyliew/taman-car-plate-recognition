import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.engine import URL

from backend.api import create_app

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def get_postgres_url() -> URL:
    configured = make_url(os.environ.get("DATABASE_URL", "sqlite://"))
    if configured.get_backend_name() != "postgresql":
        pytest.skip("these tests need DATABASE_URL to point at Postgres")
    return configured


def url_in_schema(url: URL, schema: str) -> URL:
    return url.update_query_dict({"options": f"-csearch_path={schema}"})


@pytest.fixture
def empty_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    server_url = get_postgres_url()
    schema = f"migration_test_{uuid.uuid4().hex}"
    admin_engine = create_engine(server_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    schema_url = url_in_schema(server_url, schema)
    monkeypatch.setenv("DATABASE_URL", schema_url.render_as_string(hide_password=False))
    monkeypatch.delenv("ADMIN_WEB_ORIGIN", raising=False)
    engine = create_engine(schema_url)
    yield engine
    engine.dispose()
    with admin_engine.connect() as connection:
        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    admin_engine.dispose()


@pytest.fixture
def migrated_database(empty_database: Engine) -> Engine:
    command.upgrade(Config(ALEMBIC_INI), "head")
    return empty_database


@pytest.fixture
def client(migrated_database: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    with TestClient(create_app()) as test_client:
        yield test_client
