import base64
import json

import httpx

from backend.events.upload import ApiEventClient

DEVICE_KEY = "device-key-under-test"
API_URL = "http://api.test:8000/"


class FakeEventsApi:
    def __init__(self) -> None:
        self.is_reachable = True
        self.loses_responses = False
        self.refused_plates: set[str] = set()
        self.refusal_status = 422
        self.admin_log: dict[str, dict[str, object]] = {}
        self.snapshots: dict[str, bytes] = {}
        self.received_event_ids: list[str] = []

    def _store(self, body: dict[str, object]) -> httpx.Response:
        event_id = str(body["event_id"])
        if event_id in self.admin_log:
            return httpx.Response(200, json={"id": 1, "event_id": event_id})
        self.admin_log[event_id] = body
        if body["snapshot_jpeg"] is not None:
            self.snapshots[event_id] = base64.b64decode(str(body["snapshot_jpeg"]))
        return httpx.Response(201, json={"id": 1, "event_id": event_id})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not self.is_reachable:
            raise httpx.ConnectError("api unreachable", request=request)
        if request.headers.get("Authorization") != f"Bearer {DEVICE_KEY}":
            return httpx.Response(401)
        body = json.loads(request.content)
        self.received_event_ids.append(str(body["event_id"]))
        if body["plate_read"] in self.refused_plates:
            return httpx.Response(self.refusal_status)
        response = self._store(body)
        if self.loses_responses:
            raise httpx.ReadError("connection dropped", request=request)
        return response


def event_client_for(api: FakeEventsApi, device_key: str = DEVICE_KEY) -> ApiEventClient:
    return ApiEventClient(
        httpx.Client(
            base_url=API_URL,
            headers={"Authorization": f"Bearer {device_key}"},
            transport=httpx.MockTransport(api),
        )
    )
