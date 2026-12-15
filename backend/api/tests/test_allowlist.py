from dataclasses import dataclass

from fastapi.testclient import TestClient
from httpx import Response
from sign_in import signed_in_as
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from backend.schema import Household, Vehicle


@dataclass
class IssuedKey:
    committee: TestClient
    device_id: int
    key: str


def issue_device_key(client: TestClient, engine: Engine) -> IssuedKey:
    committee = signed_in_as(client, engine, "committee")
    gate_id = committee.post("/gates", json={"name": "Front", "type": "resident"}).json()["id"]
    issued = committee.post("/gate-devices", json={"gate_id": gate_id, "name": "Camera"}).json()
    return IssuedKey(committee, issued["device"]["id"], issued["key"])


def add_vehicles(engine: Engine, plates: dict[str, bool]) -> None:
    with Session(engine) as database:
        household = Household(unit="A-1")
        database.add(household)
        database.flush()
        for plate, is_active in plates.items():
            database.add(
                Vehicle(
                    household_id=household.id,
                    plate=plate,
                    plate_normalised=plate,
                    is_active=is_active,
                )
            )
        database.commit()


def device_get(client: TestClient, key: str, headers: dict[str, str] | None = None) -> Response:
    return client.get(
        "/device/allowlist", headers={"Authorization": f"Bearer {key}", **(headers or {})}
    )


def test_allowlist_lists_only_active_plates_with_etag(
    client: TestClient, migrated_database: Engine
):
    issued = issue_device_key(client, migrated_database)
    add_vehicles(migrated_database, {"WXY123": True, "ABC1": True, "OLD9": False})
    response = device_get(client, issued.key)
    assert response.status_code == 200
    assert response.json()["plates"] == ["ABC1", "WXY123"]
    assert response.headers["etag"] == f'"{response.json()["version"]}"'


def test_unchanged_allowlist_returns_not_modified(client: TestClient, migrated_database: Engine):
    issued = issue_device_key(client, migrated_database)
    add_vehicles(migrated_database, {"ABC1": True})
    entity_tag = device_get(client, issued.key).headers["etag"]
    unchanged = device_get(client, issued.key, {"If-None-Match": entity_tag})
    assert unchanged.status_code == 304
    assert unchanged.content == b""
    assert unchanged.headers["etag"] == entity_tag


def test_changed_allowlist_returns_the_new_list(client: TestClient, migrated_database: Engine):
    issued = issue_device_key(client, migrated_database)
    add_vehicles(migrated_database, {"ABC1": True, "DEF2": True})
    entity_tag = device_get(client, issued.key).headers["etag"]
    with Session(migrated_database) as database:
        database.scalars(select(Vehicle).where(Vehicle.plate == "DEF2")).one().is_active = False
        database.commit()
    changed = device_get(client, issued.key, {"If-None-Match": entity_tag})
    assert changed.status_code == 200
    assert changed.json()["plates"] == ["ABC1"]
    assert changed.headers["etag"] != entity_tag


def test_revoked_device_key_is_rejected(client: TestClient, migrated_database: Engine):
    issued = issue_device_key(client, migrated_database)
    entity_tag = device_get(client, issued.key).headers["etag"]
    issued.committee.post(f"/gate-devices/{issued.device_id}/revoke")
    assert device_get(client, issued.key).status_code == 401
    assert device_get(client, issued.key, {"If-None-Match": entity_tag}).status_code == 401


def test_rotated_device_key_replaces_the_old_one(client: TestClient, migrated_database: Engine):
    issued = issue_device_key(client, migrated_database)
    rotated = issued.committee.post(f"/gate-devices/{issued.device_id}/rotate").json()
    assert device_get(client, issued.key).status_code == 401
    assert device_get(client, rotated["key"]).status_code == 200


def test_missing_or_unknown_device_key_is_rejected(client: TestClient):
    assert client.get("/device/allowlist").status_code == 401
    assert device_get(client, "made-up").status_code == 401
    basic = client.get("/device/allowlist", headers={"Authorization": "Basic abc"})
    assert basic.status_code == 401


def test_allowlist_is_not_cached_by_shared_caches(client: TestClient, migrated_database: Engine):
    issued = issue_device_key(client, migrated_database)
    response = device_get(client, issued.key)
    assert response.headers["cache-control"] == "private, no-cache"
