import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fake_snapshots import FakeSnapshotStore
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from backend.api import create_app
from backend.auth import hash_password
from backend.schema import User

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
def snapshot_store() -> FakeSnapshotStore:
    return FakeSnapshotStore()


@pytest.fixture
def client(
    migrated_database: Engine, snapshot_store: FakeSnapshotStore, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    with TestClient(create_app(snapshot_store)) as test_client:
        yield test_client


@pytest.fixture
def committee_client(
    migrated_database: Engine, snapshot_store: FakeSnapshotStore, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    password = "committee password"
    with Session(migrated_database) as database:
        database.add(
            User(
                email="committee@example.test",
                display_name="Committee",
                role="committee",
                password_hash=hash_password(password),
            )
        )
        database.commit()
    with TestClient(create_app(snapshot_store)) as client:
        credentials = {"email": "committee@example.test", "password": password}
        assert client.post("/auth/login", json=credentials).status_code == 200
        yield client
