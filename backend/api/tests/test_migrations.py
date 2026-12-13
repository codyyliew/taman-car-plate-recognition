import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors
from sqlalchemy import Engine, create_engine, inspect, make_url, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.schema import Event, Gate, GateDevice, Household, Vehicle

PLATE_RECOGNITION_MATCH_RULES = ["exact", "look_alike", "ambiguous", "no_match"]
PLATE_RECOGNITION_DECISIONS = ["open", "alert", "log"]
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
TABLES = {
    "households",
    "vehicles",
    "gates",
    "gate_devices",
    "events",
    "event_notes",
    "users",
    "sessions",
    "audit_log",
}


def get_postgres_url() -> URL:
    configured = make_url(os.environ.get("DATABASE_URL", "sqlite://"))
    if configured.get_backend_name() != "postgresql":
        pytest.skip("migration tests need DATABASE_URL to point at Postgres")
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


def list_tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def add_vehicle(engine: Engine, plate: str, plate_normalised: str) -> None:
    with Session(engine) as session:
        household = Household(unit=f"unit {uuid.uuid4().hex}")
        session.add(household)
        session.flush()
        session.add(
            Vehicle(household_id=household.id, plate=plate, plate_normalised=plate_normalised)
        )
        session.commit()


def test_migrations_apply_cleanly_on_empty_database(empty_database: Engine):
    assert list_tables(empty_database) == set()
    config = Config(ALEMBIC_INI)
    command.upgrade(config, "head")
    assert list_tables(empty_database) == TABLES
    command.check(config)


def test_migrations_downgrade_to_empty_and_upgrade_again(migrated_database: Engine):
    config = Config(ALEMBIC_INI)
    command.downgrade(config, "base")
    assert list_tables(migrated_database) == set()
    command.upgrade(config, "head")
    assert list_tables(migrated_database) == TABLES


def test_duplicate_normalised_plate_is_refused(migrated_database: Engine):
    add_vehicle(migrated_database, plate="WA 1234 B", plate_normalised="WA1234B")
    with pytest.raises(IntegrityError) as refused:
        add_vehicle(migrated_database, plate="wa-1234-b", plate_normalised="WA1234B")
    assert isinstance(refused.value.orig, errors.UniqueViolation)


@pytest.mark.parametrize("plate_normalised", ["wa1234b", "WA 1234B", "WA-1234B", ""])
def test_plate_not_in_normalised_form_is_refused(migrated_database: Engine, plate_normalised: str):
    with pytest.raises(IntegrityError) as refused:
        add_vehicle(migrated_database, plate="WA 1234 B", plate_normalised=plate_normalised)
    assert isinstance(refused.value.orig, errors.CheckViolation)


def add_event(
    engine: Engine,
    match_rule: str = "exact",
    decision: str = "alert",
    confidence: float | None = None,
    plate_normalised: str | None = None,
) -> None:
    with Session(engine) as session:
        gate = Gate(name=f"gate {uuid.uuid4().hex}", type="resident")
        session.add(gate)
        session.flush()
        device = GateDevice(gate_id=gate.id, name="gate computer", key_hash=uuid.uuid4().hex)
        session.add(device)
        session.flush()
        session.add(
            Event(
                device_event_id=uuid.uuid4(),
                gate_id=gate.id,
                gate_device_id=device.id,
                occurred_at=datetime.now(UTC),
                decision=decision,
                match_rule=match_rule,
                confidence=confidence,
                plate_normalised=plate_normalised,
            )
        )
        session.commit()


@pytest.mark.parametrize("match_rule", PLATE_RECOGNITION_MATCH_RULES)
def test_every_match_rule_plate_recognition_emits_is_stored(
    migrated_database: Engine, match_rule: str
):
    add_event(migrated_database, match_rule)


@pytest.mark.parametrize("decision", PLATE_RECOGNITION_DECISIONS)
def test_every_decision_plate_recognition_emits_is_stored(migrated_database: Engine, decision: str):
    add_event(migrated_database, decision=decision)


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
def test_confidence_between_zero_and_one_is_stored(migrated_database: Engine, confidence: float):
    add_event(migrated_database, confidence=confidence)


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan")])
def test_confidence_outside_zero_to_one_is_refused(migrated_database: Engine, confidence: float):
    with pytest.raises(IntegrityError) as refused:
        add_event(migrated_database, confidence=confidence)
    assert isinstance(refused.value.orig, errors.CheckViolation)


@pytest.mark.parametrize("plate_normalised", ["wa1234b", "WA 1234B", ""])
def test_event_plate_not_in_normalised_form_is_refused(
    migrated_database: Engine, plate_normalised: str
):
    with pytest.raises(IntegrityError) as refused:
        add_event(migrated_database, plate_normalised=plate_normalised)
    assert isinstance(refused.value.orig, errors.CheckViolation)
