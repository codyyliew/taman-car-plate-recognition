import logging
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Protocol

from backend.gate_config import GateConfig

logger = logging.getLogger("plate-recognition.actuator")


class GateActuator(Protocol):
    def open(self, pulse_ms: int) -> None: ...


class InvalidPulseError(ValueError):
    def __init__(self, pulse_ms: object) -> None:
        super().__init__(
            f"gate pulse must be a positive whole number of milliseconds, got {pulse_ms!r}"
        )


class UnknownActuatorKindError(LookupError):
    def __init__(self, kind: str) -> None:
        super().__init__(f"no actuator registered for kind '{kind}'")


def is_positive_whole_number(value: object) -> bool:
    return type(value) is int and value > 0


def require_positive_pulse(pulse_ms: int) -> int:
    if not is_positive_whole_number(pulse_ms):
        raise InvalidPulseError(pulse_ms)
    return pulse_ms


class SimulatedGateActuator:
    def __init__(self, gate_id: str) -> None:
        self.gate_id = gate_id

    def open(self, pulse_ms: int) -> None:
        require_positive_pulse(pulse_ms)
        logger.info("gate %s OPEN for %d ms (simulated), then CLOSED", self.gate_id, pulse_ms)


ActuatorFactory = Callable[[GateConfig], GateActuator]

ACTUATOR_FACTORIES: Mapping[str, ActuatorFactory] = MappingProxyType(
    {"simulated": lambda gate: SimulatedGateActuator(gate.id)}
)


def create_actuator(
    gate: GateConfig, factories: Mapping[str, ActuatorFactory] = ACTUATOR_FACTORIES
) -> GateActuator:
    kind = gate.actuator.kind
    if kind not in factories:
        raise UnknownActuatorKindError(kind)
    return factories[kind](gate)
