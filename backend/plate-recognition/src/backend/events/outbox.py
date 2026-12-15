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
MAX_FAILED_UPLOADS = 5
OWNER_ONLY_MODE = 0o600

ERASE_DELETED_CONTENT = "PRAGMA secure_delete = ON"
CREATE_TABLE = (
    "CREATE TABLE IF NOT EXISTS pending_events ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, snapshot_jpeg BLOB, "
    "failed_uploads INTEGER NOT NULL DEFAULT 0, is_unreadable INTEGER NOT NULL DEFAULT 0)"
)
INSERT_EVENT = "INSERT INTO pending_events (event, snapshot_jpeg) VALUES (?, ?)"
SELECT_OLDEST = (
    "SELECT id, typeof(event), CAST(event AS BLOB), typeof(snapshot_jpeg), snapshot_jpeg "
    "FROM pending_events WHERE is_unreadable = 0 "
    "ORDER BY failed_uploads >= ?, id LIMIT 1"
)
SET_ASIDE_UNREADABLE = "UPDATE pending_events SET is_unreadable = 1 WHERE id = ?"
COUNT_FAILED_UPLOAD = "UPDATE pending_events SET failed_uploads = failed_uploads + 1 WHERE id = ?"
SELECT_FAILED_UPLOADS = "SELECT failed_uploads FROM pending_events WHERE id = ?"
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


class UnreadableRowError(ValueError):
    pass


def event_from_stored(storage_type: str, stored: bytes) -> OutboundEvent:
    if storage_type != "text":
        raise UnreadableRowError(f"event is stored as {storage_type}, not text")
    return OutboundEvent.model_validate_json(stored.decode("utf-8"))


def snapshot_from_stored(storage_type: str, stored: object) -> bytes | None:
    if storage_type == "null":
        return None
    if storage_type != "blob" or not isinstance(stored, bytes):
        raise UnreadableRowError(f"snapshot is stored as {storage_type}, not blob")
    return stored


def pending_from_row(row: tuple[int, str, bytes, str, object]) -> PendingEvent:
    row_id, event_type, event, snapshot_type, snapshot_jpeg = row
    return PendingEvent(
        row_id,
        event_from_stored(event_type, event),
        snapshot_from_stored(snapshot_type, snapshot_jpeg),
    )


def set_aside_unreadable(connection: sqlite3.Connection, row_id: int) -> None:
    connection.execute(SET_ASIDE_UNREADABLE, (row_id,))
    logger.error("queued event row %d is unreadable, kept aside and not uploaded", row_id)


def count_failed_upload(connection: sqlite3.Connection, row_id: int) -> int:
    connection.execute(COUNT_FAILED_UPLOAD, (row_id,))
    row = connection.execute(SELECT_FAILED_UPLOADS, (row_id,)).fetchone()
    return 0 if row is None else row[0]


def create_owner_only_file(path: Path) -> None:
    path.touch(mode=OWNER_ONLY_MODE)
    path.chmod(OWNER_ONLY_MODE)


class SqliteEventOutbox:
    def __init__(self, path: Path, max_bytes: int) -> None:
        self._path = path
        self._max_bytes = max_bytes
        self._has_new_event = threading.Event()

    def _connect(self) -> sqlite3.Connection:
        create_owner_only_file(self._path)
        connection = sqlite3.connect(self._path)
        connection.execute(ERASE_DELETED_CONTENT)
        connection.execute(CREATE_TABLE)
        return connection

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(INSERT_EVENT, (event.model_dump_json(), snapshot_jpeg))
            keep_within(connection, self._max_bytes)
        self._has_new_event.set()

    def oldest(self) -> PendingEvent | None:
        with closing(self._connect()) as connection, connection:
            while row := connection.execute(SELECT_OLDEST, (MAX_FAILED_UPLOADS,)).fetchone():
                try:
                    return pending_from_row(row)
                except ValueError:
                    set_aside_unreadable(connection, row[0])
        return None

    def record_failed_upload(self, row_id: int) -> None:
        with closing(self._connect()) as connection, connection:
            failed_uploads = count_failed_upload(connection, row_id)
        if failed_uploads == MAX_FAILED_UPLOADS:
            logger.error(
                "queued event row %d failed %d uploads, moved behind newer events",
                row_id,
                failed_uploads,
            )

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
