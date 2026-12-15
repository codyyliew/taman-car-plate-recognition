import statistics
import time
from uuid import UUID

from outbox_events import make_decision

from backend.events.outbound import event_from_decision
from backend.events.outbox import SqliteEventOutbox

QUEUE_DEPTH = 10_000
SAMPLE_SIZE = 100
SNAPSHOT_JPEG = b"\xff\xd8\xff" + b"0" * 3000
ROOMY_MAX_BYTES = 200 * 1024 * 1024
MAX_ADD_SECONDS = 0.005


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


def test_adding_an_event_does_not_slow_down_as_the_queue_grows(tmp_path):
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)

    add_seconds = queue_events(outbox, QUEUE_DEPTH)

    first = statistics.median(add_seconds[:SAMPLE_SIZE])
    last = statistics.median(add_seconds[-SAMPLE_SIZE:])
    assert last <= 2 * max(first, 0.0005)
    assert statistics.mean(add_seconds[-SAMPLE_SIZE:]) < MAX_ADD_SECONDS
