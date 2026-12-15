import sqlite3
import threading
from contextlib import closing

import pytest
from events_api import FakeEventsApi, event_client_for
from outbox_events import SNAPSHOT_JPEG, make_decision
from test_allowlist_startup import wait_until

from backend.config import get_settings
from backend.events.outbox import MAX_FAILED_UPLOADS, SqliteEventOutbox, queue_decision
from backend.events.upload import EventUploader, run_event_upload
from backend.main import start_event_upload

MAX_BYTES = 10 * 1024 * 1024


@pytest.fixture
def outbox(tmp_path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", MAX_BYTES)


@pytest.fixture
def api() -> FakeEventsApi:
    return FakeEventsApi()


@pytest.fixture
def uploader(outbox, api) -> EventUploader:
    return EventUploader(outbox, event_client_for(api))


def test_events_created_offline_reach_the_admin_log_once_after_reconnect(outbox, api, uploader):
    api.is_reachable = False
    event_ids = [str(queue_decision(outbox, make_decision(plate))) for plate in ("ABC1", "WXY2")]
    uploader.upload_pending()
    uploader.upload_pending()
    assert api.admin_log == {}

    api.is_reachable = True
    uploader.upload_pending()
    uploader.upload_pending()

    assert list(api.admin_log) == event_ids
    assert api.snapshots == dict.fromkeys(event_ids, SNAPSHOT_JPEG)
    assert outbox.oldest() is None


def test_events_queued_before_a_restart_upload_after_it(tmp_path, outbox, api):
    api.is_reachable = False
    event_id = str(queue_decision(outbox, make_decision()))
    api.is_reachable = True

    reopened = SqliteEventOutbox(tmp_path / "outbox.sqlite3", MAX_BYTES)
    EventUploader(reopened, event_client_for(api)).upload_pending()

    assert list(api.admin_log) == [event_id]


def test_a_retry_after_a_lost_response_does_not_duplicate_the_event(outbox, api, uploader):
    event_id = str(queue_decision(outbox, make_decision()))
    api.loses_responses = True
    uploader.upload_pending()
    api.loses_responses = False

    uploader.upload_pending()

    assert api.received_event_ids == [event_id, event_id]
    assert list(api.admin_log) == [event_id]
    assert outbox.oldest() is None


def test_an_event_the_api_refuses_for_good_does_not_hold_up_later_events(outbox, api, uploader):
    api.refused_plates = {"BAD1"}
    queue_decision(outbox, make_decision("BAD1"))
    later = str(queue_decision(outbox, make_decision("WXY2")))

    uploader.upload_pending()

    assert list(api.admin_log) == [later]
    assert outbox.oldest() is None


@pytest.mark.parametrize("status", [400, 404, 405, 409, 413, 500])
def test_an_event_refused_without_a_validation_error_stays_queued(outbox, api, uploader, status):
    api.refused_plates = {"WXY1"}
    api.refusal_status = status
    event_id = str(queue_decision(outbox, make_decision("WXY1")))

    uploader.upload_pending()
    api.refused_plates = set()
    uploader.upload_pending()

    assert list(api.admin_log) == [event_id]


def queued_row_count(path) -> int:
    with closing(sqlite3.connect(path)) as connection:
        (count,) = connection.execute("SELECT COUNT(*) FROM pending_events").fetchone()
    return count


@pytest.mark.parametrize(
    "corruption",
    [
        "UPDATE pending_events SET event = 'not json'",
        "UPDATE pending_events SET event = CAST(X'ff7b7d' AS TEXT)",
        "UPDATE pending_events SET snapshot_jpeg = 'notbytes'",
    ],
    ids=["invalid-json", "invalid-utf8-event", "text-snapshot"],
)
def test_an_unreadable_queued_event_is_kept_aside_and_later_events_upload(
    tmp_path, outbox, api, uploader, corruption
):
    queue_decision(outbox, make_decision("ABC1"))
    with closing(sqlite3.connect(tmp_path / "outbox.sqlite3")) as connection, connection:
        connection.execute(corruption)
    later = str(queue_decision(outbox, make_decision("WXY2")))

    uploader.upload_pending()

    assert list(api.admin_log) == [later]
    assert outbox.oldest() is None
    assert queued_row_count(tmp_path / "outbox.sqlite3") == 1


def test_an_event_the_api_keeps_failing_moves_behind_later_events_until_it_uploads(
    outbox, api, uploader
):
    api.refused_plates = {"STUCK1"}
    api.refusal_status = 500
    stuck = str(queue_decision(outbox, make_decision("STUCK1")))
    later = str(queue_decision(outbox, make_decision("WXY2")))

    for _ in range(MAX_FAILED_UPLOADS + 1):
        uploader.upload_pending()
    assert list(api.admin_log) == [later]

    api.refused_plates = set()
    uploader.upload_pending()

    assert list(api.admin_log) == [later, stuck]
    assert outbox.oldest() is None


def test_events_stay_queued_while_the_device_key_is_refused(outbox, api):
    event_id = str(queue_decision(outbox, make_decision()))
    EventUploader(outbox, event_client_for(api, device_key="wrong")).upload_pending()
    assert api.admin_log == {}

    EventUploader(outbox, event_client_for(api)).upload_pending()

    assert list(api.admin_log) == [event_id]


def test_the_background_upload_sends_a_new_event_without_waiting_for_the_retry(outbox, api):
    stop = threading.Event()
    uploader = EventUploader(outbox, event_client_for(api))
    worker = threading.Thread(target=run_event_upload, args=(uploader, outbox, stop, 60.0))
    worker.start()

    event_id = str(queue_decision(outbox, make_decision()))
    is_uploaded = wait_until(lambda: event_id in api.admin_log)
    stop.set()
    queue_decision(outbox, make_decision())
    worker.join(timeout=5)

    assert is_uploaded
    assert not worker.is_alive()


def test_startup_uploads_events_left_queued_by_the_last_run(service_environment, tmp_path, api):
    path = tmp_path / "outbox.sqlite3"
    service_environment.setenv("EVENT_OUTBOX_PATH", str(path))
    event_id = str(queue_decision(SqliteEventOutbox(path, MAX_BYTES), make_decision()))
    stop = threading.Event()

    start_event_upload(get_settings(), event_client_for(api), stop)
    is_uploaded = wait_until(lambda: event_id in api.admin_log)
    stop.set()

    assert is_uploaded
