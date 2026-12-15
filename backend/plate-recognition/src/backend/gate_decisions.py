import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

from backend.gate_config import GateType
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate
from backend.plates.matching import MatchRule, PlateMatch, PlateMatcher
from backend.plates.normalise import InvalidPlateError

MIN_CONFIDENCE_TO_TRUST_MATCH = 0.9

UNREGISTERED_ALERTS_BY_GATE_TYPE: Mapping[GateType, str] = MappingProxyType(
    {
        GateType.RESIDENT: "Unregistered vehicle at resident gate",
        GateType.VISITOR: "Unregistered visitor",
    }
)


class DecisionReason(StrEnum):
    REGISTERED = "registered"
    UNREGISTERED = "unregistered"
    AMBIGUOUS_MATCH = "ambiguous_match"
    LOW_CONFIDENCE = "low_confidence"
    UNREADABLE = "unreadable"


class NaiveSeenAtError(ValueError):
    def __init__(self, seen_at: datetime) -> None:
        super().__init__(f"a read needs a timezone-aware time, got {seen_at.isoformat()}")


@dataclass(frozen=True)
class VehicleRead:
    plate_text: str
    confidence: float
    snapshot_jpeg: bytes = field(repr=False)
    seen_at: datetime

    def __post_init__(self) -> None:
        if self.seen_at.utcoffset() is None:
            raise NaiveSeenAtError(self.seen_at)


@dataclass(frozen=True)
class GateDecision:
    gate_id: str
    gate_type: GateType
    read_plate: str
    match_rule: MatchRule
    confidence: float
    reason: DecisionReason
    action: GateAction
    alert_message: str | None
    snapshot_jpeg: bytes = field(repr=False)
    decided_at: datetime


def is_confident(confidence: float, min_confidence: float) -> bool:
    return math.isfinite(confidence) and min_confidence <= confidence <= 1.0


def classify_read(match: PlateMatch, confidence: float, min_confidence: float) -> DecisionReason:
    if match.rule == MatchRule.AMBIGUOUS:
        return DecisionReason.AMBIGUOUS_MATCH
    if not match.is_matched:
        return DecisionReason.UNREGISTERED
    if not is_confident(confidence, min_confidence):
        return DecisionReason.LOW_CONFIDENCE
    return DecisionReason.REGISTERED


def alert_message_for(
    gate_type: GateType, reason: DecisionReason, action: GateAction
) -> str | None:
    if action != GateAction.ALERT:
        return None
    if reason == DecisionReason.UNREGISTERED:
        return UNREGISTERED_ALERTS_BY_GATE_TYPE.get(
            gate_type, f"Unregistered vehicle at {gate_type} gate"
        )
    return f"Unconfirmed plate at {gate_type} gate"


def match_and_classify(
    matcher: PlateMatcher, vehicle_read: VehicleRead, min_confidence: float
) -> tuple[PlateMatch, DecisionReason]:
    try:
        match = matcher.match(vehicle_read.plate_text)
    except InvalidPlateError:
        return PlateMatch(
            vehicle_read.plate_text, MatchRule.NO_MATCH, ()
        ), DecisionReason.UNREADABLE
    return match, classify_read(match, vehicle_read.confidence, min_confidence)


def decide_gate_action(
    gate: ConfiguredGate,
    matcher: PlateMatcher,
    vehicle_read: VehicleRead,
    min_confidence: float = MIN_CONFIDENCE_TO_TRUST_MATCH,
) -> GateDecision:
    match, reason = match_and_classify(matcher, vehicle_read, min_confidence)
    action = gate.rule.decide(is_registered=reason == DecisionReason.REGISTERED)
    return GateDecision(
        gate_id=gate.config.id,
        gate_type=gate.config.type,
        read_plate=match.read_plate,
        match_rule=match.rule,
        confidence=vehicle_read.confidence,
        reason=reason,
        action=action,
        alert_message=alert_message_for(gate.config.type, reason, action),
        snapshot_jpeg=vehicle_read.snapshot_jpeg,
        decided_at=vehicle_read.seen_at,
    )
