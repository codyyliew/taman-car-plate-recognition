from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from backend.auth import DatabaseSession, hash_token
from backend.schema import GateDevice

DEVICE_KEY_SCHEME = HTTPBearer(auto_error=False)


def device_not_authenticated() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "device key is missing, wrong or revoked",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_device(
    database: DatabaseSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(DEVICE_KEY_SCHEME)],
) -> GateDevice:
    if credentials is None:
        raise device_not_authenticated()
    device = database.scalar(
        select(GateDevice)
        .where(GateDevice.key_hash == hash_token(credentials.credentials))
        .where(GateDevice.revoked_at.is_(None))
    )
    if device is None:
        raise device_not_authenticated()
    return device


AuthenticatedDevice = Annotated[GateDevice, Depends(require_device)]
