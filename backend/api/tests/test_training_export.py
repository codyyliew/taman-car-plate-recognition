import base64
import csv
import io

from device_keys import gate_with_devices
from fastapi.testclient import TestClient
from sign_in import add_user, login
from sqlalchemy import Engine
from test_events import JPEG, send_event


def flag_three_events(client: TestClient, engine: Engine) -> list[int]:
    gate = gate_with_devices(client, engine, gate_name="=HYPERLINK(evil)")
    snapshot = base64.b64encode(JPEG).decode()
    for day, plate_read in [("01", "WXYI23"), ("02", "=1+1"), ("03", "ABC1")]:
        send_event(
            client,
            gate.keys[0],
            {
                "occurred_at": f"2026-12-{day}T08:00:00+00:00",
                "plate_read": plate_read,
                "match_rule": "look_alike",
                "confidence": 0.95,
                "snapshot_jpeg": snapshot,
            },
        )
    send_event(client, gate.keys[0], {"match_rule": "exact"})
    flagged = client.get("/events", params={"needs_review": "true"}).json()
    return sorted(event["id"] for event in flagged)


def exported_rows(client: TestClient) -> list[dict[str, str]]:
    response = client.get("/events/training-export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    return list(csv.DictReader(io.StringIO(response.text)))


def test_export_lists_reviewed_events_in_review_order(
    client: TestClient, migrated_database: Engine
):
    first, second, unreviewed = flag_three_events(client, migrated_database)
    client.post(f"/events/{second}/review", json={"outcome": "corrected", "plate": "wxy 123"})
    client.post(f"/events/{first}/review", json={"outcome": "confirmed"})
    rows = exported_rows(client)
    assert [int(row["event_id"]) for row in rows] == [second, first]
    corrected, confirmed = rows
    assert corrected["true_plate"] == "WXY123"
    assert corrected["review_outcome"] == "corrected"
    assert corrected["match_rule"] == "look_alike"
    assert corrected["confidence"] == "0.95"
    assert corrected["occurred_at"] == "2026-12-02T08:00:00+00:00"
    assert corrected["snapshot_url"].startswith("https://signed.test/events/gate-devices/")
    assert (confirmed["plate_read"], confirmed["true_plate"]) == ("WXYI23", "")
    assert unreviewed not in [int(row["event_id"]) for row in rows]


def test_export_cells_cannot_start_a_spreadsheet_formula(
    client: TestClient, migrated_database: Engine
):
    _, formula_read, _ = flag_three_events(client, migrated_database)
    client.post(f"/events/{formula_read}/review", json={"outcome": "confirmed"})
    [row] = exported_rows(client)
    assert row["plate_read"] == "'=1+1"
    assert row["gate"] == "'=HYPERLINK(evil)"


def test_export_is_empty_until_an_event_is_reviewed(client: TestClient, migrated_database: Engine):
    flag_three_events(client, migrated_database)
    assert exported_rows(client) == []


def test_export_is_for_the_committee_only(client: TestClient, migrated_database: Engine):
    flag_three_events(client, migrated_database)
    client.post("/auth/logout")
    assert client.get("/events/training-export").status_code == 401
    add_user(migrated_database, "guard@example.test", "guard")
    assert login(client, "guard@example.test") == 200
    assert client.get("/events/training-export").status_code == 403
