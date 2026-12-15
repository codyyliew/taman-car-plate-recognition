from device_keys import gate_with_devices
from fastapi.testclient import TestClient
from sign_in import add_user, login
from sqlalchemy import Engine
from test_events import send_event


def flagged_event_id(client: TestClient, engine: Engine) -> int:
    gate = gate_with_devices(client, engine)
    send_event(client, gate.keys[0], {"plate_read": "WXYI23", "match_rule": "look_alike"})
    [flagged] = client.get("/events", params={"needs_review": "true"}).json()
    return flagged["id"]


def review(client: TestClient, event_id: int, body: dict[str, str]) -> dict[str, object]:
    response = client.post(f"/events/{event_id}/review", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_confirming_clears_the_flag_and_stores_the_reviewer(
    client: TestClient, migrated_database: Engine
):
    event_id = flagged_event_id(client, migrated_database)
    reviewed = review(client, event_id, {"outcome": "confirmed"})
    assert reviewed["needs_review"] is False
    assert reviewed["review_outcome"] == "confirmed"
    assert reviewed["reviewed_plate"] is None
    assert reviewed["reviewed_by"] == client.get("/auth/me").json()["id"]
    assert reviewed["reviewed_at"] is not None
    assert client.get("/events", params={"needs_review": "true"}).json() == []


def test_correcting_stores_the_true_plate_normalised_and_audits_it(
    client: TestClient, migrated_database: Engine
):
    event_id = flagged_event_id(client, migrated_database)
    reviewed = review(client, event_id, {"outcome": "corrected", "plate": "wxy-1z3"})
    assert reviewed["reviewed_plate"] == "WXY1Z3"
    [entry] = client.get(
        "/audit-log", params={"entity_type": "events", "entity_id": str(event_id)}
    ).json()
    assert entry["action"] == "update"
    assert entry["actor_user_id"] == reviewed["reviewed_by"]
    assert entry["before"]["needs_review"] is True
    assert entry["before"]["review_outcome"] is None
    assert entry["after"]["needs_review"] is False
    assert entry["after"]["review_outcome"] == "corrected"
    assert entry["after"]["reviewed_plate"] == "WXY1Z3"


def test_an_event_is_reviewed_only_once_and_only_when_flagged(
    client: TestClient, migrated_database: Engine
):
    event_id = flagged_event_id(client, migrated_database)
    review(client, event_id, {"outcome": "confirmed"})
    again = client.post(f"/events/{event_id}/review", json={"outcome": "confirmed"})
    assert again.status_code == 409
    missing = client.post(f"/events/{event_id + 1000}/review", json={"outcome": "confirmed"})
    assert missing.status_code == 404


def test_malformed_reviews_are_refused(client: TestClient, migrated_database: Engine):
    event_id = flagged_event_id(client, migrated_database)
    for body in (
        {"outcome": "corrected"},
        {"outcome": "corrected", "plate": "!!"},
        {"outcome": "confirmed", "plate": "WXY123"},
        {"outcome": "maybe"},
    ):
        assert client.post(f"/events/{event_id}/review", json=body).status_code == 422
    [still_flagged] = client.get("/events", params={"needs_review": "true"}).json()
    assert still_flagged["id"] == event_id


def test_guards_cannot_review(client: TestClient, migrated_database: Engine):
    event_id = flagged_event_id(client, migrated_database)
    client.post("/auth/logout")
    add_user(migrated_database, "guard@example.test", "guard")
    assert login(client, "guard@example.test") == 200
    refused = client.post(f"/events/{event_id}/review", json={"outcome": "confirmed"})
    assert refused.status_code == 403
