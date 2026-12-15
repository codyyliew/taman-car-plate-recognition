import csv
import io
from dataclasses import astuple, dataclass, fields

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from backend.auth import DatabaseSession, require_committee
from backend.events import signed_snapshot_url
from backend.schema import Event, Gate
from backend.snapshots import SnapshotStore, StoredSnapshots

FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r", "\n")
EXPORT_HEADERS = {
    "Content-Disposition": 'attachment; filename="training-export.csv"',
    "Cache-Control": "no-store",
}

router = APIRouter(prefix="/events", dependencies=[Depends(require_committee)])


@dataclass(frozen=True)
class TrainingRow:
    event_id: int
    snapshot_url: str
    plate_read: str
    true_plate: str
    review_outcome: str
    match_rule: str
    confidence: str
    gate: str
    occurred_at: str


def spreadsheet_safe(cell: object) -> str:
    text = str(cell)
    return f"'{text}" if text.startswith(FORMULA_TRIGGERS) else text


def text_or_blank(value: object) -> str:
    return "" if value is None else str(value)


def training_row(event: Event, gate_name: str, snapshots: SnapshotStore) -> TrainingRow:
    return TrainingRow(
        event_id=event.id,
        snapshot_url=text_or_blank(signed_snapshot_url(snapshots, event)),
        plate_read=text_or_blank(event.plate_read),
        true_plate=text_or_blank(event.reviewed_plate),
        review_outcome=text_or_blank(event.review_outcome),
        match_rule=text_or_blank(event.match_rule),
        confidence=text_or_blank(event.confidence),
        gate=gate_name,
        occurred_at=event.occurred_at.isoformat(),
    )


def as_csv(rows: list[TrainingRow]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(field.name for field in fields(TrainingRow))
    for row in rows:
        writer.writerow(spreadsheet_safe(cell) for cell in astuple(row))
    return output.getvalue()


@router.get("/training-export", response_class=Response)
def export_training_data(database: DatabaseSession, snapshots: StoredSnapshots) -> Response:
    reviewed = (
        select(Event, Gate.name)
        .join(Gate, Gate.id == Event.gate_id)
        .where(Event.review_outcome.is_not(None))
        .order_by(Event.reviewed_at, Event.id)
    )
    rows = [
        training_row(event, gate_name, snapshots) for event, gate_name in database.execute(reviewed)
    ]
    return Response(as_csv(rows), media_type="text/csv", headers=EXPORT_HEADERS)
