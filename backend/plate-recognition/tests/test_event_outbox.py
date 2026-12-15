import sqlite3
import stat
from contextlib import closing
from datetime import datetime
from uuid import UUID, uuid4

import pytest
from outbox_events import DECIDED_AT, SNAPSHOT_JPEG, make_decision
from pydantic import ValidationError

from backend.events.outbound import PendingEvent, event_from_decision
from backend.events.outbox import ROW_OVERHEAD_BYTES, SqliteEventOutbox, queue_decision
from backend.gate_rules import GateAction
from backend.plates.matching import MatchRule

ROOMY_MAX_BYTES = 10 * 1024 * 1024
LEGACY_CREATE_TABLE = (
    "CREATE TABLE pending_events ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, snapshot_jpeg BLOB, "
    "failed_uploads INTEGER NOT NULL DEFAULT 0, is_unreadable INTEGER NOT NULL DEFAULT 0)"
)


@pytest.fixture
def outbox(tmp_path) -> SqliteEventOutbox:
    return SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)


def drain(outbox: SqliteEventOutbox) -> list[PendingEvent]:
    drained: list[PendingEvent] = []
    while batch := outbox.oldest():
        drained.extend(batch)
        outbox.remove([pending.row_id for pending in batch])
    return drained


def test_an_empty_outbox_has_nothing_pending(outbox):
    assert outbox.oldest() == []


def test_a_queued_decision_becomes_an_event_with_its_snapshot(outbox):
    event_id = queue_decision(outbox, make_decision())

    [pending] = drain(outbox)
    assert pending.event.event_id == event_id
    assert pending.event.occurred_at == DECIDED_AT
    assert pending.event.decision == GateAction.OPEN
    assert pending.event.plate_read == "WXY1234"
    assert pending.event.confidence == 0.97
    assert pending.event.match_rule == MatchRule.EXACT
    assert pending.snapshot_jpeg == SNAPSHOT_JPEG


def test_queued_events_survive_a_restart_in_the_order_they_were_decided(tmp_path, outbox):
    first = queue_decision(outbox, make_decision("ABC1234"))
    second = queue_decision(outbox, make_decision("WXY1234"))

    reopened = SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)

    assert [pending.event.event_id for pending in drain(reopened)] == [first, second]


def test_each_queued_decision_gets_its_own_event_id(outbox):
    decision = make_decision()

    assert queue_decision(outbox, decision) != queue_decision(outbox, decision)


@pytest.mark.parametrize(
    ("read_plate", "confidence", "snapshot_jpeg"),
    [
        ("X" * 21, float("nan"), b""),
        ("", 1.5, b"not-a-jpeg"),
        ("\x00\x01", float("inf"), b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024)),
    ],
)
def test_fields_the_api_would_refuse_are_left_out_so_the_event_still_uploads(
    outbox, read_plate, confidence, snapshot_jpeg
):
    queue_decision(outbox, make_decision(read_plate, confidence, snapshot_jpeg))

    [pending] = drain(outbox)
    assert pending.event.plate_read is None
    assert pending.event.confidence is None
    assert pending.snapshot_jpeg is None


def test_control_characters_are_stripped_from_the_plate_read(outbox):
    queue_decision(outbox, make_decision("WXY\n1234\x00"))

    [pending] = drain(outbox)
    assert pending.event.plate_read == "WXY1234"


def test_a_decision_without_a_timezone_is_refused(outbox):
    with pytest.raises(ValidationError):
        queue_decision(outbox, make_decision(decided_at=datetime(2026, 12, 13, 7, 0)))
    assert outbox.oldest() == []


def snapshot_of(size: int) -> bytes:
    return b"\xff\xd8\xff" + b"0" * (size - 3)


def test_a_full_outbox_drops_the_oldest_snapshots_before_any_event(tmp_path):
    snapshot = snapshot_of(4000)
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", 3 * 4000 + 4 * 1000)
    event_ids = [queue_decision(outbox, make_decision(snapshot_jpeg=snapshot)) for _ in range(4)]

    pending = drain(outbox)

    assert [item.event.event_id for item in pending] == event_ids
    assert [item.snapshot_jpeg is not None for item in pending] == [False, True, True, True]


def test_an_outbox_full_of_events_alone_drops_the_oldest_events(tmp_path):
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", 3 * (ROW_OVERHEAD_BYTES + 300))
    event_ids = [queue_decision(outbox, make_decision(snapshot_jpeg=b"")) for _ in range(5)]

    kept = [item.event.event_id for item in drain(outbox)]

    assert kept == event_ids[-len(kept) :]
    assert 0 < len(kept) < 5


def test_outbox_disk_use_stays_bounded_while_offline(tmp_path):
    path = tmp_path / "outbox.sqlite3"
    max_bytes = 200 * 1024
    outbox = SqliteEventOutbox(path, max_bytes)
    for _ in range(300):
        queue_decision(outbox, make_decision(snapshot_jpeg=snapshot_of(20 * 1024)))

    assert path.stat().st_size < 2 * max_bytes
    assert drain(outbox)[-1].snapshot_jpeg is not None


def test_an_uploaded_snapshot_leaves_no_readable_bytes_in_the_outbox_file(tmp_path, outbox):
    marker = b"private-vehicle-snapshot-marker" * 64
    queue_decision(outbox, make_decision(snapshot_jpeg=b"\xff\xd8\xff" + marker))

    drain(outbox)

    assert marker not in (tmp_path / "outbox.sqlite3").read_bytes()


def test_the_outbox_file_is_readable_only_by_its_owner(tmp_path, outbox):
    queue_decision(outbox, make_decision())

    assert stat.S_IMODE((tmp_path / "outbox.sqlite3").stat().st_mode) == 0o600


def queue_event(outbox: SqliteEventOutbox, snapshot_jpeg: bytes | None) -> UUID:
    event = event_from_decision(make_decision(), uuid4())
    outbox.add(event, snapshot_jpeg)
    return event.event_id


def test_an_empty_oldest_snapshot_does_not_cost_any_event(tmp_path):
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", 4 * (ROW_OVERHEAD_BYTES + 200) + 2000)
    snapshots = [b"", snapshot_of(1000), snapshot_of(1000), snapshot_of(1000)]
    event_ids = [queue_event(outbox, snapshot) for snapshot in snapshots]

    assert [item.event.event_id for item in drain(outbox)] == event_ids


def test_two_outboxes_on_one_file_keep_it_within_the_cap(tmp_path):
    path = tmp_path / "outbox.sqlite3"
    max_bytes = 10_000
    writers = [SqliteEventOutbox(path, max_bytes), SqliteEventOutbox(path, max_bytes)]
    for index in range(12):
        queue_event(writers[index % 2], snapshot_of(2000))

    assert stored_bytes(path) <= max_bytes


def stored_bytes(path) -> int:
    with closing(sqlite3.connect(path)) as connection:
        (stored,) = connection.execute(
            "SELECT SUM(LENGTH(event) + COALESCE(LENGTH(snapshot_jpeg), 0) + ?) "
            "FROM pending_events",
            (ROW_OVERHEAD_BYTES,),
        ).fetchone()
    return stored


def test_an_outbox_file_from_before_the_byte_total_still_keeps_its_cap(tmp_path):
    path = tmp_path / "outbox.sqlite3"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(LEGACY_CREATE_TABLE)
        connection.executemany(
            "INSERT INTO pending_events (event, snapshot_jpeg) VALUES (?, ?)",
            [(event_from_decision(make_decision(), uuid4()).model_dump_json(), snapshot_of(2000))]
            * 5,
        )
    outbox = SqliteEventOutbox(path, 10_000)

    queue_event(outbox, snapshot_of(2000))

    assert stored_bytes(path) <= 10_000
    assert len(drain(outbox)) == 6


def test_a_batch_stops_before_its_snapshots_pass_the_byte_budget(outbox):
    for _ in range(4):
        queue_event(outbox, snapshot_of(3000))

    assert len(outbox.oldest(limit=10, max_snapshot_bytes=7000)) == 2


def test_a_batch_always_holds_the_oldest_event_even_over_the_budget(outbox):
    queue_event(outbox, snapshot_of(3000))

    assert len(outbox.oldest(limit=10, max_snapshot_bytes=100)) == 1
