import math
import unicodedata
from dataclasses import dataclass, field
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict

from backend.gate_decisions import GateDecision
from backend.gate_rules import GateAction
from backend.plates.matching import MatchRule

PLATE_READ_MAX_LENGTH = 20
SNAPSHOT_MAX_BYTES = 5 * 1024 * 1024
JPEG_START = b"\xff\xd8\xff"


class OutboundEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: UUID
    occurred_at: AwareDatetime
    decision: GateAction
    plate_read: str | None
    confidence: float | None
    match_rule: MatchRule | None


@dataclass(frozen=True)
class PendingEvent:
    row_id: int
    event: OutboundEvent
    snapshot_jpeg: bytes | None = field(repr=False)


def plate_read_for_upload(read_plate: str) -> str | None:
    printable = "".join(
        char for char in read_plate if unicodedata.category(char) not in ("Cc", "Cs")
    )
    if not printable or len(printable) > PLATE_READ_MAX_LENGTH:
        return None
    return printable


def confidence_for_upload(confidence: float) -> float | None:
    if math.isfinite(confidence) and 0.0 <= confidence <= 1.0:
        return confidence
    return None


def snapshot_for_upload(snapshot_jpeg: bytes | None) -> bytes | None:
    if snapshot_jpeg is None:
        return None
    is_uploadable_jpeg = (
        snapshot_jpeg.startswith(JPEG_START) and len(snapshot_jpeg) <= SNAPSHOT_MAX_BYTES
    )
    return snapshot_jpeg if is_uploadable_jpeg else None


def event_from_decision(decision: GateDecision, event_id: UUID) -> OutboundEvent:
    return OutboundEvent(
        event_id=event_id,
        occurred_at=decision.decided_at,
        decision=decision.action,
        plate_read=plate_read_for_upload(decision.read_plate),
        confidence=confidence_for_upload(decision.confidence),
        match_rule=decision.match_rule,
    )
