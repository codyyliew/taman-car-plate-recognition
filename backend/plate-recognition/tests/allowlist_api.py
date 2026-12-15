import hashlib
import json

import httpx

from backend.allowlist.client import ApiAllowlistClient

DEVICE_KEY = "device-key-under-test"
API_URL = "http://api.test:8000/"


class FakeAllowlistApi:
    def __init__(self, plates: list[str]) -> None:
        self.plates = plates
        self.is_reachable = True
        self.requests: list[httpx.Request] = []

    @property
    def entity_tag(self) -> str:
        return '"' + hashlib.sha256("\n".join(self.plates).encode()).hexdigest() + '"'

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.is_reachable:
            raise httpx.ConnectError("api unreachable", request=request)
        if request.headers.get("Authorization") != f"Bearer {DEVICE_KEY}":
            return httpx.Response(401)
        headers = {"ETag": self.entity_tag}
        if request.headers.get("If-None-Match") == self.entity_tag:
            return httpx.Response(304, headers=headers)
        body = {"version": self.entity_tag.strip('"'), "plates": self.plates}
        return httpx.Response(200, headers=headers, content=json.dumps(body))


def client_for(api: FakeAllowlistApi, device_key: str = DEVICE_KEY) -> ApiAllowlistClient:
    return ApiAllowlistClient(
        httpx.Client(
            base_url=API_URL,
            headers={"Authorization": f"Bearer {device_key}"},
            transport=httpx.MockTransport(api),
        )
    )
