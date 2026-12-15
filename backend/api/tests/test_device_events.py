import base64
import uuid

from device_keys import as_device, gate_with_devices
from fake_snapshots import FakeSnapshotStore
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from backend.device_events import EVENT_BODY_MAX_BYTES, SNAPSHOT_MAX_BYTES
from backend.schema import Event

JPEG = b"\xff\xd8\xff\xe0generated-test-bytes"
OTHER_JPEG = b"\xff\xd8\xff\xe0other-generated-bytes"


def device_event(event_id: uuid.UUID, snapshot: bytes | None = JPEG) -> dict[str, object]:
    return {
        "event_id": str(event_id),
        "occurred_at": "2026-12-01T08:30:00+08:00",
        "decision": "open",
        "plate_read": "wxy 123",
        "confidence": 0.97,
        "match_rule": "exact",
        "snapshot_jpeg": None if snapshot is None else base64.b64encode(snapshot).decode(),
    }


def stored_events(engine: Engine) -> list[Event]:
    with Session(engine) as database:
        return list(database.scalars(select(Event).order_by(Event.id)))


def event_count(engine: Engine) -> int:
    with Session(engine) as database:
        return database.scalar(select(func.count()).select_from(Event)) or 0


def test_event_is_stored_for_the_device_gate_with_its_snapshot(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database)
    event_id = uuid.uuid4()
    response = client.post(
        "/device/events", json=device_event(event_id), headers=as_device(gate.keys[0])
    )
    assert response.status_code == 201
    [stored] = stored_events(migrated_database)
    assert response.json() == {"id": stored.id, "event_id": str(event_id)}
    assert stored.gate_id == gate.gate_id
    assert stored.plate_normalised == "WXY123"
    assert snapshot_store.saved == {stored.snapshot_key: JPEG}


def test_resending_the_same_event_id_does_not_duplicate(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database)
    event_id = uuid.uuid4()
    headers = as_device(gate.keys[0])
    first = client.post("/device/events", json=device_event(event_id), headers=headers)
    resent = client.post("/device/events", json=device_event(event_id, OTHER_JPEG), headers=headers)
    assert resent.status_code == 200
    assert resent.json() == first.json()
    assert event_count(migrated_database) == 1
    assert list(snapshot_store.saved.values()) == [JPEG]


def test_event_id_sent_by_another_device_is_refused_without_touching_the_snapshot(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database, device_count=2)
    event_id = uuid.uuid4()
    client.post("/device/events", json=device_event(event_id), headers=as_device(gate.keys[0]))
    stolen = client.post(
        "/device/events", json=device_event(event_id, OTHER_JPEG), headers=as_device(gate.keys[1])
    )
    assert stolen.status_code == 409
    assert event_count(migrated_database) == 1
    assert list(snapshot_store.saved.values()) == [JPEG]


def test_event_inserted_by_a_concurrent_request_is_not_duplicated(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database)
    event_id = uuid.uuid4()
    headers = as_device(gate.keys[0])
    snapshot_store.before_save = lambda: client.post(
        "/device/events", json=device_event(event_id, snapshot=None), headers=headers
    )
    raced = client.post("/device/events", json=device_event(event_id), headers=headers)
    assert raced.status_code == 200
    assert event_count(migrated_database) == 1
    assert snapshot_store.saved == {}


def send_once_before_the_next_save(
    client: TestClient, snapshot_store: FakeSnapshotStore, key: str, event: dict[str, object]
) -> None:
    def send_once() -> None:
        snapshot_store.before_save = lambda: None
        client.post("/device/events", json=event, headers=as_device(key))

    snapshot_store.before_save = send_once


def test_request_losing_a_snapshot_race_keeps_the_winning_snapshot(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database)
    event_id = uuid.uuid4()
    send_once_before_the_next_save(client, snapshot_store, gate.keys[0], device_event(event_id))
    lost = client.post(
        "/device/events", json=device_event(event_id, OTHER_JPEG), headers=as_device(gate.keys[0])
    )
    assert lost.status_code == 200
    [stored] = stored_events(migrated_database)
    assert snapshot_store.saved == {stored.snapshot_key: JPEG}


def test_request_losing_a_race_to_another_device_leaves_no_snapshot(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database, device_count=2)
    event_id = uuid.uuid4()
    winner = device_event(event_id, snapshot=None)
    send_once_before_the_next_save(client, snapshot_store, gate.keys[0], winner)
    lost = client.post(
        "/device/events", json=device_event(event_id), headers=as_device(gate.keys[1])
    )
    assert lost.status_code == 409
    assert event_count(migrated_database) == 1
    assert snapshot_store.saved == {}


def test_event_without_a_valid_device_key_is_refused(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    gate = gate_with_devices(client, migrated_database)
    devices = gate.committee.get("/gate-devices").json()
    gate.committee.post(f"/gate-devices/{devices[0]['id']}/revoke")
    for headers in ({}, as_device("made-up"), as_device(gate.keys[0])):
        response = client.post("/device/events", json=device_event(uuid.uuid4()), headers=headers)
        assert response.status_code == 401
    assert event_count(migrated_database) == 0
    assert snapshot_store.saved == {}


def test_invalid_event_is_refused_before_anything_is_stored(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    headers = as_device(gate_with_devices(client, migrated_database).keys[0])
    not_jpeg = device_event(uuid.uuid4(), b"GIF89a-generated")
    naive_time = {**device_event(uuid.uuid4()), "occurred_at": "2026-12-01T08:30:00"}
    out_of_range = {**device_event(uuid.uuid4()), "confidence": 1.5}
    for body in (not_jpeg, naive_time, out_of_range):
        assert client.post("/device/events", json=body, headers=headers).status_code == 422
    assert event_count(migrated_database) == 0
    assert snapshot_store.saved == {}


def test_unreadable_plate_is_stored_without_a_normalised_plate(
    client: TestClient, migrated_database: Engine
):
    headers = as_device(gate_with_devices(client, migrated_database).keys[0])
    unreadable = {**device_event(uuid.uuid4(), snapshot=None), "plate_read": "??"}
    unreadable["decision"] = "alert"
    assert client.post("/device/events", json=unreadable, headers=headers).status_code == 201
    [stored] = stored_events(migrated_database)
    assert (stored.plate_read, stored.plate_normalised, stored.snapshot_key) == ("??", None, None)


def oversized_body() -> bytes:
    return b'{"snapshot_jpeg": "' + b"A" * EVENT_BODY_MAX_BYTES + b'"}'


def test_oversized_body_is_refused_before_authentication(
    client: TestClient, migrated_database: Engine
):
    body = oversized_body()
    sized = client.post("/device/events", content=body)
    chunked = client.post("/device/events", content=iter([body[:1024], body[1024:]]))
    assert (sized.status_code, chunked.status_code) == (413, 413)
    assert event_count(migrated_database) == 0


def test_largest_snapshot_still_fits_the_body_limit(
    client: TestClient, migrated_database: Engine, snapshot_store: FakeSnapshotStore
):
    headers = as_device(gate_with_devices(client, migrated_database).keys[0])
    largest = JPEG.ljust(SNAPSHOT_MAX_BYTES, b"\0")
    response = client.post(
        "/device/events", json=device_event(uuid.uuid4(), largest), headers=headers
    )
    assert response.status_code == 201
    assert list(snapshot_store.saved.values()) == [largest]


def test_any_plate_read_that_fits_is_stored_so_its_alert_is_kept(
    client: TestClient, migrated_database: Engine
):
    headers = as_device(gate_with_devices(client, migrated_database).keys[0])
    reads = ["", "   ", "AB\tC1\x00", "ABC 123 DEF 456 GHI7"]
    for plate_read in reads:
        event = {**device_event(uuid.uuid4(), snapshot=None), "plate_read": plate_read}
        event["decision"] = "alert"
        assert client.post("/device/events", json=event, headers=headers).status_code == 201
    assert [(e.plate_read, e.plate_normalised) for e in stored_events(migrated_database)] == [
        ("", None),
        ("   ", None),
        ("ABC1", "ABC1"),
        ("ABC 123 DEF 456 GHI7", "ABC123DEF456GHI7"),
    ]
