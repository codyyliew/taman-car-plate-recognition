from datetime import UTC, datetime

from backend.gate_config import GateType
from backend.gate_decisions import DecisionReason, GateDecision
from backend.gate_rules import GateAction
from backend.plates.matching import MatchRule

SNAPSHOT_JPEG = b"\xff\xd8\xff\xe0generated-test-bytes"
DECIDED_AT = datetime(2026, 12, 13, 7, 0, tzinfo=UTC)


def make_decision(
    read_plate: str = "WXY1234",
    confidence: float = 0.97,
    snapshot_jpeg: bytes = SNAPSHOT_JPEG,
    decided_at: datetime = DECIDED_AT,
) -> GateDecision:
    return GateDecision(
        gate_id="resident-main",
        gate_type=GateType.RESIDENT,
        read_plate=read_plate,
        match_rule=MatchRule.EXACT,
        confidence=confidence,
        reason=DecisionReason.REGISTERED,
        action=GateAction.OPEN,
        alert_message=None,
        snapshot_jpeg=snapshot_jpeg,
        decided_at=decided_at,
    )
