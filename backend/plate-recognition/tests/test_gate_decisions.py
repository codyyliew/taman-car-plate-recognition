import math
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from backend.gate_config import GateConfig
from backend.gate_decisions import (
    MIN_CONFIDENCE_TO_TRUST_MATCH,
    DecisionReason,
    NaiveReadTimeError,
    VehicleRead,
    decide_gate_action,
)
from backend.gate_rules import GateAction, ResidentGateRule
from backend.gates import ConfiguredGate, configure_gates
from backend.plates.matching import MatchRule, PlateMatcher

REGISTERED_PLATE = "WXY1234"
SNAPSHOT = b"\xff\xd8jpeg"
SEEN_AT = datetime(2026, 12, 13, 7, 0, tzinfo=UTC)
CONFIDENT = 0.97
NOT_CONFIDENT = 0.5


@pytest.fixture
def gates_by_type(three_gates) -> dict[str, ConfiguredGate]:
    configured = configure_gates([GateConfig.model_validate(gate) for gate in three_gates])
    return {gate.config.type: gate for gate in configured}


@pytest.fixture
def matcher() -> PlateMatcher:
    return PlateMatcher([REGISTERED_PLATE, "ABC1234", "ABC1Z34"])


def read_plate(plate_text: str, confidence: float) -> VehicleRead:
    return VehicleRead(plate_text, confidence, SNAPSHOT, SEEN_AT)


RESIDENT_ALERT = "Unregistered vehicle at resident gate"
VISITOR_ALERT = "Unregistered visitor"
RESIDENT_UNCONFIRMED = "Unconfirmed plate at resident gate"
VISITOR_UNCONFIRMED = "Unconfirmed plate at visitor gate"


@dataclass(frozen=True)
class ReadCase:
    gate_type: str
    plate: str
    confidence: float
    action: GateAction
    reason: DecisionReason
    alert: str | None


GATE_TYPE_CASES = [
    ReadCase("resident", "WXY 1234", CONFIDENT, GateAction.OPEN, DecisionReason.REGISTERED, None),
    ReadCase(
        "resident",
        "JKL9876",
        CONFIDENT,
        GateAction.ALERT,
        DecisionReason.UNREGISTERED,
        RESIDENT_ALERT,
    ),
    ReadCase(
        "resident",
        "WXY1234",
        NOT_CONFIDENT,
        GateAction.ALERT,
        DecisionReason.LOW_CONFIDENCE,
        RESIDENT_UNCONFIRMED,
    ),
    ReadCase("visitor", "WXY1234", CONFIDENT, GateAction.LOG, DecisionReason.REGISTERED, None),
    ReadCase(
        "visitor",
        "JKL9876",
        CONFIDENT,
        GateAction.ALERT,
        DecisionReason.UNREGISTERED,
        VISITOR_ALERT,
    ),
    ReadCase(
        "visitor",
        "WXY1234",
        NOT_CONFIDENT,
        GateAction.ALERT,
        DecisionReason.LOW_CONFIDENCE,
        VISITOR_UNCONFIRMED,
    ),
    ReadCase("exit", "WXY1234", CONFIDENT, GateAction.LOG, DecisionReason.REGISTERED, None),
    ReadCase("exit", "JKL9876", CONFIDENT, GateAction.LOG, DecisionReason.UNREGISTERED, None),
    ReadCase("exit", "WXY1234", NOT_CONFIDENT, GateAction.LOG, DecisionReason.LOW_CONFIDENCE, None),
]


@pytest.mark.parametrize("case", GATE_TYPE_CASES)
def test_each_gate_type_decides_registered_unregistered_and_low_confidence_reads(
    gates_by_type, matcher, case
):
    gate = gates_by_type[case.gate_type]
    decision = decide_gate_action(gate, matcher, read_plate(case.plate, case.confidence))

    assert (decision.action, decision.reason, decision.alert_message) == (
        case.action,
        case.reason,
        case.alert,
    )


@pytest.mark.parametrize(
    "confidence",
    [0.0, MIN_CONFIDENCE_TO_TRUST_MATCH - 0.001, math.nan, -math.inf, math.inf, 1.5, 95.0],
)
def test_a_read_below_the_confidence_threshold_never_opens_the_gate(
    gates_by_type, matcher, confidence
):
    decision = decide_gate_action(
        gates_by_type["resident"], matcher, read_plate(REGISTERED_PLATE, confidence)
    )

    assert decision.action != GateAction.OPEN
    assert decision.reason == DecisionReason.LOW_CONFIDENCE


def test_a_read_at_the_confidence_threshold_opens_the_resident_gate(gates_by_type, matcher):
    read = read_plate(REGISTERED_PLATE, MIN_CONFIDENCE_TO_TRUST_MATCH)

    assert decide_gate_action(gates_by_type["resident"], matcher, read).action == GateAction.OPEN


def test_an_ambiguous_look_alike_never_opens_the_gate_even_when_confident(gates_by_type, matcher):
    decision = decide_gate_action(gates_by_type["resident"], matcher, read_plate("A8C1234", 1.0))

    assert decision.match_rule == MatchRule.AMBIGUOUS
    assert decision.reason == DecisionReason.AMBIGUOUS_MATCH
    assert decision.action == GateAction.ALERT
    assert decision.alert_message == RESIDENT_UNCONFIRMED


def test_a_single_confident_look_alike_match_opens_the_resident_gate(gates_by_type, matcher):
    decision = decide_gate_action(gates_by_type["resident"], matcher, read_plate("WXYI234", 1.0))

    assert decision.match_rule == MatchRule.LOOK_ALIKE
    assert decision.action == GateAction.OPEN


def test_the_decision_records_gate_read_match_confidence_and_snapshot(gates_by_type, matcher):
    decision = decide_gate_action(gates_by_type["resident"], matcher, read_plate("wxy-1234", 0.93))

    assert decision.gate_id == "resident-main"
    assert decision.gate_type == "resident"
    assert decision.read_plate == REGISTERED_PLATE
    assert decision.match_rule == MatchRule.EXACT
    assert decision.confidence == 0.93
    assert decision.snapshot_jpeg == SNAPSHOT
    assert decision.decided_at == SEEN_AT


@pytest.mark.parametrize(
    ("gate_type", "outcome"),
    [
        ("resident", (GateAction.ALERT, RESIDENT_UNCONFIRMED)),
        ("visitor", (GateAction.ALERT, VISITOR_UNCONFIRMED)),
        ("exit", (GateAction.LOG, None)),
    ],
)
@pytest.mark.parametrize("plate_text", ["", "???", "WXY1234\u00e9"])
def test_an_unreadable_plate_is_still_decided_and_never_opens(
    gates_by_type, matcher, gate_type, outcome, plate_text
):
    decision = decide_gate_action(gates_by_type[gate_type], matcher, read_plate(plate_text, 1.0))

    assert (decision.reason, decision.match_rule) == (DecisionReason.UNREADABLE, MatchRule.NO_MATCH)
    assert (decision.action, decision.alert_message) == outcome
    assert decision.read_plate == plate_text


def test_an_alerting_rule_on_a_gate_type_without_a_custom_message_still_names_the_gate(
    gates_by_type, matcher
):
    exit_gate = gates_by_type["exit"]
    alerting_exit = ConfiguredGate(
        config=exit_gate.config, rule=ResidentGateRule(), actuator=exit_gate.actuator
    )

    decision = decide_gate_action(alerting_exit, matcher, read_plate("JKL9876", CONFIDENT))

    assert decision.alert_message == "Unregistered vehicle at exit gate"


def test_a_decision_repr_never_includes_the_snapshot(gates_by_type, matcher):
    decision = decide_gate_action(
        gates_by_type["resident"], matcher, read_plate(REGISTERED_PLATE, 1.0)
    )

    assert "jpeg" not in repr(decision)
    assert "jpeg" not in repr(read_plate(REGISTERED_PLATE, 1.0))


def test_a_read_without_a_time_zone_is_refused_before_it_reaches_a_decision():
    with pytest.raises(NaiveReadTimeError):
        VehicleRead(REGISTERED_PLATE, CONFIDENT, SNAPSHOT, datetime(2026, 12, 13, 7, 0))
