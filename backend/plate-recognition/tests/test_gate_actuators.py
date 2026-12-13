import logging
from typing import Literal

import pytest

from backend.config import get_settings
from backend.gate_actuators import (
    ACTUATOR_FACTORIES,
    InvalidPulseError,
    SimulatedGateActuator,
    UnknownActuatorKindError,
    create_actuator,
)
from backend.gate_config import GateConfig, StrictConfigModel
from backend.gates import configure_gates


class RelayActuatorConfig(StrictConfigModel):
    kind: Literal["relay"]


class RecordingRelay:
    def __init__(self, gate_id: str) -> None:
        self.gate_id = gate_id
        self.pulses_ms: list[int] = []

    def open(self, pulse_ms: int) -> None:
        self.pulses_ms.append(pulse_ms)


def with_relay_actuator(gate: GateConfig) -> GateConfig:
    return gate.model_copy(update={"actuator": RelayActuatorConfig(kind="relay")})


def test_every_configured_gate_gets_a_simulated_actuator(service_environment):
    gates = configure_gates(get_settings().gates)

    assert [(type(gate.actuator), gate.actuator.gate_id) for gate in gates] == [
        (SimulatedGateActuator, "resident-main"),
        (SimulatedGateActuator, "visitor-main"),
        (SimulatedGateActuator, "exit-main"),
    ]


def test_simulated_actuator_logs_the_gate_opening(caplog):
    actuator = SimulatedGateActuator("resident-main")

    with caplog.at_level(logging.INFO, logger="plate-recognition.actuator"):
        actuator.open(pulse_ms=800)

    assert caplog.messages == ["gate resident-main OPEN for 800 ms (simulated), then CLOSED"]


@pytest.mark.parametrize("pulse_ms", [0, -1])
def test_simulated_actuator_refuses_a_pulse_that_is_not_positive(pulse_ms, caplog):
    actuator = SimulatedGateActuator("resident-main")

    with (
        caplog.at_level(logging.INFO, logger="plate-recognition.actuator"),
        pytest.raises(InvalidPulseError),
    ):
        actuator.open(pulse_ms)
    assert caplog.messages == []


def test_swapping_the_actuator_is_a_config_change(service_environment):
    resident = with_relay_actuator(get_settings().gates[0])
    factories = {**ACTUATOR_FACTORIES, "relay": lambda gate: RecordingRelay(gate.id)}

    actuator = create_actuator(resident, factories)
    actuator.open(pulse_ms=500)

    assert isinstance(actuator, RecordingRelay)
    assert actuator.pulses_ms == [500]


def test_an_actuator_kind_without_a_registered_factory_is_refused(service_environment):
    resident = with_relay_actuator(get_settings().gates[0])

    with pytest.raises(UnknownActuatorKindError, match="relay"):
        create_actuator(resident)
