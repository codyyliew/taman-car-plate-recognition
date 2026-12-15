import base64
import uuid
from dataclasses import dataclass

from device_keys import as_device, gate_with_devices
from fastapi.testclient import TestClient
from sign_in import add_user, login
from sqlalchemy import Engine

JPEG = b"\xff\xd8\xff\xe0generated-test-bytes"


@dataclass
class SeededEvents:
    committee: TestClient
    front_gate_id: int
    back_gate_id: int


def send_event(client: TestClient, key: str, overrides: dict[str, object]) -> None:
    event = {
        "event_id": str(uuid.uuid4()),
        "occurred_at": "2026-12-01T08:00:00+00:00",
        "decision": "open",
        "plate_read": "WXY123",
        **overrides,
    }
    assert client.post("/device/events", json=event, headers=as_device(key)).status_code == 201


def seed_events(client: TestClient, engine: Engine) -> SeededEvents:
    front = gate_with_devices(client, engine)
    back_gate = front.committee.post("/gates", json={"name": "Back", "type": "visitor"}).json()
    back_key = front.committee.post(
        "/gate-devices", json={"gate_id": back_gate["id"], "name": "Back camera"}
    ).json()["key"]
    snapshot = base64.b64encode(JPEG).decode()
    send_event(client, front.keys[0], {"snapshot_jpeg": snapshot})
    send_event(client, front.keys[0], {"occurred_at": "2026-12-02T08:00:00+00:00"})
    send_event(
        client,
        back_key,
        {"occurred_at": "2026-12-03T08:00:00+00:00", "decision": "alert", "plate_read": "ABC 1"},
    )
    return SeededEvents(front.committee, front.gate_id, back_gate["id"])


def listed_days(committee: TestClient, params: dict[str, str | int]) -> list[str]:
    response = committee.get("/events", params=params)
    assert response.status_code == 200
    return [event["occurred_at"][:10] for event in response.json()]


def test_events_are_listed_newest_first_with_signed_snapshot_urls(
    client: TestClient, migrated_database: Engine
):
    seeded = seed_events(client, migrated_database)
    events = seeded.committee.get("/events").json()
    assert [event["occurred_at"][:10] for event in events] == [
        "2026-12-03",
        "2026-12-02",
        "2026-12-01",
    ]
    oldest = events[-1]
    assert oldest["snapshot_url"].startswith("https://signed.test/events/gate-devices/")
    assert oldest["snapshot_url"].endswith("?expires-in=300")
    assert events[0]["snapshot_url"] is None
    assert "snapshot_key" not in oldest


def test_events_are_filtered_by_gate_decision_plate_and_date_range(
    client: TestClient, migrated_database: Engine
):
    seeded = seed_events(client, migrated_database)
    committee = seeded.committee
    assert listed_days(committee, {"gate_id": seeded.front_gate_id}) == [
        "2026-12-02",
        "2026-12-01",
    ]
    assert listed_days(committee, {"decision": "alert"}) == ["2026-12-03"]
    assert listed_days(committee, {"plate": "abc-1"}) == ["2026-12-03"]
    date_range = {
        "occurred_from": "2026-12-02T00:00:00+00:00",
        "occurred_before": "2026-12-03T00:00:00+00:00",
    }
    assert listed_days(committee, date_range) == ["2026-12-02"]
    assert listed_days(committee, {"limit": 1, "offset": 1}) == ["2026-12-02"]
    assert listed_days(committee, {"offset": 2**63 - 1}) == []


def test_invalid_event_filters_are_refused(client: TestClient, migrated_database: Engine):
    seeded = seed_events(client, migrated_database)
    for params in (
        {"plate": "!!"},
        {"decision": "maybe"},
        {"occurred_from": "2026-12-02T00:00:00"},
        {"limit": 501},
        {"offset": 2**63},
        {"offset": 99999999999999999999},
    ):
        assert seeded.committee.get("/events", params=params).status_code == 422


def test_events_and_snapshots_are_for_the_committee_only(
    client: TestClient, migrated_database: Engine
):
    gate = gate_with_devices(client, migrated_database)
    send_event(client, gate.keys[0], {"snapshot_jpeg": base64.b64encode(JPEG).decode()})
    client.post("/auth/logout")
    assert client.get("/events").status_code == 401
    assert client.get("/events", headers=as_device(gate.keys[0])).status_code == 401
    add_user(migrated_database, "guard@example.test", "guard")
    assert login(client, "guard@example.test") == 200
    assert client.get("/events").status_code == 403


def seed_look_alike_events(client: TestClient, engine: Engine) -> TestClient:
    gate = gate_with_devices(client, engine)
    for day, decision, match_rule in [
        ("01", "open", "look_alike"),
        ("02", "open", "exact"),
        ("03", "alert", "look_alike"),
        ("04", "alert", "no_match"),
    ]:
        send_event(
            client,
            gate.keys[0],
            {
                "occurred_at": f"2026-12-{day}T08:00:00+00:00",
                "decision": decision,
                "match_rule": match_rule,
            },
        )
    return gate.committee


def test_only_look_alike_openings_are_flagged_and_listed_for_review(
    client: TestClient, migrated_database: Engine
):
    committee = seed_look_alike_events(client, migrated_database)
    assert listed_days(committee, {"needs_review": "true"}) == ["2026-12-01"]
    assert listed_days(committee, {"needs_review": "false"}) == [
        "2026-12-04",
        "2026-12-03",
        "2026-12-02",
    ]
    [flagged] = committee.get("/events", params={"needs_review": "true"}).json()
    assert flagged["needs_review"] is True
    assert flagged["review_outcome"] is None
    assert flagged["reviewed_at"] is None
