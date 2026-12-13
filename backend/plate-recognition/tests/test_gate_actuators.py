import logging
from typing import Annotated, Literal

import pytest
from pydantic import Field

from backend.config import get_settings
from backend.gate_actuators import (
    ACTUATOR_FACTORIES,
    InvalidPulseError,
    SimulatedGateActuator,
    UnknownActuatorKindError,
    create_actuator,
)
from backend.gate_config import GateConfig, SimulatedActuator, StrictConfigModel
from backend.gates import configure_gates


class RelayActuatorConfig(StrictConfigModel):
    kind: Literal["relay"]


class RecordingRelay:
    def __init__(self, gate_id: str) -> None:
        self.gate_id = gate_id
        self.pulses_ms: list[int] = []

    def open(self, pulse_ms: int) -> None:
        self.pulses_ms.append(pulse_ms)


class GateConfigWithRelay(GateConfig):
    actuator: Annotated[SimulatedActuator | RelayActuatorConfig, Field(discriminator="kind")]


def relay_gate_config(three_gates: list[dict[str, object]]) -> GateConfigWithRelay:
    return GateConfigWithRelay.model_validate({**three_gates[0], "actuator": {"kind": "relay"}})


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


@pytest.mark.parametrize("pulse_ms", [0, -1, True, 1.5, float("nan"), "5"])
def test_simulated_actuator_refuses_a_pulse_that_is_not_a_positive_whole_number(pulse_ms, caplog):
    actuator = SimulatedGateActuator("resident-main")

    with (
        caplog.at_level(logging.INFO, logger="plate-recognition.actuator"),
        pytest.raises(InvalidPulseError),
    ):
        actuator.open(pulse_ms)
    assert caplog.messages == []


def test_swapping_the_actuator_is_a_config_change(three_gates):
    factories = {**ACTUATOR_FACTORIES, "relay": lambda gate: RecordingRelay(gate.id)}

    [resident] = configure_gates([relay_gate_config(three_gates)], actuator_factories=factories)
    actuator = resident.actuator
    actuator.open(pulse_ms=500)

    assert isinstance(actuator, RecordingRelay)
    assert actuator.pulses_ms == [500]


def test_an_actuator_kind_without_a_registered_factory_is_refused(three_gates):
    with pytest.raises(UnknownActuatorKindError, match="relay"):
        create_actuator(relay_gate_config(three_gates))
