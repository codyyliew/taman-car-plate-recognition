import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors
from sqlalchemy import Engine, inspect, text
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


@dataclass
class EventColumns:
    match_rule: str | None = "exact"
    decision: str = "alert"
    confidence: float | None = None
    plate_normalised: str | None = None
    review_outcome: str | None = None
    reviewed_plate: str | None = None


def add_event(engine: Engine, columns: EventColumns) -> None:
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
                decision=columns.decision,
                match_rule=columns.match_rule,
                confidence=columns.confidence,
                plate_normalised=columns.plate_normalised,
                review_outcome=columns.review_outcome,
                reviewed_plate=columns.reviewed_plate,
            )
        )
        session.commit()


@pytest.mark.parametrize("match_rule", PLATE_RECOGNITION_MATCH_RULES)
def test_every_match_rule_plate_recognition_emits_is_stored(
    migrated_database: Engine, match_rule: str
):
    add_event(migrated_database, EventColumns(match_rule=match_rule))


@pytest.mark.parametrize("decision", PLATE_RECOGNITION_DECISIONS)
def test_every_decision_plate_recognition_emits_is_stored(migrated_database: Engine, decision: str):
    add_event(migrated_database, EventColumns(decision=decision))


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
def test_confidence_between_zero_and_one_is_stored(migrated_database: Engine, confidence: float):
    add_event(migrated_database, EventColumns(confidence=confidence))


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan")])
def test_confidence_outside_zero_to_one_is_refused(migrated_database: Engine, confidence: float):
    with pytest.raises(IntegrityError) as refused:
        add_event(migrated_database, EventColumns(confidence=confidence))
    assert isinstance(refused.value.orig, errors.CheckViolation)


@pytest.mark.parametrize("plate_normalised", ["wa1234b", "WA 1234B", ""])
def test_event_plate_not_in_normalised_form_is_refused(
    migrated_database: Engine, plate_normalised: str
):
    with pytest.raises(IntegrityError) as refused:
        add_event(migrated_database, EventColumns(plate_normalised=plate_normalised))
    assert isinstance(refused.value.orig, errors.CheckViolation)


@pytest.mark.parametrize(
    "columns",
    [
        EventColumns(review_outcome="maybe"),
        EventColumns(review_outcome="corrected", reviewed_plate="wa 1234 b"),
    ],
)
def test_review_outside_the_known_outcomes_or_plate_form_is_refused(
    migrated_database: Engine, columns: EventColumns
):
    with pytest.raises(IntegrityError) as refused:
        add_event(migrated_database, columns)
    assert isinstance(refused.value.orig, errors.CheckViolation)


def insert_event_before_review_columns(engine: Engine, decision: str, match_rule: str) -> None:
    with engine.begin() as connection:
        gate_id = connection.execute(
            text("INSERT INTO gates (name, type) VALUES (:name, 'resident') RETURNING id"),
            {"name": f"gate {uuid.uuid4().hex}"},
        ).scalar_one()
        device_id = connection.execute(
            text(
                "INSERT INTO gate_devices (gate_id, name, key_hash) "
                "VALUES (:gate, 'camera', :key) RETURNING id"
            ),
            {"gate": gate_id, "key": uuid.uuid4().hex},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO events "
                "(device_event_id, gate_id, gate_device_id, occurred_at, decision, match_rule) "
                "VALUES (:event, :gate, :device, now(), :decision, :match_rule)"
            ),
            {
                "event": uuid.uuid4(),
                "gate": gate_id,
                "device": device_id,
                "decision": decision,
                "match_rule": match_rule,
            },
        )


def test_upgrade_flags_look_alike_openings_received_before_it(empty_database: Engine):
    config = Config(ALEMBIC_INI)
    command.upgrade(config, "0001")
    for decision, match_rule in [
        ("open", "look_alike"),
        ("open", "exact"),
        ("alert", "look_alike"),
    ]:
        insert_event_before_review_columns(empty_database, decision, match_rule)
    command.upgrade(config, "head")
    with empty_database.connect() as connection:
        flags = connection.execute(
            text("SELECT decision, match_rule, needs_review FROM events ORDER BY id")
        ).all()
    assert [tuple(row) for row in flags] == [
        ("open", "look_alike", True),
        ("open", "exact", False),
        ("alert", "look_alike", False),
    ]
