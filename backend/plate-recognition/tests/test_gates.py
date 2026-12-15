import json
import logging

import pytest

from backend.config import get_settings
from backend.gate_config import GateType
from backend.gate_rules import (
    RULES_BY_GATE_TYPE,
    ExitGateRule,
    GateAction,
    ResidentGateRule,
    UnknownGateTypeError,
    VisitorGateRule,
    find_rule,
)
from backend.gates import configure_gates
from backend.main import main


def test_three_configured_gates_each_resolve_to_their_type_rule(service_environment):
    gates = configure_gates(get_settings().gates)
    assert [(gate.config.id, type(gate.rule)) for gate in gates] == [
        ("resident-main", ResidentGateRule),
        ("visitor-main", VisitorGateRule),
        ("exit-main", ExitGateRule),
    ]


@pytest.mark.parametrize(
    ("gate_type", "registered_action", "unregistered_action"),
    [
        (GateType.RESIDENT, GateAction.OPEN, GateAction.ALERT),
        (GateType.VISITOR, GateAction.LOG, GateAction.ALERT),
        (GateType.EXIT, GateAction.LOG, GateAction.LOG),
    ],
)
def test_each_gate_type_rule_decides_its_action(gate_type, registered_action, unregistered_action):
    rule = find_rule(gate_type)
    assert rule.decide(is_registered=True) == registered_action
    assert rule.decide(is_registered=False) == unregistered_action


def test_every_gate_type_has_a_registered_rule():
    assert set(RULES_BY_GATE_TYPE) == set(GateType)


def test_a_gate_type_without_a_registered_rule_is_refused(service_environment):
    rules_without_exit = {
        GateType.RESIDENT: ResidentGateRule(),
        GateType.VISITOR: VisitorGateRule(),
    }
    with pytest.raises(UnknownGateTypeError, match="exit"):
        configure_gates(get_settings().gates, rules_without_exit)


def test_service_starts_all_configured_gates_without_logging_camera_secrets(
    service_environment, three_gates, caplog
):
    three_gates[1]["camera"]["url"] = "rtsp://admin:camera-secret@camera.test/visitor"
    service_environment.setenv("GATES", json.dumps(three_gates))
    service_environment.setattr("backend.main.run_gates", lambda gates, run: None)
    service_environment.setattr("backend.main.create_fast_alpr_reader", lambda *models: None)
    with caplog.at_level(logging.INFO, logger="plate-recognition"):
        main()
    assert [message for message in caplog.messages if message.startswith("gate ")] == [
        "gate resident-main (Resident gate): resident rule, simulated actuator",
        "gate visitor-main (Visitor gate): visitor rule, simulated actuator",
        "gate exit-main (Exit gate): exit rule, simulated actuator",
    ]
    assert "camera-secret" not in caplog.text
