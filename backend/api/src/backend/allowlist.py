import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from backend.auth import DatabaseSession
from backend.device_auth import require_device
from backend.schema import Vehicle

router = APIRouter(prefix="/device", dependencies=[Depends(require_device)])


class Allowlist(BaseModel):
    version: str
    plates: list[str]


def version_of(plates: list[str]) -> str:
    return hashlib.sha256("\n".join(plates).encode()).hexdigest()


def entity_tag_for(version: str) -> str:
    return f'"{version}"'


def is_unchanged(if_none_match: str | None, entity_tag: str) -> bool:
    if if_none_match is None:
        return False
    candidates = {candidate.strip().removeprefix("W/") for candidate in if_none_match.split(",")}
    return entity_tag in candidates or "*" in candidates


@router.get(
    "/allowlist",
    response_model=Allowlist,
    responses={status.HTTP_304_NOT_MODIFIED: {"description": "allowlist unchanged"}},
)
def get_allowlist(
    database: DatabaseSession, if_none_match: Annotated[str | None, Header()] = None
) -> Response:
    plates = list(
        database.scalars(
            select(Vehicle.plate_normalised)
            .where(Vehicle.is_active)
            .order_by(Vehicle.plate_normalised)
        )
    )
    version = version_of(plates)
    headers = {"ETag": entity_tag_for(version), "Cache-Control": "private, no-cache"}
    if is_unchanged(if_none_match, headers["ETag"]):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    allowlist = Allowlist(version=version, plates=plates)
    return JSONResponse(allowlist.model_dump(), headers=headers)
