import httpx
from pydantic import BaseModel

from backend.allowlist.snapshot import AllowlistSnapshot

ALLOWLIST_PATH = "/device/allowlist"


class AllowlistResponse(BaseModel):
    version: str
    plates: list[str]


class MissingEntityTagError(RuntimeError):
    pass


def create_api_client(api_url: str, device_key: str) -> httpx.Client:
    return httpx.Client(base_url=api_url, headers={"Authorization": f"Bearer {device_key}"})


def conditional_headers(current: AllowlistSnapshot) -> dict[str, str]:
    if current.entity_tag is None:
        return {}
    return {"If-None-Match": current.entity_tag}


def snapshot_from(response: httpx.Response) -> AllowlistSnapshot:
    entity_tag = response.headers.get("ETag")
    if not entity_tag:
        raise MissingEntityTagError("the api answered the allowlist without an ETag")
    allowlist = AllowlistResponse.model_validate_json(response.content)
    return AllowlistSnapshot(entity_tag=entity_tag, plates=tuple(allowlist.plates))


class ApiAllowlistClient:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, current: AllowlistSnapshot) -> AllowlistSnapshot:
        response = self._client.get(ALLOWLIST_PATH, headers=conditional_headers(current))
        if response.status_code == httpx.codes.NOT_MODIFIED:
            return current
        response.raise_for_status()
        return snapshot_from(response)
