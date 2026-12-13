from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from backend.gate_actuators import (
    ACTUATOR_FACTORIES,
    ActuatorFactory,
    GateActuator,
    create_actuator,
)
from backend.gate_config import GateConfig, GateType
from backend.gate_rules import RULES_BY_GATE_TYPE, GateRule, find_rule


@dataclass(frozen=True)
class ConfiguredGate:
    config: GateConfig
    rule: GateRule
    actuator: GateActuator


def configure_gates(
    gates: Sequence[GateConfig],
    rules: Mapping[GateType, GateRule] = RULES_BY_GATE_TYPE,
    actuator_factories: Mapping[str, ActuatorFactory] = ACTUATOR_FACTORIES,
) -> list[ConfiguredGate]:
    return [
        ConfiguredGate(
            config=gate,
            rule=find_rule(gate.type, rules),
            actuator=create_actuator(gate, actuator_factories),
        )
        for gate in gates
    ]


def describe_gate(gate: ConfiguredGate) -> str:
    return (
        f"gate {gate.config.id} ({gate.config.name}): "
        f"{gate.config.type} rule, {gate.config.actuator.kind} actuator"
    )
