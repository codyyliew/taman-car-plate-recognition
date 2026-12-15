from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.audit import AuditSnapshot, storable
from backend.auth import DatabaseSession, require_committee
from backend.events import EventView, view_of
from backend.plates import normalise_plate
from backend.registry_fields import DatabaseId, Plate
from backend.schema import AuditLogEntry, Event, User
from backend.snapshots import StoredSnapshots

REVIEW_FIELDS = ("needs_review", "review_outcome", "reviewed_plate", "reviewed_by", "reviewed_at")

router = APIRouter(prefix="/events", dependencies=[Depends(require_committee)])

Reviewer = Annotated[User, Depends(require_committee)]


class ConfirmedReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["confirmed"]

    def true_plate(self) -> str | None:
        return None


class CorrectedReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["corrected"]
    plate: Plate

    def true_plate(self) -> str | None:
        return normalise_plate(self.plate)


Review = Annotated[ConfirmedReview | CorrectedReview, Field(discriminator="outcome")]


def find_event_awaiting_review(database: Session, event_id: int) -> Event:
    event = database.get(Event, event_id, with_for_update=True)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    if not event.needs_review:
        raise HTTPException(status.HTTP_409_CONFLICT, "event is not waiting for review")
    return event


def review_values(event: Event) -> AuditSnapshot:
    return {name: storable(getattr(event, name)) for name in REVIEW_FIELDS}


def record_review(database: Session, event: Event, reviewer: User, before: AuditSnapshot) -> None:
    database.add(
        AuditLogEntry(
            actor_user_id=reviewer.id,
            action="update",
            entity_type=Event.__tablename__,
            entity_id=str(event.id),
            before=before,
            after=review_values(event),
        )
    )


@router.post("/{event_id}/review")
def review_event(
    event_id: DatabaseId,
    review: Review,
    reviewer: Reviewer,
    database: DatabaseSession,
    snapshots: StoredSnapshots,
) -> EventView:
    event = find_event_awaiting_review(database, event_id)
    before = review_values(event)
    event.needs_review = False
    event.review_outcome = review.outcome
    event.reviewed_plate = review.true_plate()
    event.reviewed_by = reviewer.id
    event.reviewed_at = datetime.now(UTC)
    record_review(database, event, reviewer, before)
    database.commit()
    return view_of(event, snapshots)
