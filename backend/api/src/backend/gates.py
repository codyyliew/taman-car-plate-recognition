from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.accounts import StorableText
from backend.auth import DatabaseSession, require_committee
from backend.registry_fields import DatabaseId
from backend.schema import Gate

GateType = Literal["resident", "visitor", "exit"]
GateName = Annotated[
    StorableText, StringConstraints(strip_whitespace=True), Field(min_length=1, max_length=100)
]

router = APIRouter(prefix="/gates", dependencies=[Depends(require_committee)])


class GateRequest(BaseModel):
    name: GateName
    type: GateType


class GateView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: GateType
    created_at: datetime


def find_gate(database: Session, gate_id: int) -> Gate:
    gate = database.get(Gate, gate_id)
    if gate is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "gate not found")
    return gate


def commit_gate_change(database: Session, conflict_reason: str) -> None:
    try:
        database.commit()
    except IntegrityError as conflict:
        database.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, conflict_reason) from conflict


@router.post("", status_code=status.HTTP_201_CREATED)
def create_gate(request: GateRequest, database: DatabaseSession) -> GateView:
    gate = Gate(name=request.name, type=request.type)
    database.add(gate)
    commit_gate_change(database, "a gate with this name already exists")
    return GateView.model_validate(gate)


@router.get("")
def list_gates(database: DatabaseSession) -> list[GateView]:
    gates = database.scalars(select(Gate).order_by(Gate.id))
    return [GateView.model_validate(gate) for gate in gates]


@router.get("/{gate_id}")
def get_gate(gate_id: DatabaseId, database: DatabaseSession) -> GateView:
    return GateView.model_validate(find_gate(database, gate_id))


@router.put("/{gate_id}")
def replace_gate(gate_id: DatabaseId, request: GateRequest, database: DatabaseSession) -> GateView:
    gate = find_gate(database, gate_id)
    gate.name = request.name
    gate.type = request.type
    commit_gate_change(database, "a gate with this name already exists")
    return GateView.model_validate(gate)


@router.delete("/{gate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gate(gate_id: DatabaseId, database: DatabaseSession) -> None:
    database.delete(find_gate(database, gate_id))
    commit_gate_change(database, "gate still has devices or events")
