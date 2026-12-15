import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from backend.config import get_settings
from backend.gate_config import GateType, StreamSource, VideoFileSource, WebcamSource


def set_gates(environment: pytest.MonkeyPatch, gates: list[dict[str, object]]) -> None:
    environment.setenv("GATES", json.dumps(gates))


def test_three_gates_load_from_config_with_their_types(service_environment):
    gates = get_settings().gates
    assert [(gate.id, gate.name, gate.type) for gate in gates] == [
        ("resident-main", "Resident gate", GateType.RESIDENT),
        ("visitor-main", "Visitor gate", GateType.VISITOR),
        ("exit-main", "Exit gate", GateType.EXIT),
    ]


def test_each_gate_loads_its_camera_source_and_actuator(service_environment):
    resident, visitor, exit_gate = get_settings().gates
    assert resident.camera == WebcamSource(kind="webcam", device_index=0)
    assert isinstance(visitor.camera, StreamSource)
    assert str(visitor.camera.url) == "rtsp://camera.test:554/visitor"
    assert exit_gate.camera == VideoFileSource(kind="file", path=Path("samples/exit.mp4"))
    assert {gate.actuator.kind for gate in (resident, visitor, exit_gate)} == {"simulated"}


@pytest.mark.parametrize(
    ("index", "overrides", "reason"),
    [
        (0, {"type": "carpark"}, r"gates\.0\.type"),
        (0, {"camera": {"kind": "drone"}}, r"gates\.0\.camera"),
        (0, {"camera": {"kind": "webcam", "device_index": -1}}, r"device_index"),
        (1, {"camera": {"kind": "stream", "url": "ftp://camera.test/visitor"}}, r"url"),
        (0, {"actuator": {"kind": "relay"}}, r"gates\.0\.actuator"),
        (0, {"id": "Resident Gate"}, r"gates\.0\.id"),
        (0, {"name": ""}, r"gates\.0\.name"),
        (0, {"colour": "red"}, r"gates\.0\.colour"),
        (1, {"id": "resident-main"}, r"duplicate gate ids: resident-main"),
        (0, {"pulse_ms": 0}, r"gates\.0\.pulse_ms"),
        (0, {"pulse_ms": True}, r"gates\.0\.pulse_ms"),
        (0, {"pulse_ms": "1000"}, r"gates\.0\.pulse_ms"),
    ],
    ids=[
        "unknown-gate-type",
        "unknown-camera-kind",
        "negative-webcam-index",
        "unsupported-stream-scheme",
        "unknown-actuator-kind",
        "id-not-a-slug",
        "empty-name",
        "unknown-field",
        "duplicate-id",
        "zero-pulse",
        "boolean-pulse",
        "text-pulse",
    ],
)
def test_invalid_gate_config_is_refused(service_environment, three_gates, index, overrides, reason):
    three_gates[index].update(overrides)
    set_gates(service_environment, three_gates)
    with pytest.raises(ValidationError, match=reason):
        get_settings()


def test_each_gate_takes_its_pulse_length_from_config(service_environment, three_gates):
    three_gates[0]["pulse_ms"] = 2500
    set_gates(service_environment, three_gates)

    assert [gate.pulse_ms for gate in get_settings().gates] == [2500, 1000, 1000]


def test_empty_gate_list_is_refused(service_environment):
    set_gates(service_environment, [])
    with pytest.raises(ValidationError):
        get_settings()


def test_gates_env_that_is_not_json_is_refused(service_environment):
    service_environment.setenv("GATES", "not json")
    with pytest.raises(SettingsError):
        get_settings()


@pytest.mark.parametrize("raw_gates", ['{"id": "resident-main"}', '[{"id": "resident-main"}]'])
def test_gates_env_of_the_wrong_shape_is_refused(service_environment, raw_gates):
    service_environment.setenv("GATES", raw_gates)
    with pytest.raises(ValidationError):
        get_settings()


def test_missing_gates_env_is_refused(service_environment):
    service_environment.delenv("GATES")
    with pytest.raises(ValidationError):
        get_settings()


def test_refused_camera_url_does_not_echo_its_credentials(service_environment, three_gates):
    three_gates[1]["camera"]["url"] = "ftp://admin:camera-secret@camera.test/visitor"
    set_gates(service_environment, three_gates)
    with pytest.raises(ValidationError) as refusal:
        get_settings()
    assert "camera-secret" not in str(refusal.value)
