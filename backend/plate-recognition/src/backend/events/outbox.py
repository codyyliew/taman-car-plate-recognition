import logging
import sqlite3
import threading
from collections.abc import Sequence
from dataclasses import dataclass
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
UPLOAD_ORDER = f"failed_uploads >= {MAX_FAILED_UPLOADS}, id"
CREATE_UPLOAD_ORDER_INDEX = (
    "CREATE INDEX IF NOT EXISTS pending_events_upload_order "
    f"ON pending_events ({UPLOAD_ORDER}) WHERE is_unreadable = 0"
)
CREATE_SNAPSHOT_INDEX = (
    "CREATE INDEX IF NOT EXISTS pending_events_with_snapshot "
    "ON pending_events (id) WHERE snapshot_jpeg IS NOT NULL"
)
ROW_BYTES = "LENGTH(event) + COALESCE(LENGTH(snapshot_jpeg), 0) + " + str(ROW_OVERHEAD_BYTES)
INSERT_EVENT = (
    f"INSERT INTO pending_events (event, snapshot_jpeg) VALUES (?, ?) RETURNING {ROW_BYTES}"
)
SELECT_OLDEST = (
    "SELECT id, typeof(event), CAST(event AS BLOB), typeof(snapshot_jpeg), snapshot_jpeg "
    f"FROM pending_events WHERE is_unreadable = 0 ORDER BY {UPLOAD_ORDER} LIMIT ?"
)
SET_ASIDE_UNREADABLE = "UPDATE pending_events SET is_unreadable = 1 WHERE id = ?"
COUNT_FAILED_UPLOAD = (
    "UPDATE pending_events SET failed_uploads = failed_uploads + 1 WHERE id = ? "
    "RETURNING failed_uploads"
)
DELETE_EVENT = f"DELETE FROM pending_events WHERE id = ? RETURNING {ROW_BYTES}"
DELETE_OLDEST_EVENT = (
    "DELETE FROM pending_events WHERE id = (SELECT MIN(id) FROM pending_events) "
    f"RETURNING {ROW_BYTES}"
)
SELECT_USED_BYTES = f"SELECT COALESCE(SUM({ROW_BYTES}), 0) FROM pending_events"
SELECT_OLDEST_SNAPSHOT = (
    "SELECT id, LENGTH(snapshot_jpeg) FROM pending_events "
    "WHERE snapshot_jpeg IS NOT NULL ORDER BY id LIMIT 1"
)
DROP_SNAPSHOT = "UPDATE pending_events SET snapshot_jpeg = NULL WHERE id = ?"

logger = logging.getLogger("plate-recognition.events")


def insert_event(
    connection: sqlite3.Connection, event: OutboundEvent, snapshot_jpeg: bytes | None
) -> int:
    (row_bytes,) = connection.execute(
        INSERT_EVENT, (event.model_dump_json(), snapshot_jpeg)
    ).fetchone()
    return row_bytes


def drop_oldest_snapshot(connection: sqlite3.Connection) -> int:
    row = connection.execute(SELECT_OLDEST_SNAPSHOT).fetchone()
    if row is None:
        return 0
    row_id, snapshot_bytes = row
    connection.execute(DROP_SNAPSHOT, (row_id,))
    return snapshot_bytes


def delete_event(connection: sqlite3.Connection, row_id: int) -> int:
    row = connection.execute(DELETE_EVENT, (row_id,)).fetchone()
    return 0 if row is None else row[0]


def drop_oldest_event(connection: sqlite3.Connection) -> int:
    row = connection.execute(DELETE_OLDEST_EVENT).fetchone()
    return 0 if row is None else row[0]


@dataclass
class OutboxEviction:
    used_bytes: int
    dropped_snapshots: int = 0
    dropped_events: int = 0


def evict_oldest_until_within(
    connection: sqlite3.Connection, used_bytes: int, max_bytes: int
) -> OutboxEviction:
    eviction = OutboxEviction(used_bytes)
    while eviction.used_bytes > max_bytes and (freed := drop_oldest_snapshot(connection)):
        eviction.used_bytes -= freed
        eviction.dropped_snapshots += 1
    while eviction.used_bytes > max_bytes and (freed := drop_oldest_event(connection)):
        eviction.used_bytes -= freed
        eviction.dropped_events += 1
    return eviction


def log_eviction(eviction: OutboxEviction) -> None:
    if eviction.dropped_snapshots or eviction.dropped_events:
        logger.error(
            "event outbox is full: dropped %d oldest snapshots and %d oldest events",
            eviction.dropped_snapshots,
            eviction.dropped_events,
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


def readable_or_set_aside(
    connection: sqlite3.Connection, rows: list[tuple[int, str, bytes, str, object]]
) -> list[PendingEvent]:
    readable: list[PendingEvent] = []
    for row in rows:
        try:
            readable.append(pending_from_row(row))
        except ValueError:
            set_aside_unreadable(connection, row[0])
    return readable


def count_failed_upload(connection: sqlite3.Connection, row_id: int) -> int:
    row = connection.execute(COUNT_FAILED_UPLOAD, (row_id,)).fetchone()
    return 0 if row is None else row[0]


def open_outbox_database(path: Path) -> sqlite3.Connection:
    create_owner_only_file(path)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.execute(ERASE_DELETED_CONTENT)
    with connection:
        connection.execute(CREATE_TABLE)
        connection.execute(CREATE_UPLOAD_ORDER_INDEX)
        connection.execute(CREATE_SNAPSHOT_INDEX)
    return connection


def create_owner_only_file(path: Path) -> None:
    path.touch(mode=OWNER_ONLY_MODE)
    path.chmod(OWNER_ONLY_MODE)


class SqliteEventOutbox:
    def __init__(self, path: Path, max_bytes: int) -> None:
        self._path = path
        self._max_bytes = max_bytes
        self._has_new_event = threading.Event()
        self._lock = threading.Lock()
        self._connection: sqlite3.Connection | None = None
        self._used_bytes = 0

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            self._connection = open_outbox_database(self._path)
            (self._used_bytes,) = self._connection.execute(SELECT_USED_BYTES).fetchone()
        return self._connection

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        with self._lock:
            self._add_within_limit(event, snapshot_jpeg)
        self._has_new_event.set()

    def _add_within_limit(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        connection = self._connect()
        with connection:
            row_bytes = insert_event(connection, event, snapshot_jpeg)
            eviction = evict_oldest_until_within(
                connection, self._used_bytes + row_bytes, self._max_bytes
            )
        self._used_bytes = eviction.used_bytes
        log_eviction(eviction)

    def oldest(self, limit: int = 1) -> list[PendingEvent]:
        with self._lock, self._connect() as connection:
            while rows := connection.execute(SELECT_OLDEST, (limit,)).fetchall():
                if readable := readable_or_set_aside(connection, rows):
                    return readable
        return []

    def record_failed_upload(self, row_id: int) -> None:
        with self._lock, self._connect() as connection:
            failed_uploads = count_failed_upload(connection, row_id)
        if failed_uploads == MAX_FAILED_UPLOADS:
            logger.error(
                "queued event row %d failed %d uploads, moved behind newer events",
                row_id,
                failed_uploads,
            )

    def remove(self, row_ids: Sequence[int]) -> None:
        with self._lock:
            with self._connect() as connection:
                freed = sum(delete_event(connection, row_id) for row_id in row_ids)
            self._used_bytes -= freed

    def wait_for_new_event(self, timeout_seconds: float) -> None:
        self._has_new_event.wait(timeout_seconds)
        self._has_new_event.clear()


def queue_decision(outbox: SqliteEventOutbox, decision: GateDecision) -> UUID:
    event = event_from_decision(decision, uuid4())
    outbox.add(event, snapshot_for_upload(decision.snapshot_jpeg))
    return event.event_id
