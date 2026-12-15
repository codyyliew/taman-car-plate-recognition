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


def row_bytes(row: str) -> str:
    return (
        f"(LENGTH({row}.event) + COALESCE(LENGTH({row}.snapshot_jpeg), 0) + {ROW_OVERHEAD_BYTES})"
    )


ERASE_DELETED_CONTENT = "PRAGMA secure_delete = ON"
BEGIN_WRITE = "BEGIN IMMEDIATE"
UPLOAD_ORDER = f"failed_uploads >= {MAX_FAILED_UPLOADS}, id"
CREATE_EVENTS_TABLE = (
    "CREATE TABLE IF NOT EXISTS pending_events ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, snapshot_jpeg BLOB, "
    "failed_uploads INTEGER NOT NULL DEFAULT 0, is_unreadable INTEGER NOT NULL DEFAULT 0)"
)
CREATE_UPLOAD_ORDER_INDEX = (
    "CREATE INDEX IF NOT EXISTS pending_events_upload_order "
    f"ON pending_events ({UPLOAD_ORDER}) WHERE is_unreadable = 0"
)
CREATE_SNAPSHOT_INDEX = (
    "CREATE INDEX IF NOT EXISTS pending_events_with_snapshot "
    "ON pending_events (id) WHERE snapshot_jpeg IS NOT NULL"
)
CREATE_USAGE_TABLE = (
    "CREATE TABLE IF NOT EXISTS outbox_usage ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), used_bytes INTEGER NOT NULL)"
)
SEED_USAGE = (
    "INSERT OR IGNORE INTO outbox_usage (id, used_bytes) "
    f"SELECT 1, COALESCE(SUM({row_bytes('pending_events')}), 0) FROM pending_events"
)
COUNT_INSERTED_BYTES = (
    "CREATE TRIGGER IF NOT EXISTS pending_events_count_insert AFTER INSERT ON pending_events "
    f"BEGIN UPDATE outbox_usage SET used_bytes = used_bytes + {row_bytes('NEW')}; END"
)
COUNT_DELETED_BYTES = (
    "CREATE TRIGGER IF NOT EXISTS pending_events_count_delete AFTER DELETE ON pending_events "
    f"BEGIN UPDATE outbox_usage SET used_bytes = used_bytes - {row_bytes('OLD')}; END"
)
COUNT_UPDATED_BYTES = (
    "CREATE TRIGGER IF NOT EXISTS pending_events_count_update "
    "AFTER UPDATE OF event, snapshot_jpeg ON pending_events "
    "BEGIN UPDATE outbox_usage SET used_bytes = "
    f"used_bytes + {row_bytes('NEW')} - {row_bytes('OLD')}; END"
)
CREATE_SCHEMA = (
    CREATE_EVENTS_TABLE,
    CREATE_UPLOAD_ORDER_INDEX,
    CREATE_SNAPSHOT_INDEX,
    CREATE_USAGE_TABLE,
    SEED_USAGE,
    COUNT_INSERTED_BYTES,
    COUNT_DELETED_BYTES,
    COUNT_UPDATED_BYTES,
)
INSERT_EVENT = "INSERT INTO pending_events (event, snapshot_jpeg) VALUES (?, ?)"
SELECT_UPLOAD_QUEUE = (
    "SELECT id, COALESCE(LENGTH(snapshot_jpeg), 0) FROM pending_events "
    f"WHERE is_unreadable = 0 ORDER BY {UPLOAD_ORDER} LIMIT ?"
)
SELECT_EVENT = (
    "SELECT id, typeof(event), CAST(event AS BLOB), typeof(snapshot_jpeg), snapshot_jpeg "
    "FROM pending_events WHERE id = ?"
)
SET_ASIDE_UNREADABLE = "UPDATE pending_events SET is_unreadable = 1 WHERE id = ?"
COUNT_FAILED_UPLOAD = "UPDATE pending_events SET failed_uploads = failed_uploads + 1 WHERE id = ?"
SELECT_FAILED_UPLOADS = "SELECT failed_uploads FROM pending_events WHERE id = ?"
DELETE_EVENT = "DELETE FROM pending_events WHERE id = ?"
DELETE_OLDEST_EVENT = "DELETE FROM pending_events WHERE id = (SELECT MIN(id) FROM pending_events)"
SELECT_USED_BYTES = "SELECT used_bytes FROM outbox_usage"
SELECT_OLDEST_SNAPSHOT = (
    "SELECT id FROM pending_events WHERE snapshot_jpeg IS NOT NULL ORDER BY id LIMIT 1"
)
DROP_SNAPSHOT = "UPDATE pending_events SET snapshot_jpeg = NULL WHERE id = ?"

logger = logging.getLogger("plate-recognition.events")


def used_bytes(connection: sqlite3.Connection) -> int:
    (used,) = connection.execute(SELECT_USED_BYTES).fetchone()
    return used


def drop_oldest_snapshot(connection: sqlite3.Connection) -> bool:
    row = connection.execute(SELECT_OLDEST_SNAPSHOT).fetchone()
    if row is None:
        return False
    connection.execute(DROP_SNAPSHOT, row)
    return True


def drop_oldest_event(connection: sqlite3.Connection) -> bool:
    return connection.execute(DELETE_OLDEST_EVENT).rowcount > 0


@dataclass
class OutboxEviction:
    dropped_snapshots: int = 0
    dropped_events: int = 0


def evict_oldest_until_within(connection: sqlite3.Connection, max_bytes: int) -> OutboxEviction:
    eviction = OutboxEviction()
    while used_bytes(connection) > max_bytes and drop_oldest_snapshot(connection):
        eviction.dropped_snapshots += 1
    while used_bytes(connection) > max_bytes and drop_oldest_event(connection):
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


def ids_within_budget(queue: list[tuple[int, int]], max_bytes: int) -> list[int]:
    chosen: list[int] = []
    budget_used = 0
    for row_id, snapshot_bytes in queue:
        budget_used += snapshot_bytes
        if chosen and budget_used > max_bytes:
            break
        chosen.append(row_id)
    return chosen


def readable_or_set_aside(connection: sqlite3.Connection, row_ids: list[int]) -> list[PendingEvent]:
    readable: list[PendingEvent] = []
    for row_id in row_ids:
        try:
            readable.append(
                pending_from_row(connection.execute(SELECT_EVENT, (row_id,)).fetchone())
            )
        except ValueError:
            set_aside_unreadable(connection, row_id)
    return readable


def count_failed_upload(connection: sqlite3.Connection, row_id: int) -> int:
    connection.execute(COUNT_FAILED_UPLOAD, (row_id,))
    row = connection.execute(SELECT_FAILED_UPLOADS, (row_id,)).fetchone()
    return 0 if row is None else row[0]


def open_outbox_database(path: Path) -> sqlite3.Connection:
    create_owner_only_file(path)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.execute(ERASE_DELETED_CONTENT)
    connection.execute(BEGIN_WRITE)
    with connection:
        for statement in CREATE_SCHEMA:
            connection.execute(statement)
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

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            self._connection = open_outbox_database(self._path)
        return self._connection

    def add(self, event: OutboundEvent, snapshot_jpeg: bytes | None) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(INSERT_EVENT, (event.model_dump_json(), snapshot_jpeg))
            eviction = evict_oldest_until_within(connection, self._max_bytes)
        log_eviction(eviction)
        self._has_new_event.set()

    def oldest(self, limit: int = 1, max_snapshot_bytes: int = 0) -> list[PendingEvent]:
        with self._lock, self._connect() as connection:
            while queue := connection.execute(SELECT_UPLOAD_QUEUE, (limit,)).fetchall():
                row_ids = ids_within_budget(queue, max_snapshot_bytes)
                if readable := readable_or_set_aside(connection, row_ids):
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
        with self._lock, self._connect() as connection:
            connection.executemany(DELETE_EVENT, [(row_id,) for row_id in row_ids])

    def wait_for_new_event(self, timeout_seconds: float) -> None:
        self._has_new_event.wait(timeout_seconds)
        self._has_new_event.clear()


def queue_decision(outbox: SqliteEventOutbox, decision: GateDecision) -> UUID:
    event = event_from_decision(decision, uuid4())
    outbox.add(event, snapshot_for_upload(decision.snapshot_jpeg))
    return event.event_id
