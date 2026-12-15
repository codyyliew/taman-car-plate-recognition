import sqlite3
import statistics
import time
from contextlib import closing
from uuid import UUID

from events_api import FakeEventsApi, event_client_for
from outbox_events import make_decision

from backend.events.outbound import event_from_decision
from backend.events.outbox import MAX_FAILED_UPLOADS, SqliteEventOutbox
from backend.events.upload import EventUploader

QUEUE_DEPTH = 10_000
SAMPLE_SIZE = 100
SNAPSHOT_JPEG = b"\xff\xd8\xff" + b"0" * 3000
ROOMY_MAX_BYTES = 200 * 1024 * 1024
MAX_ADD_SECONDS = 0.005
MAX_DRAIN_SECONDS = 10.0
PARKED_ROW_IDS = (10, 5_000, 9_000)


def queue_events(outbox: SqliteEventOutbox, count: int) -> list[float]:
    add_seconds: list[float] = []
    for index in range(count):
        event = event_from_decision(make_decision(f"WXY{index}"), make_event_id(index))
        started = time.perf_counter()
        outbox.add(event, SNAPSHOT_JPEG)
        add_seconds.append(time.perf_counter() - started)
    return add_seconds


def make_event_id(index: int) -> UUID:
    return UUID(int=index + 1)


def park_rows(path, row_ids: tuple[int, ...]) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executemany(
            "UPDATE pending_events SET failed_uploads = ? WHERE id = ?",
            [(MAX_FAILED_UPLOADS, row_id) for row_id in row_ids],
        )


def test_adding_an_event_does_not_slow_down_as_the_queue_grows(tmp_path):
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)

    add_seconds = queue_events(outbox, QUEUE_DEPTH)

    first = statistics.median(add_seconds[:SAMPLE_SIZE])
    last = statistics.median(add_seconds[-SAMPLE_SIZE:])
    assert last <= 2 * max(first, 0.0005)
    assert statistics.mean(add_seconds[-SAMPLE_SIZE:]) < MAX_ADD_SECONDS


def test_a_deep_queue_drains_quickly_in_order_with_parked_events_last(tmp_path):
    path = tmp_path / "outbox.sqlite3"
    outbox = SqliteEventOutbox(path, ROOMY_MAX_BYTES)
    queue_events(outbox, QUEUE_DEPTH)
    park_rows(path, PARKED_ROW_IDS)
    api = FakeEventsApi()

    started = time.perf_counter()
    EventUploader(outbox, event_client_for(api)).upload_pending()
    drain_seconds = time.perf_counter() - started

    parked = [str(make_event_id(row_id - 1)) for row_id in PARKED_ROW_IDS]
    ready = [
        str(make_event_id(index))
        for index in range(QUEUE_DEPTH)
        if str(make_event_id(index)) not in parked
    ]
    assert list(api.admin_log) == ready + parked
    assert outbox.oldest() == []
    assert drain_seconds < MAX_DRAIN_SECONDS
