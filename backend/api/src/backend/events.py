from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import Select, select

from backend.auth import DatabaseSession, require_committee
from backend.device_events import EventDecision, MatchRule
from backend.plates import normalise_plate
from backend.registry_fields import LARGEST_DATABASE_ID, DatabaseId, Plate
from backend.schema import Event
from backend.snapshots import SnapshotStore, StoredSnapshots

SNAPSHOT_URL_LIFETIME = timedelta(minutes=5)

ReviewOutcome = Literal["confirmed", "corrected"]

router = APIRouter(prefix="/events", dependencies=[Depends(require_committee)])


class EventFilters(BaseModel):
    gate_id: DatabaseId | None = None
    decision: EventDecision | None = None
    plate: Plate | None = None
    occurred_from: AwareDatetime | None = None
    occurred_before: AwareDatetime | None = None
    needs_review: bool | None = None
    limit: int = Field(100, ge=1, le=500)
    offset: int = Field(0, ge=0, le=LARGEST_DATABASE_ID)


class EventView(BaseModel):
    id: int
    event_id: UUID
    gate_id: int
    gate_device_id: int
    occurred_at: datetime
    decision: EventDecision
    plate_read: str | None
    plate_normalised: str | None
    confidence: float | None
    match_rule: MatchRule | None
    received_at: datetime
    snapshot_url: str | None
    needs_review: bool
    review_outcome: ReviewOutcome | None
    reviewed_plate: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None


def filtered(query: Select[tuple[Event]], filters: EventFilters) -> Select[tuple[Event]]:
    if filters.gate_id is not None:
        query = query.where(Event.gate_id == filters.gate_id)
    if filters.decision is not None:
        query = query.where(Event.decision == filters.decision)
    if filters.plate is not None:
        query = query.where(Event.plate_normalised == normalise_plate(filters.plate))
    if filters.occurred_from is not None:
        query = query.where(Event.occurred_at >= filters.occurred_from)
    if filters.occurred_before is not None:
        query = query.where(Event.occurred_at < filters.occurred_before)
    if filters.needs_review is not None:
        query = query.where(Event.needs_review == filters.needs_review)
    return query


def signed_snapshot_url(snapshots: SnapshotStore, event: Event) -> str | None:
    if event.snapshot_key is None:
        return None
    return snapshots.signed_url_for(event.snapshot_key, SNAPSHOT_URL_LIFETIME)


def view_of(event: Event, snapshots: SnapshotStore) -> EventView:
    return EventView(
        id=event.id,
        event_id=event.device_event_id,
        gate_id=event.gate_id,
        gate_device_id=event.gate_device_id,
        occurred_at=event.occurred_at,
        decision=event.decision,
        plate_read=event.plate_read,
        plate_normalised=event.plate_normalised,
        confidence=event.confidence,
        match_rule=event.match_rule,
        received_at=event.received_at,
        snapshot_url=signed_snapshot_url(snapshots, event),
        needs_review=event.needs_review,
        review_outcome=event.review_outcome,
        reviewed_plate=event.reviewed_plate,
        reviewed_by=event.reviewed_by,
        reviewed_at=event.reviewed_at,
    )


@router.get("")
def list_events(
    filters: Annotated[EventFilters, Query()],
    database: DatabaseSession,
    snapshots: StoredSnapshots,
) -> list[EventView]:
    query = filtered(select(Event), filters)
    newest_first = query.order_by(Event.occurred_at.desc(), Event.id.desc())
    page = newest_first.limit(filters.limit).offset(filters.offset)
    return [view_of(event, snapshots) for event in database.scalars(page)]
