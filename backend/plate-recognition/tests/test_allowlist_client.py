import httpx
import pytest
from allowlist_api import API_URL, DEVICE_KEY, FakeAllowlistApi, client_for
from pydantic import ValidationError

from backend.allowlist.client import (
    ApiAllowlistClient,
    MissingEntityTagError,
    create_api_client,
)
from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot


def test_first_fetch_asks_without_a_version_and_returns_the_list():
    api = FakeAllowlistApi(["ABC1234", "WXY1234"])

    fetched = client_for(api).fetch(EMPTY_ALLOWLIST)

    assert fetched == AllowlistSnapshot(api.entity_tag, ("ABC1234", "WXY1234"))
    assert "If-None-Match" not in api.requests[0].headers
    assert api.requests[0].url == "http://api.test:8000/device/allowlist"


def test_an_unchanged_list_is_not_downloaded_again():
    api = FakeAllowlistApi(["ABC1234"])
    current = AllowlistSnapshot(api.entity_tag, ("ABC1234",))

    assert client_for(api).fetch(current) is current
    assert api.requests[0].headers["If-None-Match"] == api.entity_tag


def test_a_changed_list_replaces_the_current_one():
    api = FakeAllowlistApi(["ABC1234", "WXY1234"])
    client = client_for(api)
    current = client.fetch(EMPTY_ALLOWLIST)
    api.plates = ["ABC1234"]

    assert client.fetch(current) == AllowlistSnapshot(api.entity_tag, ("ABC1234",))


def test_a_rejected_device_key_raises():
    with pytest.raises(httpx.HTTPStatusError):
        client_for(FakeAllowlistApi(["ABC1234"]), device_key="wrong").fetch(EMPTY_ALLOWLIST)


def test_an_unreachable_api_raises():
    api = FakeAllowlistApi(["ABC1234"])
    api.is_reachable = False

    with pytest.raises(httpx.ConnectError):
        client_for(api).fetch(EMPTY_ALLOWLIST)


def answering(response: httpx.Response) -> ApiAllowlistClient:
    transport = httpx.MockTransport(lambda _request: response)
    return ApiAllowlistClient(httpx.Client(base_url=API_URL, transport=transport))


def test_a_list_without_an_etag_is_refused():
    response = httpx.Response(200, json={"version": "v1", "plates": ["ABC1234"]})

    with pytest.raises(MissingEntityTagError):
        answering(response).fetch(EMPTY_ALLOWLIST)


def test_a_malformed_list_is_refused():
    response = httpx.Response(200, headers={"ETag": '"v1"'}, json={"plates": "ABC1234"})

    with pytest.raises(ValidationError):
        answering(response).fetch(EMPTY_ALLOWLIST)


def test_the_api_client_sends_the_device_key_as_a_bearer_token():
    client = create_api_client(API_URL, DEVICE_KEY)

    assert client.headers["Authorization"] == f"Bearer {DEVICE_KEY}"
    assert client.base_url == API_URL
