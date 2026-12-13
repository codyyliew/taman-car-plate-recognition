import uuid
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from backend.schema import Event, Gate, GateDevice, Vehicle


def create_household(client: TestClient, unit: str = "No. 12, Jalan Taman 3") -> int:
    response = client.post("/households", json={"unit": unit, "contact_name": "Aminah"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_vehicle(client: TestClient, household_id: int, plate: str) -> httpx.Response:
    return client.post("/vehicles", json={"household_id": household_id, "plate": plate})


def test_household_crud_round_trip(committee_client: TestClient):
    household_id = create_household(committee_client)
    replaced = committee_client.put(
        f"/households/{household_id}",
        json={"unit": " No. 14 ", "contact_name": "Ravi", "contact_phone": "+60 12-345 6789"},
    )
    assert replaced.json() == {
        "id": household_id,
        "unit": "No. 14",
        "contact_name": "Ravi",
        "contact_phone": "+60 12-345 6789",
    }
    assert [h["unit"] for h in committee_client.get("/households").json()] == ["No. 14"]
    assert committee_client.delete(f"/households/{household_id}").status_code == 204
    assert committee_client.get(f"/households/{household_id}").status_code == 404


def test_duplicate_unit_is_rejected(committee_client: TestClient):
    create_household(committee_client, "A-1-1")
    response = committee_client.post("/households", json={"unit": "A-1-1"})
    assert response.status_code == 409


def test_vehicle_plate_is_normalised_on_save(committee_client: TestClient):
    household_id = create_household(committee_client)
    response = create_vehicle(committee_client, household_id, " wxy-1234 ")
    assert response.status_code == 201
    assert response.json()["plate"] == "wxy-1234"
    assert response.json()["plate_normalised"] == "WXY1234"
    assert response.json()["is_active"] is True


@pytest.mark.parametrize("same_plate", ["WXY 1234", "wxy1234", "W.X.Y 12 34"])
def test_duplicate_plate_is_rejected_with_a_clear_error(
    committee_client: TestClient, same_plate: str
):
    household_id = create_household(committee_client)
    assert create_vehicle(committee_client, household_id, "WXY1234").status_code == 201
    other_household = create_household(committee_client, "B-2-2")
    response = create_vehicle(committee_client, other_household, same_plate)
    assert response.status_code == 409
    assert response.json() == {"detail": "this plate is already registered"}


def test_changing_a_plate_onto_another_vehicles_plate_is_rejected(committee_client: TestClient):
    household_id = create_household(committee_client)
    create_vehicle(committee_client, household_id, "AAA1")
    second = create_vehicle(committee_client, household_id, "BBB2").json()["id"]
    response = committee_client.put(
        f"/vehicles/{second}", json={"household_id": household_id, "plate": "aaa 1"}
    )
    assert response.status_code == 409
    assert committee_client.get(f"/vehicles/{second}").json()["plate_normalised"] == "BBB2"


@pytest.mark.parametrize("plate", ["", "   ", "-./", "WXY 中", "A" * 21, "WXY\x001"])
def test_invalid_plate_is_refused(committee_client: TestClient, plate: str):
    household_id = create_household(committee_client)
    assert create_vehicle(committee_client, household_id, plate).status_code == 422


def test_vehicle_for_unknown_household_is_not_found(committee_client: TestClient):
    assert create_vehicle(committee_client, 999, "WXY1234").status_code == 404


def test_vehicle_can_be_deactivated_and_listed_by_household(committee_client: TestClient):
    first = create_household(committee_client, "A")
    second = create_household(committee_client, "B")
    vehicle_id = create_vehicle(committee_client, first, "AAA1").json()["id"]
    create_vehicle(committee_client, second, "BBB2")
    committee_client.put(
        f"/vehicles/{vehicle_id}", json={"household_id": first, "plate": "AAA1", "is_active": False}
    )
    listed = committee_client.get("/vehicles", params={"household_id": first}).json()
    assert [(v["plate_normalised"], v["is_active"]) for v in listed] == [("AAA1", False)]


def test_household_with_vehicles_cannot_be_deleted(committee_client: TestClient):
    household_id = create_household(committee_client)
    vehicle_id = create_vehicle(committee_client, household_id, "AAA1").json()["id"]
    assert committee_client.delete(f"/households/{household_id}").status_code == 409
    assert committee_client.delete(f"/vehicles/{vehicle_id}").status_code == 204
    assert committee_client.delete(f"/households/{household_id}").status_code == 204


def test_vehicle_with_gate_events_cannot_be_deleted(
    committee_client: TestClient, migrated_database: Engine
):
    household_id = create_household(committee_client)
    vehicle_id = create_vehicle(committee_client, household_id, "AAA1").json()["id"]
    record_open_event(migrated_database, vehicle_id)
    assert committee_client.delete(f"/vehicles/{vehicle_id}").status_code == 409
    with Session(migrated_database) as database:
        assert database.scalar(select(Vehicle.id)) == vehicle_id


def record_open_event(engine: Engine, vehicle_id: int) -> None:
    with Session(engine) as database:
        gate = Gate(name="Main", type="resident")
        database.add(gate)
        database.flush()
        device = GateDevice(gate_id=gate.id, name="Laptop", key_hash="x")
        database.add(device)
        database.flush()
        database.add(
            Event(
                device_event_id=uuid.uuid4(),
                gate_id=gate.id,
                gate_device_id=device.id,
                occurred_at=datetime.now(UTC),
                decision="open",
                matched_vehicle_id=vehicle_id,
            )
        )
        database.commit()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", f"/households/{2**63}", None),
        ("PUT", f"/households/{2**63}", {"unit": "A"}),
        ("DELETE", f"/vehicles/{2**63}", None),
        ("GET", f"/vehicles?household_id={2**63}", None),
        ("POST", "/vehicles", {"household_id": 2**63, "plate": "WXY1"}),
        ("GET", "/vehicles/0", None),
    ],
)
def test_out_of_range_id_is_refused_not_crashed(
    committee_client: TestClient, method: str, path: str, body: dict[str, object] | None
):
    assert committee_client.request(method, path, json=body).status_code == 422


def test_blank_contact_is_stored_as_missing(committee_client: TestClient):
    response = committee_client.post(
        "/households", json={"unit": "A", "contact_name": "  ", "contact_phone": ""}
    )
    assert response.json()["contact_name"] is None
    assert response.json()["contact_phone"] is None


def test_multi_line_household_text_is_refused(committee_client: TestClient):
    response = committee_client.post("/households", json={"unit": "A\n1"})
    assert response.status_code == 422
