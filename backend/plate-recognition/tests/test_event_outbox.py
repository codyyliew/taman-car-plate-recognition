import stat
from datetime import datetime

import pytest
from outbox_events import DECIDED_AT, SNAPSHOT_JPEG, make_decision
from pydantic import ValidationError

from backend.events.outbound import PendingEvent
from backend.events.outbox import ROW_OVERHEAD_BYTES, SqliteEventOutbox, queue_decision
from backend.gate_rules import GateAction
from backend.plates.matching import MatchRule

ROOMY_MAX_BYTES = 10 * 1024 * 1024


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
