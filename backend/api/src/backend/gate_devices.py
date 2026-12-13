from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.accounts import StorableText
from backend.auth import DatabaseSession, hash_token, new_token, require_committee
from backend.gates import find_gate
from backend.registry_fields import DatabaseId
from backend.schema import GateDevice

DeviceName = Annotated[
    StorableText, StringConstraints(strip_whitespace=True), Field(min_length=1, max_length=100)
]

router = APIRouter(prefix="/gate-devices", dependencies=[Depends(require_committee)])


class GateDeviceRequest(BaseModel):
    gate_id: DatabaseId
    name: DeviceName


class GateDeviceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gate_id: int
    name: str
    revoked_at: datetime | None
    created_at: datetime


class IssuedDeviceKey(BaseModel):
    device: GateDeviceView
    key: str


def find_device(database: Session, device_id: int) -> GateDevice:
    device = database.get(GateDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "gate device not found")
    return device


@router.post("", status_code=status.HTTP_201_CREATED)
def create_device(request: GateDeviceRequest, database: DatabaseSession) -> IssuedDeviceKey:
    find_gate(database, request.gate_id)
    key = new_token()
    device = GateDevice(gate_id=request.gate_id, name=request.name, key_hash=hash_token(key))
    database.add(device)
    database.commit()
    return IssuedDeviceKey(device=GateDeviceView.model_validate(device), key=key)


@router.get("")
def list_devices(database: DatabaseSession) -> list[GateDeviceView]:
    devices = database.scalars(select(GateDevice).order_by(GateDevice.id))
    return [GateDeviceView.model_validate(device) for device in devices]


@router.post("/{device_id}/rotate")
def rotate_device_key(device_id: DatabaseId, database: DatabaseSession) -> IssuedDeviceKey:
    key = new_token()
    rotated = database.scalar(
        update(GateDevice)
        .where(GateDevice.id == device_id)
        .where(GateDevice.revoked_at.is_(None))
        .values(key_hash=hash_token(key))
        .returning(GateDevice)
    )
    database.commit()
    if rotated is None:
        find_device(database, device_id)
        raise HTTPException(status.HTTP_409_CONFLICT, "a revoked device cannot get a new key")
    return IssuedDeviceKey(device=GateDeviceView.model_validate(rotated), key=key)


@router.post("/{device_id}/revoke")
def revoke_device(device_id: DatabaseId, database: DatabaseSession) -> GateDeviceView:
    database.execute(
        update(GateDevice)
        .where(GateDevice.id == device_id)
        .where(GateDevice.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    database.commit()
    return GateDeviceView.model_validate(find_device(database, device_id))
