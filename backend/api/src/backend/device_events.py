import unicodedata
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import AfterValidator, AwareDatetime, Base64Bytes, BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.accounts import require_storable
from backend.auth import DatabaseSession
from backend.device_auth import AuthenticatedDevice
from backend.plates import InvalidPlateError, normalise_plate
from backend.registry_fields import PLATE_MAX_LENGTH
from backend.schema import Event, GateDevice
from backend.snapshots import SnapshotStore, StoredSnapshots

SNAPSHOT_MAX_BYTES = 5 * 1024 * 1024
JPEG_START = b"\xff\xd8\xff"
JSON_FIELDS_ALLOWANCE_BYTES = 64 * 1024
EVENT_BODY_MAX_BYTES = 4 * -(-SNAPSHOT_MAX_BYTES // 3) + JSON_FIELDS_ALLOWANCE_BYTES
EVENT_ID_ORDER_LOCK = 7_340_221_023


def storable_plate_read(plate_read: str) -> str:
    printable = "".join(char for char in plate_read if unicodedata.category(char) != "Cc")
    if len(printable) > PLATE_MAX_LENGTH:
        raise ValueError(f"plate read must be at most {PLATE_MAX_LENGTH} characters")
    return require_storable(printable)


EventDecision = Literal["open", "alert", "log"]
MatchRule = Literal["exact", "look_alike", "ambiguous", "no_match"]
PlateRead = Annotated[str, AfterValidator(storable_plate_read)]
Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]

router = APIRouter(prefix="/device")


def require_jpeg(snapshot: bytes) -> bytes:
    if len(snapshot) > SNAPSHOT_MAX_BYTES:
        raise ValueError(f"snapshot must be at most {SNAPSHOT_MAX_BYTES} bytes")
    if not snapshot.startswith(JPEG_START):
        raise ValueError("snapshot must be a JPEG image")
    return snapshot


SnapshotJpeg = Annotated[Base64Bytes, AfterValidator(require_jpeg)]


class DeviceEvent(BaseModel):
    event_id: UUID
    occurred_at: AwareDatetime
    decision: EventDecision
    plate_read: PlateRead | None = None
    confidence: Confidence | None = None
    match_rule: MatchRule | None = None
    snapshot_jpeg: SnapshotJpeg | None = None


class EventReceipt(BaseModel):
    id: int
    event_id: UUID


def normalised_or_none(plate_read: str | None) -> str | None:
    if plate_read is None:
        return None
    try:
        normalised = normalise_plate(plate_read)
    except InvalidPlateError:
        return None
    return normalised if len(normalised) <= PLATE_MAX_LENGTH else None


def snapshot_key_for(device: GateDevice, event_id: UUID) -> str:
    return f"events/gate-devices/{device.id}/{event_id}/{uuid4()}.jpg"


def find_received(database: Session, event_id: UUID) -> Event | None:
    return database.scalar(select(Event).where(Event.device_event_id == event_id))


def receipt_for_resent(existing: Event, device: GateDevice, response: Response) -> EventReceipt:
    if existing.gate_device_id != device.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "event id belongs to another device")
    response.status_code = status.HTTP_200_OK
    return EventReceipt(id=existing.id, event_id=existing.device_event_id)


def find_inserted_by_another_request(database: Session, event_id: UUID) -> Event:
    existing = find_received(database, event_id)
    if existing is None:
        raise LookupError(f"event {event_id} was neither inserted nor found")
    return existing


def wait_for_earlier_event_inserts_to_commit(database: Session) -> None:
    database.execute(select(func.pg_advisory_xact_lock(EVENT_ID_ORDER_LOCK)))


def insert_event(
    database: Session, device: GateDevice, event: DeviceEvent, snapshot_key: str | None
) -> int | None:
    wait_for_earlier_event_inserts_to_commit(database)
    return database.scalar(
        insert(Event)
        .values(
            device_event_id=event.event_id,
            gate_id=device.gate_id,
            gate_device_id=device.id,
            occurred_at=event.occurred_at,
            decision=event.decision,
            plate_read=event.plate_read,
            plate_normalised=normalised_or_none(event.plate_read),
            confidence=event.confidence,
            match_rule=event.match_rule,
            snapshot_key=snapshot_key,
        )
        .on_conflict_do_nothing(index_elements=[Event.device_event_id])
        .returning(Event.id)
    )


def insert_new_event(
    database: Session, device: GateDevice, event: DeviceEvent, snapshot_key: str | None
) -> int | None:
    inserted = insert_event(database, device, event, snapshot_key)
    database.commit()
    return inserted


def save_snapshot(snapshots: SnapshotStore, device: GateDevice, event: DeviceEvent) -> str | None:
    if event.snapshot_jpeg is None:
        return None
    key = snapshot_key_for(device, event.event_id)
    snapshots.save(key, event.snapshot_jpeg)
    return key


def insert_with_snapshot(
    database: Session, snapshots: SnapshotStore, device: GateDevice, event: DeviceEvent
) -> int | None:
    snapshot_key = save_snapshot(snapshots, device, event)
    inserted_id = None
    try:
        inserted_id = insert_new_event(database, device, event, snapshot_key)
    finally:
        if inserted_id is None and snapshot_key is not None:
            snapshots.delete(snapshot_key)
    return inserted_id


@router.post(
    "/events",
    status_code=status.HTTP_201_CREATED,
    max_body_size=EVENT_BODY_MAX_BYTES,
    responses={status.HTTP_200_OK: {"description": "event was already received"}},
)
def ingest_event(
    event: DeviceEvent,
    device: AuthenticatedDevice,
    database: DatabaseSession,
    snapshots: StoredSnapshots,
    response: Response,
) -> EventReceipt:
    received = find_received(database, event.event_id)
    if received is not None:
        return receipt_for_resent(received, device, response)
    inserted_id = insert_with_snapshot(database, snapshots, device, event)
    if inserted_id is None:
        existing = find_inserted_by_another_request(database, event.event_id)
        return receipt_for_resent(existing, device, response)
    return EventReceipt(id=inserted_id, event_id=event.event_id)
