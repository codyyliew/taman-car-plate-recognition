import logging
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

from backend.events.outbound import (
    OutboundEvent,
    PendingEvent,
    event_from_decision,
    snapshot_for_upload,
)
from backend.gate_decisions import GateDecision

ROW_OVERHEAD_BYTES = 256

CREATE_TABLE = (
    "CREATE TABLE IF NOT EXISTS pending_events ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, snapshot_jpeg BLOB)"
)
INSERT_EVENT = "INSERT INTO pending_events (event, snapshot_jpeg) VALUES (?, ?)"
SELECT_OLDEST = "SELECT id, event, snapshot_jpeg FROM pending_events ORDER BY id LIMIT 1"
DELETE_EVENT = "DELETE FROM pending_events WHERE id = ?"
SELECT_USED_BYTES = (
    "SELECT COALESCE(SUM(LENGTH(event) + COALESCE(LENGTH(snapshot_jpeg), 0) + ?), 0) "
    "FROM pending_events"
)
SELECT_SNAPSHOT_SIZES = (
    "SELECT id, LENGTH(snapshot_jpeg) FROM pending_events "
    "WHERE snapshot_jpeg IS NOT NULL ORDER BY id"
)
SELECT_ROW_SIZES = (
    "SELECT id, LENGTH(event) + COALESCE(LENGTH(snapshot_jpeg), 0) + ? "
    "FROM pending_events ORDER BY id"
)
DROP_SNAPSHOT = "UPDATE pending_events SET snapshot_jpeg = NULL WHERE id = ?"

logger = logging.getLogger("plate-recognition.events")


def oldest_ids_covering(sizes: list[tuple[int, int]], excess_bytes: int) -> list[int]:
    chosen: list[int] = []
    for row_id, size in sizes:
        if excess_bytes <= 0:
            break
        chosen.append(row_id)
        excess_bytes -= size
    return chosen


def excess_bytes(connection: sqlite3.Connection, max_bytes: int) -> int:
    (used,) = connection.execute(SELECT_USED_BYTES, (ROW_OVERHEAD_BYTES,)).fetchone()
    return used - max_bytes


def drop_oldest_snapshots(connection: sqlite3.Connection, max_bytes: int) -> int:
    sizes = connection.execute(SELECT_SNAPSHOT_SIZES).fetchall()
    row_ids = oldest_ids_covering(sizes, excess_bytes(connection, max_bytes))
    connection.executemany(DROP_SNAPSHOT, [(row_id,) for row_id in row_ids])
    return len(row_ids)


def drop_oldest_events(connection: sqlite3.Connection, max_bytes: int) -> int:
    sizes = connection.execute(SELECT_ROW_SIZES, (ROW_OVERHEAD_BYTES,)).fetchall()
    row_ids = oldest_ids_covering(sizes, excess_bytes(connection, max_bytes))
    connection.executemany(DELETE_EVENT, [(row_id,) for row_id in row_ids])
    return len(row_ids)


def keep_within(connection: sqlite3.Connection, max_bytes: int) -> None:
    dropped_snapshots = drop_oldest_snapshots(connection, max_bytes)
    dropped_events = drop_oldest_events(connection, max_bytes)
    if dropped_snapshots or dropped_events:
        logger.error(
            "event outbox is full: dropped %d oldest snapshots and %d oldest events",
            dropped_snapshots,
            dropped_events,
        )


class SqliteEventOutbox:
    def __init__(self, path: Path, max_bytes: int) -> None:
        self._path = path
        self._max_bytes = max_bytes
        self._has_new_event = threading.Event()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path)
        connection.execute(CREATE_TABLE)
        return connection

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(INSERT_EVENT, (event.model_dump_json(), snapshot_jpeg))
            keep_within(connection, self._max_bytes)
        self._has_new_event.set()

    def oldest(self) -> PendingEvent | None:
        with closing(self._connect()) as connection:
            row = connection.execute(SELECT_OLDEST).fetchone()
        if row is None:
            return None
        row_id, event, snapshot_jpeg = row
        return PendingEvent(row_id, OutboundEvent.model_validate_json(event), snapshot_jpeg)

    def remove(self, row_id: int) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(DELETE_EVENT, (row_id,))

    def wait_for_new_event(self, timeout_seconds: float) -> None:
        self._has_new_event.wait(timeout_seconds)
        self._has_new_event.clear()


def queue_decision(outbox: SqliteEventOutbox, decision: GateDecision) -> UUID:
    event = event_from_decision(decision, uuid4())
    outbox.add(event, snapshot_for_upload(decision.snapshot_jpeg))
    return event.event_id
