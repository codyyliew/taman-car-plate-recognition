import json
import threading
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx
import pytest
from device_keys import gate_with_devices
from fake_snapshots import FakeSnapshotStore
from fastapi.testclient import TestClient
from live_server import serving
from sign_in import PASSWORD, add_user, signed_in_as
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from backend.alerts import alerts_after
from backend.api import create_app
from backend.device_events import DeviceEvent, insert_event
from backend.schema import GateDevice

STREAM_TIMEOUT = httpx.Timeout(10.0)


@dataclass
class StreamedEvent:
    id: str = ""
    event: str = ""
    data: list[str] = field(default_factory=list)


@dataclass
class AlertSite:
    base_url: str
    engine: Engine
    device_key: str


def signed_in(site: AlertSite, role: str) -> httpx.Client:
    email = f"{role}-{uuid.uuid4().hex}@example.test"
    add_user(site.engine, email, role)
    client = httpx.Client(base_url=site.base_url, timeout=STREAM_TIMEOUT)
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    return client


def register_device(base_url: str, engine: Engine) -> str:
    committee = signed_in(AlertSite(base_url, engine, ""), "committee")
    gate = committee.post("/gates", json={"name": "Visitor", "type": "visitor"}).json()
    device = committee.post("/gate-devices", json={"gate_id": gate["id"], "name": "Camera"})
    return device.json()["key"]


@pytest.fixture
def site(migrated_database: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[AlertSite]:
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    with serving(create_app(FakeSnapshotStore())) as base_url:
        yield AlertSite(base_url, migrated_database, register_device(base_url, migrated_database))


def send_event(site: AlertSite, decision: str, plate_read: str) -> int:
    event = {
        "event_id": str(uuid.uuid4()),
        "occurred_at": "2026-12-15T08:00:00+00:00",
        "decision": decision,
        "plate_read": plate_read,
    }
    headers = {"Authorization": f"Bearer {site.device_key}"}
    response = httpx.post(f"{site.base_url}/device/events", json=event, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def next_event(lines: Iterator[str]) -> StreamedEvent:
    event = StreamedEvent()
    for line in lines:
        if line == "" and event.data:
            return event
        name, _, value = line.partition(": ")
        if name == "data":
            event.data.append(value)
        elif name in ("id", "event"):
            setattr(event, name, value)
    raise EOFError("stream ended before an event arrived")


def next_alert(lines: Iterator[str]) -> StreamedEvent:
    event = next_event(lines)
    while event.event != "alert":
        event = next_event(lines)
    return event


def plate_of(alert: StreamedEvent) -> str:
    return json.loads("\n".join(alert.data))["plate_read"]


def test_guard_sees_new_alerts_but_not_earlier_alerts_or_other_decisions(site: AlertSite):
    send_event(site, "alert", "OLD 1")
    guard = signed_in(site, "guard")
    with guard.stream("GET", "/alerts/stream") as stream:
        assert stream.status_code == 200
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.iter_lines()
        send_event(site, "open", "WXY 123")
        send_event(site, "log", "WXY 123")
        alert_id = send_event(site, "alert", "ABC 1")
        alert = next_alert(lines)
    assert (alert.event, alert.id, plate_of(alert)) == ("alert", str(alert_id), "ABC 1")


def test_alerts_missed_during_a_disconnect_are_delivered_on_reconnect(site: AlertSite):
    guard = signed_in(site, "guard")
    with guard.stream("GET", "/alerts/stream") as stream:
        lines = stream.iter_lines()
        send_event(site, "alert", "SEEN 1")
        last_seen = next_alert(lines)
    missed_ids = [send_event(site, "alert", plate) for plate in ("MISS 1", "MISS 2")]
    resume = {"Last-Event-ID": last_seen.id}
    with guard.stream("GET", "/alerts/stream", headers=resume) as stream:
        lines = stream.iter_lines()
        delivered = [next_alert(lines), next_alert(lines)]
    assert [alert.id for alert in delivered] == [str(missed) for missed in missed_ids]
    assert [plate_of(alert) for alert in delivered] == ["MISS 1", "MISS 2"]


def test_an_alert_raised_before_the_first_alert_arrives_is_delivered_on_reconnect(
    site: AlertSite,
):
    guard = signed_in(site, "guard")
    with guard.stream("GET", "/alerts/stream") as stream:
        ready = next_event(stream.iter_lines())
    missed_id = send_event(site, "alert", "MISS 1")
    resume = {"Last-Event-ID": ready.id}
    with guard.stream("GET", "/alerts/stream", headers=resume) as stream:
        delivered = next_alert(stream.iter_lines())
    assert ready.event == "ready"
    assert (delivered.id, plate_of(delivered)) == (str(missed_id), "MISS 1")


def test_committee_can_resume_the_stream_too(site: AlertSite):
    alert_id = send_event(site, "alert", "ABC 1")
    committee = signed_in(site, "committee")
    resume = {"Last-Event-ID": str(alert_id - 1)}
    with committee.stream("GET", "/alerts/stream", headers=resume) as stream:
        assert next_alert(stream.iter_lines()).id == str(alert_id)


def test_the_stream_ends_when_the_session_is_signed_out(site: AlertSite):
    guard = signed_in(site, "guard")
    with guard.stream("GET", "/alerts/stream") as stream:
        lines = stream.iter_lines()
        assert guard.post("/auth/logout").status_code == 204
        send_event(site, "alert", "ABC 1")
        with pytest.raises(EOFError):
            next_alert(lines)


def test_the_stream_refuses_anyone_not_signed_in(site: AlertSite):
    response = httpx.get(f"{site.base_url}/alerts/stream", timeout=STREAM_TIMEOUT)
    assert response.status_code == 401


@pytest.mark.parametrize("last_event_id", ["latest", "-1", "99999999999999999999"])
def test_an_invalid_last_event_id_is_refused(site: AlertSite, last_event_id: str):
    guard = signed_in(site, "guard")
    response = guard.get("/alerts/stream", headers={"Last-Event-ID": last_event_id})
    assert response.status_code == 422


def insert_alert(database: Session) -> int:
    device = database.scalars(select(GateDevice)).one()
    alert = DeviceEvent(event_id=uuid.uuid4(), occurred_at="2026-12-15T08:00:00Z", decision="alert")
    inserted_id = insert_event(database, device, alert, None)
    assert inserted_id is not None
    return inserted_id


def commit_alert(engine: Engine, inserted_ids: list[int]) -> None:
    with Session(engine) as database:
        inserted_ids.append(insert_alert(database))
        database.commit()


def test_an_alert_committed_after_a_later_inserted_one_is_still_delivered(
    client: TestClient, migrated_database: Engine
):
    gate_with_devices(client, migrated_database)
    token = signed_in_as(client, migrated_database, "guard").cookies["session"]
    later_ids: list[int] = []
    later = threading.Thread(target=commit_alert, args=(migrated_database, later_ids))
    with Session(migrated_database) as first:
        first_id = insert_alert(first)
        later.start()
        later.join(timeout=1)
        delivered = alerts_after(migrated_database, token, 0)
        first.commit()
    later.join()
    last_seen_id = max((alert.id for alert in delivered), default=0)
    delivered += alerts_after(migrated_database, token, last_seen_id)
    assert sorted(alert.id for alert in delivered) == sorted([first_id, *later_ids])
