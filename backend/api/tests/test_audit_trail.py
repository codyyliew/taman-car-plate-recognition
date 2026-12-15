import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, insert, select, update
from sqlalchemy.orm import Session

from backend.audit import (
    AUDIT_LISTENERS,
    AUDITED_FIELDS,
    UnauditedWriteError,
    act_as,
    fingerprint,
    start_audit_trail,
)
from backend.create_committee import main as create_committee_main
from backend.schema import AuditLogEntry, Gate, GateDevice, Household, User, UserSession


def audit_entries(engine: Engine) -> list[AuditLogEntry]:
    with Session(engine) as database:
        query = select(AuditLogEntry).where(AuditLogEntry.actor_user_id.is_not(None))
        return list(database.scalars(query.order_by(AuditLogEntry.id)))


def committee_id(engine: Engine) -> int:
    with Session(engine) as database:
        return database.scalars(select(User.id).where(User.role == "committee")).one()


def test_household_writes_are_logged_with_actor_and_before_after(
    committee_client: TestClient, migrated_database: Engine
):
    created = committee_client.post("/households", json={"unit": "A-1", "contact_name": "Aminah"})
    household_id = created.json()["id"]
    committee_client.put(f"/households/{household_id}", json={"unit": "A-2"})
    committee_client.delete(f"/households/{household_id}")
    entries = audit_entries(migrated_database)
    assert [(e.action, e.entity_type, e.entity_id) for e in entries] == [
        ("create", "households", str(household_id)),
        ("update", "households", str(household_id)),
        ("delete", "households", str(household_id)),
    ]
    assert {e.actor_user_id for e in entries} == {committee_id(migrated_database)}
    assert entries[0].before is None
    assert entries[1].before == {"unit": "A-1", "contact_name": "Aminah", "contact_phone": None}
    assert entries[1].after == {"unit": "A-2", "contact_name": None, "contact_phone": None}
    assert entries[2].before == entries[1].after
    assert entries[2].after is None


def test_vehicle_writes_are_logged(committee_client: TestClient, migrated_database: Engine):
    household_id = committee_client.post("/households", json={"unit": "B-1"}).json()["id"]
    vehicle = {"household_id": household_id, "plate": "wxy 1234"}
    vehicle_id = committee_client.post("/vehicles", json=vehicle).json()["id"]
    committee_client.put(f"/vehicles/{vehicle_id}", json=vehicle | {"is_active": False})
    committee_client.delete(f"/vehicles/{vehicle_id}")
    vehicle_entries = [e for e in audit_entries(migrated_database) if e.entity_type == "vehicles"]
    assert [e.action for e in vehicle_entries] == ["create", "update", "delete"]
    assert vehicle_entries[0].after == {
        "household_id": household_id,
        "plate": "wxy 1234",
        "plate_normalised": "WXY1234",
        "is_active": True,
    }
    assert vehicle_entries[1].before["is_active"] is True
    assert vehicle_entries[1].after["is_active"] is False


def test_csv_import_logs_each_created_household_and_vehicle(
    committee_client: TestClient, migrated_database: Engine
):
    response = committee_client.post(
        "/vehicles/import",
        content="unit,plate\nC-1,ABC 1\nC-1,ABC 2\n",
        headers={"content-type": "text/csv"},
    )
    assert response.status_code == 200, response.text
    created = [(e.action, e.entity_type) for e in audit_entries(migrated_database)]
    assert created == [("create", "households"), ("create", "vehicles"), ("create", "vehicles")]


def test_invited_user_is_logged_without_secrets(
    committee_client: TestClient, migrated_database: Engine
):
    invite = {"email": "guard@example.test", "display_name": "Guard", "role": "guard"}
    assert committee_client.post("/users", json=invite).status_code == 201
    (entry,) = audit_entries(migrated_database)
    assert (entry.action, entry.entity_type) == ("create", "users")
    assert entry.after == invite | {"disabled_at": None}


def test_unchanged_replace_and_refused_write_log_nothing(
    committee_client: TestClient, migrated_database: Engine
):
    household = {"unit": "D-1", "contact_name": None, "contact_phone": None}
    household_id = committee_client.post("/households", json=household).json()["id"]
    assert committee_client.put(f"/households/{household_id}", json=household).status_code == 200
    assert committee_client.post("/households", json=household).status_code == 409
    assert [e.action for e in audit_entries(migrated_database)] == ["create"]


def test_gate_and_device_writes_are_logged(migrated_database: Engine):
    start_audit_trail()
    actor = add_committee_actor(migrated_database)
    with Session(migrated_database) as database:
        act_as(database, actor)
        gate = Gate(name="Main", type="resident")
        database.add(gate)
        database.flush()
        database.add(GateDevice(gate_id=gate.id, name="Pi", key_hash="secret-hash"))
        database.commit()
        gate_id = gate.id
    entries = audit_entries(migrated_database)
    assert [(e.entity_type, e.actor_user_id) for e in entries] == [
        ("gates", actor),
        ("gate_devices", actor),
    ]
    assert entries[1].after == {
        "gate_id": gate_id,
        "name": "Pi",
        "revoked_at": None,
        "key_fingerprint": fingerprint("secret-hash"),
    }


def add_committee_actor(engine: Engine) -> int:
    with Session(engine) as database:
        user = User(email="actor@example.test", display_name="Actor", role="committee")
        database.add(user)
        database.commit()
        return user.id


def test_change_to_an_expired_row_is_logged_with_its_previous_value(migrated_database: Engine):
    start_audit_trail()
    actor = add_committee_actor(migrated_database)
    with Session(migrated_database) as database:
        act_as(database, actor)
        gate = Gate(name="Side", type="visitor")
        database.add(gate)
        database.commit()
        gate.type = "exit"
        database.commit()
    update = audit_entries(migrated_database)[-1]
    assert (update.action, update.before, update.after) == (
        "update",
        {"name": "Side", "type": "visitor"},
        {"name": "Side", "type": "exit"},
    )


def test_missing_side_of_an_entry_is_stored_as_sql_null(
    committee_client: TestClient, migrated_database: Engine
):
    committee_client.post("/households", json={"unit": "G-1"})
    with Session(migrated_database) as database:
        entry_id = database.scalars(
            select(AuditLogEntry.id).where(AuditLogEntry.entity_type == "households")
        ).one()
        is_sql_null = database.scalar(
            select(AuditLogEntry.before.is_(None)).where(AuditLogEntry.id == entry_id)
        )
    assert is_sql_null is True


def stop_audit_trail() -> None:
    for audited in AUDITED_FIELDS:
        for event_name, listener in AUDIT_LISTENERS.items():
            if event.contains(audited, event_name, listener):
                event.remove(audited, event_name, listener)


def test_committee_created_from_the_command_line_is_logged(migrated_database: Engine):
    stop_audit_trail()
    create_committee_main(["chair@example.test", "Chair"], lambda: "committee password")
    with Session(migrated_database) as database:
        entry = database.scalars(select(AuditLogEntry)).one()
    assert (entry.action, entry.entity_type, entry.actor_user_id) == ("create", "users", None)
    assert entry.after["email"] == "chair@example.test"


def test_device_revoke_is_logged_with_actor(
    committee_client: TestClient, migrated_database: Engine
):
    gate_id = committee_client.post("/gates", json={"name": "Main", "type": "resident"}).json()[
        "id"
    ]
    created = committee_client.post("/gate-devices", json={"gate_id": gate_id, "name": "Pi"})
    device_id = created.json()["device"]["id"]
    committee_client.post(f"/gate-devices/{device_id}/rotate")
    committee_client.post(f"/gate-devices/{device_id}/revoke")
    committee_client.post(f"/gate-devices/{device_id}/revoke")
    device_entries = [
        e for e in audit_entries(migrated_database) if e.entity_type == "gate_devices"
    ]
    assert [e.action for e in device_entries] == ["create", "update", "update"]
    revocation = device_entries[-1]
    assert revocation.actor_user_id == committee_id(migrated_database)
    assert revocation.before["revoked_at"] is None
    assert revocation.after["revoked_at"] is not None


def test_bulk_write_to_an_audited_table_is_refused(migrated_database: Engine):
    start_audit_trail()
    with Session(migrated_database) as database:
        with pytest.raises(UnauditedWriteError):
            database.execute(update(Household).values(unit="X"))
        with pytest.raises(UnauditedWriteError):
            database.execute(delete(GateDevice))
        with pytest.raises(UnauditedWriteError):
            database.execute(update(Household.__table__).values(unit="X"))
        with pytest.raises(UnauditedWriteError):
            database.execute(insert(Household).values(unit="X"))
        database.execute(delete(UserSession))


def test_device_key_rotation_is_logged_without_the_key(
    committee_client: TestClient, migrated_database: Engine
):
    gate = committee_client.post("/gates", json={"name": "Main", "type": "resident"}).json()
    created = committee_client.post("/gate-devices", json={"gate_id": gate["id"], "name": "Pi"})
    device_id = created.json()["device"]["id"]
    rotated = committee_client.post(f"/gate-devices/{device_id}/rotate").json()
    entries = [e for e in audit_entries(migrated_database) if e.entity_type == "gate_devices"]
    assert [e.action for e in entries] == ["create", "update"]
    rotation = entries[1]
    assert rotation.before["key_fingerprint"] != rotation.after["key_fingerprint"]
    with Session(migrated_database) as database:
        stored_hash = database.get(GateDevice, device_id).key_hash
    logged = str(rotation.before) + str(rotation.after)
    assert rotated["key"] not in logged
    assert created.json()["key"] not in logged
    assert stored_hash not in logged
