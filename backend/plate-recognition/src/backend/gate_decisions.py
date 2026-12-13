import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

from backend.gate_config import GateType
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate
from backend.plates.matching import MatchRule, PlateMatch, PlateMatcher

MIN_CONFIDENCE_TO_TRUST_MATCH = 0.9

ALERT_MESSAGES_BY_GATE_TYPE: Mapping[GateType, str] = MappingProxyType(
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


@dataclass(frozen=True)
class VehicleRead:
    plate_text: str
    confidence: float
    snapshot_jpeg: bytes
    seen_at: datetime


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
    snapshot_jpeg: bytes
    decided_at: datetime


def is_confident(confidence: float, min_confidence: float) -> bool:
    return math.isfinite(confidence) and confidence >= min_confidence


def classify_read(match: PlateMatch, confidence: float, min_confidence: float) -> DecisionReason:
    if match.rule == MatchRule.AMBIGUOUS:
        return DecisionReason.AMBIGUOUS_MATCH
    if not match.is_matched:
        return DecisionReason.UNREGISTERED
    if not is_confident(confidence, min_confidence):
        return DecisionReason.LOW_CONFIDENCE
    return DecisionReason.REGISTERED


def alert_message_for(gate_type: GateType, action: GateAction) -> str | None:
    if action != GateAction.ALERT:
        return None
    return ALERT_MESSAGES_BY_GATE_TYPE[gate_type]


def decide_gate_action(
    gate: ConfiguredGate,
    matcher: PlateMatcher,
    vehicle_read: VehicleRead,
    min_confidence: float = MIN_CONFIDENCE_TO_TRUST_MATCH,
) -> GateDecision:
    match = matcher.match(vehicle_read.plate_text)
    reason = classify_read(match, vehicle_read.confidence, min_confidence)
    action = gate.rule.decide(is_registered=reason == DecisionReason.REGISTERED)
    return GateDecision(
        gate_id=gate.config.id,
        gate_type=gate.config.type,
        read_plate=match.read_plate,
        match_rule=match.rule,
        confidence=vehicle_read.confidence,
        reason=reason,
        action=action,
        alert_message=alert_message_for(gate.config.type, action),
        snapshot_jpeg=vehicle_read.snapshot_jpeg,
        decided_at=vehicle_read.seen_at,
    )
