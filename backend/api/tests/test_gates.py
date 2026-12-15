import pytest
from fastapi.testclient import TestClient
from sign_in import signed_in_as
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from backend.schema import GateDevice


def create_gate(client: TestClient, name: str, gate_type: str = "resident") -> dict[str, object]:
    response = client.post("/gates", json={"name": name, "type": gate_type})
    assert response.status_code == 201
    return response.json()


def test_committee_creates_lists_and_reads_gates(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    front = create_gate(committee, " Front ", "resident")
    back = create_gate(committee, "Back", "exit")
    assert (front["name"], front["type"]) == ("Front", "resident")
    assert [gate["id"] for gate in committee.get("/gates").json()] == [front["id"], back["id"]]
    assert committee.get(f"/gates/{back['id']}").json() == back


def test_duplicate_gate_name_conflicts(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    create_gate(committee, "Front")
    duplicate = committee.post("/gates", json={"name": "Front", "type": "visitor"})
    assert duplicate.status_code == 409


def test_unknown_gate_type_is_refused(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    response = committee.post("/gates", json={"name": "Side", "type": "service"})
    assert response.status_code == 422


def test_replacing_a_gate_changes_name_and_type(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    gate = create_gate(committee, "Front")
    response = committee.put(f"/gates/{gate['id']}", json={"name": "Main", "type": "visitor"})
    assert response.status_code == 200
    assert committee.get(f"/gates/{gate['id']}").json()["type"] == "visitor"
    create_gate(committee, "Back")
    renamed = committee.put(f"/gates/{gate['id']}", json={"name": "Back", "type": "exit"})
    assert renamed.status_code == 409


def test_unknown_gate_id_is_not_found(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    body = {"name": "Nowhere", "type": "exit"}
    assert committee.get("/gates/999").status_code == 404
    assert committee.put("/gates/999", json=body).status_code == 404
    assert committee.delete("/gates/999").status_code == 404


def test_deleting_a_gate_removes_it(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    gate = create_gate(committee, "Front")
    assert committee.delete(f"/gates/{gate['id']}").status_code == 204
    assert committee.get(f"/gates/{gate['id']}").status_code == 404


def test_gate_with_a_device_cannot_be_deleted(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    gate = create_gate(committee, "Front")
    with Session(migrated_database) as database:
        database.add(GateDevice(gate_id=gate["id"], name="Camera", key_hash="x"))
        database.commit()
    assert committee.delete(f"/gates/{gate['id']}").status_code == 409
    assert committee.get(f"/gates/{gate['id']}").status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", f"/gates/{2**63}", None),
        ("PUT", f"/gates/{2**63}", {"name": "Main", "type": "resident"}),
        ("DELETE", f"/gates/{2**63}", None),
        ("POST", "/gate-devices", {"gate_id": 2**63, "name": "Laptop"}),
        ("POST", f"/gate-devices/{2**63}/rotate", None),
        ("POST", f"/gate-devices/{2**63}/revoke", None),
    ],
)
def test_out_of_range_id_is_refused_not_crashed(
    committee_client: TestClient, method: str, path: str, body: dict[str, object] | None
):
    assert committee_client.request(method, path, json=body).status_code == 422
