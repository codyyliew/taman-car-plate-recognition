from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AnyUrl, BaseModel, ConfigDict, Field, UrlConstraints

DEFAULT_PULSE_MS = 1000


class GateType(StrEnum):
    RESIDENT = "resident"
    VISITOR = "visitor"
    EXIT = "exit"


class StrictConfigModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class WebcamSource(StrictConfigModel):
    kind: Literal["webcam"]
    device_index: int = Field(ge=0)


StreamUrl = Annotated[AnyUrl, UrlConstraints(allowed_schemes=["rtsp", "rtsps", "http", "https"])]


class StreamSource(StrictConfigModel):
    kind: Literal["stream"]
    url: StreamUrl


class VideoFileSource(StrictConfigModel):
    kind: Literal["file"]
    path: Path


CameraSource = Annotated[WebcamSource | StreamSource | VideoFileSource, Field(discriminator="kind")]


class SimulatedActuator(StrictConfigModel):
    kind: Literal["simulated"]


ActuatorConfig = Annotated[SimulatedActuator, Field(discriminator="kind")]


class GateConfig(StrictConfigModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)
    name: str = Field(min_length=1, max_length=100)
    type: GateType
    camera: CameraSource
    actuator: ActuatorConfig
    pulse_ms: int = Field(default=DEFAULT_PULSE_MS, gt=0, strict=True)


def find_duplicate_gate_ids(gates: list[GateConfig]) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for gate in gates:
        if gate.id in seen:
            duplicates.add(gate.id)
        seen.add(gate.id)
    return duplicates


def require_unique_gate_ids(gates: list[GateConfig]) -> list[GateConfig]:
    duplicates = find_duplicate_gate_ids(gates)
    if duplicates:
        raise ValueError(f"duplicate gate ids: {', '.join(sorted(duplicates))}")
    return gates
