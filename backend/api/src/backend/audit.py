from datetime import datetime
from typing import Literal

from sqlalchemy import Connection, event, insert, inspect
from sqlalchemy.orm import Mapper, Session, object_session

from backend.schema import AuditLogEntry, Base, Gate, GateDevice, Household, User, Vehicle

ACTOR_KEY = "actor_user_id"

AuditAction = Literal["create", "update", "delete"]
AuditValue = str | int | float | bool | None
AuditSnapshot = dict[str, AuditValue]

AUDITED_FIELDS: dict[type[Base], tuple[str, ...]] = {
    Household: ("unit", "contact_name", "contact_phone"),
    Vehicle: ("household_id", "plate", "plate_normalised", "is_active"),
    Gate: ("name", "type"),
    GateDevice: ("gate_id", "name", "revoked_at"),
    User: ("email", "display_name", "role", "disabled_at"),
}


def act_as(database: Session, user_id: int) -> None:
    database.info[ACTOR_KEY] = user_id


def storable(value: object) -> AuditValue:
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None or isinstance(value, str | int | float | bool):
        return value
    raise TypeError(f"cannot audit a value of type {type(value).__name__}")


def current_values(target: Base) -> AuditSnapshot:
    return {name: storable(getattr(target, name)) for name in AUDITED_FIELDS[type(target)]}


def previous_values(target: Base) -> AuditSnapshot:
    state = inspect(target)
    previous = current_values(target)
    for name in previous:
        replaced = state.attrs[name].history.deleted
        if replaced:
            previous[name] = storable(replaced[0])
    return previous


def actor_of(target: Base) -> int | None:
    database = object_session(target)
    return database.info.get(ACTOR_KEY) if database is not None else None


def write_entry(
    connection: Connection,
    mapper: Mapper[Base],
    target: Base,
    action: AuditAction,
    change: tuple[AuditSnapshot | None, AuditSnapshot | None],
) -> None:
    before, after = change
    connection.execute(
        insert(AuditLogEntry.__table__).values(
            actor_user_id=actor_of(target),
            action=action,
            entity_type=mapper.local_table.name,
            entity_id="-".join(str(key) for key in mapper.primary_key_from_instance(target)),
            before=before,
            after=after,
        )
    )


def record_create(mapper: Mapper[Base], connection: Connection, target: Base) -> None:
    write_entry(connection, mapper, target, "create", (None, current_values(target)))


def record_update(mapper: Mapper[Base], connection: Connection, target: Base) -> None:
    before, after = previous_values(target), current_values(target)
    if before != after:
        write_entry(connection, mapper, target, "update", (before, after))


def record_delete(mapper: Mapper[Base], connection: Connection, target: Base) -> None:
    write_entry(connection, mapper, target, "delete", (previous_values(target), None))


AUDIT_LISTENERS = {
    "after_insert": record_create,
    "after_update": record_update,
    "after_delete": record_delete,
}


def start_audit_trail() -> None:
    for audited in AUDITED_FIELDS:
        for event_name, listener in AUDIT_LISTENERS.items():
            if not event.contains(audited, event_name, listener):
                event.listen(audited, event_name, listener)
