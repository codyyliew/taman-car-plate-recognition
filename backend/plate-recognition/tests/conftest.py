import copy
import json

import pytest

THREE_GATES = [
    {
        "id": "resident-main",
        "name": "Resident gate",
        "type": "resident",
        "camera": {"kind": "webcam", "device_index": 0},
        "actuator": {"kind": "simulated"},
    },
    {
        "id": "visitor-main",
        "name": "Visitor gate",
        "type": "visitor",
        "camera": {"kind": "stream", "url": "rtsp://camera.test:554/visitor"},
        "actuator": {"kind": "simulated"},
    },
    {
        "id": "exit-main",
        "name": "Exit gate",
        "type": "exit",
        "camera": {"kind": "file", "path": "samples/exit.mp4"},
        "actuator": {"kind": "simulated"},
    },
]


@pytest.fixture
def three_gates() -> list[dict[str, object]]:
    return copy.deepcopy(THREE_GATES)


@pytest.fixture
def service_environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("API_URL", "http://api.test:8000")
    monkeypatch.setenv("DEVICE_KEY", "test-key")
    monkeypatch.setenv("GATES", json.dumps(THREE_GATES))
    return monkeypatch
