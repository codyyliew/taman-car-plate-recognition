from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from backend.gate_config import GateConfig, GateType
from backend.gate_rules import RULES_BY_GATE_TYPE, GateRule, find_rule


@dataclass(frozen=True)
class ConfiguredGate:
    config: GateConfig
    rule: GateRule


def configure_gates(
    gates: Sequence[GateConfig], rules: Mapping[GateType, GateRule] = RULES_BY_GATE_TYPE
) -> list[ConfiguredGate]:
    return [ConfiguredGate(config=gate, rule=find_rule(gate.type, rules)) for gate in gates]


def describe_gate(gate: ConfiguredGate) -> str:
    return f"gate {gate.config.id} ({gate.config.name}): {gate.config.type} rule"
