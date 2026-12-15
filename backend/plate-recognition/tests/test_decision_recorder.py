import logging
import sqlite3
from pathlib import Path

from outbox_events import make_decision

from backend.events.outbound import OutboundEvent
from backend.events.outbox import SqliteEventOutbox
from backend.events.recorder import DecisionRecorder

ROOMY_MAX_BYTES = 10 * 1024 * 1024


class FailFirstOutbox(SqliteEventOutbox):
    def __init__(self, path: Path, max_bytes: int) -> None:
        super().__init__(path, max_bytes)
        self.has_failed = False

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        if not self.has_failed:
            self.has_failed = True
            raise sqlite3.OperationalError("disk I/O error")
        super().add(event, snapshot_jpeg)


def test_a_recorded_decision_is_queued_in_the_outbox(tmp_path):
    outbox = SqliteEventOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)
    recorder = DecisionRecorder(outbox)

    recorder.record(make_decision(read_plate="ABC123"))
    recorder.write_next()

    pending = outbox.oldest()
    assert pending is not None
    assert pending.event.plate_read == "ABC123"


def test_a_failed_write_is_logged_and_the_next_decision_is_still_queued(tmp_path, caplog):
    outbox = FailFirstOutbox(tmp_path / "outbox.sqlite3", ROOMY_MAX_BYTES)
    recorder = DecisionRecorder(outbox)
    recorder.record(make_decision(read_plate="LOST1"))
    recorder.record(make_decision(read_plate="KEPT2"))

    with caplog.at_level(logging.ERROR, logger="plate-recognition.events"):
        recorder.write_next()
        recorder.write_next()

    pending = outbox.oldest()
    assert pending is not None
    assert pending.event.plate_read == "KEPT2"
    assert any("resident-main" in record.getMessage() for record in caplog.records)
