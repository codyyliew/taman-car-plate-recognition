from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol

from backend.gate_config import GateType


class GateAction(StrEnum):
    OPEN = "open"
    ALERT = "alert"
    LOG = "log"


class GateRule(Protocol):
    def decide(self, is_registered: bool) -> GateAction: ...


class ResidentGateRule:
    def decide(self, is_registered: bool) -> GateAction:
        return GateAction.OPEN if is_registered else GateAction.ALERT


class VisitorGateRule:
    def decide(self, is_registered: bool) -> GateAction:
        return GateAction.LOG if is_registered else GateAction.ALERT


class ExitGateRule:
    def decide(self, is_registered: bool) -> GateAction:
        return GateAction.LOG


class UnknownGateTypeError(LookupError):
    def __init__(self, gate_type: str) -> None:
        super().__init__(f"no rule registered for gate type '{gate_type}'")


RULES_BY_GATE_TYPE: Mapping[GateType, GateRule] = MappingProxyType(
    {
        GateType.RESIDENT: ResidentGateRule(),
        GateType.VISITOR: VisitorGateRule(),
        GateType.EXIT: ExitGateRule(),
    }
)


def find_rule(
    gate_type: GateType, rules: Mapping[GateType, GateRule] = RULES_BY_GATE_TYPE
) -> GateRule:
    if gate_type not in rules:
        raise UnknownGateTypeError(gate_type)
    return rules[gate_type]
