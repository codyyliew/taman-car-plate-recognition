from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from backend.audit import AuditAction, AuditSnapshot
from backend.auth import DatabaseSession, require_committee
from backend.registry_fields import DatabaseId
from backend.schema import AuditLogEntry

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500

router = APIRouter(prefix="/audit-log", dependencies=[Depends(require_committee)])


class AuditEntryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    action: AuditAction
    entity_type: str
    entity_id: str
    before: AuditSnapshot | None
    after: AuditSnapshot | None
    occurred_at: datetime


@router.get("")
def list_audit_entries(
    database: DatabaseSession,
    entity_type: Annotated[str | None, Query(max_length=50)] = None,
    entity_id: Annotated[str | None, Query(max_length=50)] = None,
    before_id: DatabaseId | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> list[AuditEntryView]:
    query = select(AuditLogEntry).order_by(AuditLogEntry.id.desc()).limit(limit)
    if entity_type is not None:
        query = query.where(AuditLogEntry.entity_type == entity_type)
    if entity_id is not None:
        query = query.where(AuditLogEntry.entity_id == entity_id)
    if before_id is not None:
        query = query.where(AuditLogEntry.id < before_id)
    return [AuditEntryView.model_validate(entry) for entry in database.scalars(query)]
