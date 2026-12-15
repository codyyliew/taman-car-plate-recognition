from dataclasses import dataclass

from fastapi.testclient import TestClient
from sign_in import signed_in_as
from sqlalchemy import Engine


@dataclass
class GateWithDevices:
    committee: TestClient
    gate_id: int
    keys: list[str]


def gate_with_devices(
    client: TestClient, engine: Engine, gate_name: str = "Front", device_count: int = 1
) -> GateWithDevices:
    committee = signed_in_as(client, engine, "committee")
    gate_id = committee.post("/gates", json={"name": gate_name, "type": "resident"}).json()["id"]
    keys = [
        committee.post("/gate-devices", json={"gate_id": gate_id, "name": f"Camera {n}"}).json()[
            "key"
        ]
        for n in range(device_count)
    ]
    return GateWithDevices(committee, gate_id, keys)


def as_device(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}
