from fastapi.testclient import TestClient
from sign_in import signed_in_as
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from backend.auth import hash_token
from backend.schema import GateDevice


def committee_with_gate(client: TestClient, engine: Engine) -> tuple[TestClient, int]:
    committee = signed_in_as(client, engine, "committee")
    response = committee.post("/gates", json={"name": "Front", "type": "resident"})
    return committee, response.json()["id"]


def stored_key_hash(engine: Engine, device_id: int) -> str:
    with Session(engine) as database:
        return database.scalars(select(GateDevice.key_hash).where(GateDevice.id == device_id)).one()


def test_created_device_key_is_shown_once_and_stored_hashed(
    client: TestClient, migrated_database: Engine
):
    committee, gate_id = committee_with_gate(client, migrated_database)
    response = committee.post("/gate-devices", json={"gate_id": gate_id, "name": "Camera"})
    assert response.status_code == 201
    issued = response.json()
    assert stored_key_hash(migrated_database, issued["device"]["id"]) == hash_token(issued["key"])
    listed = committee.get("/gate-devices").json()
    assert listed == [issued["device"]]
    assert "key" not in listed[0]


def test_device_for_unknown_gate_is_not_found(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    response = committee.post("/gate-devices", json={"gate_id": 999, "name": "Camera"})
    assert response.status_code == 404


def test_rotating_replaces_the_stored_key(client: TestClient, migrated_database: Engine):
    committee, gate_id = committee_with_gate(client, migrated_database)
    issued = committee.post("/gate-devices", json={"gate_id": gate_id, "name": "Camera"}).json()
    rotated = committee.post(f"/gate-devices/{issued['device']['id']}/rotate")
    assert rotated.status_code == 200
    assert rotated.json()["key"] != issued["key"]
    stored = stored_key_hash(migrated_database, issued["device"]["id"])
    assert stored == hash_token(rotated.json()["key"])


def test_revoked_device_stays_revoked_and_cannot_rotate(
    client: TestClient, migrated_database: Engine
):
    committee, gate_id = committee_with_gate(client, migrated_database)
    issued = committee.post("/gate-devices", json={"gate_id": gate_id, "name": "Camera"}).json()
    device_path = f"/gate-devices/{issued['device']['id']}"
    revoked = committee.post(f"{device_path}/revoke")
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    assert committee.post(f"{device_path}/revoke").json() == revoked.json()
    assert committee.post(f"{device_path}/rotate").status_code == 409


def test_unknown_device_id_is_not_found(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    assert committee.post("/gate-devices/999/rotate").status_code == 404
    assert committee.post("/gate-devices/999/revoke").status_code == 404
