import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Literal

from sqlalchemy import Connection, event, insert, inspect, null
from sqlalchemy.orm import Mapper, ORMExecuteState, Session, object_session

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

FINGERPRINTED_FIELDS: dict[type[Base], dict[str, str]] = {
    GateDevice: {"key_fingerprint": "key_hash"},
}

AUDITED_TABLES = frozenset(audited.__table__ for audited in AUDITED_FIELDS)


class UnauditedWriteError(RuntimeError):
    pass


def act_as(database: Session, user_id: int) -> None:
    database.info[ACTOR_KEY] = user_id


def storable(value: object) -> AuditValue:
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None or isinstance(value, str | int | float | bool):
        return value
    raise TypeError(f"cannot audit a value of type {type(value).__name__}")


def fingerprint(secret: object) -> str:
    return hashlib.sha256(str(secret).encode()).hexdigest()[:12]


def current_values(target: Base) -> AuditSnapshot:
    plain = {name: storable(getattr(target, name)) for name in AUDITED_FIELDS[type(target)]}
    fingerprinted = FINGERPRINTED_FIELDS.get(type(target), {})
    return plain | {
        label: fingerprint(getattr(target, name)) for label, name in fingerprinted.items()
    }


def previous_values(target: Base) -> AuditSnapshot:
    state = inspect(target)
    previous = current_values(target)
    for name in AUDITED_FIELDS[type(target)]:
        replaced = state.attrs[name].history.deleted
        if replaced:
            previous[name] = storable(replaced[0])
    for label, name in FINGERPRINTED_FIELDS.get(type(target), {}).items():
        replaced = state.attrs[name].history.deleted
        if replaced:
            previous[label] = fingerprint(replaced[0])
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
            before=null() if before is None else before,
            after=null() if after is None else after,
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


def keep_previous_value(target: Base, value: object, previous: object, initiator: object) -> None:
    return None


def listen_once(target: object, event_name: str, listener: Callable[..., None]) -> None:
    if not event.contains(target, event_name, listener):
        event.listen(target, event_name, listener)


def load_previous_value_on_change(attribute: object) -> None:
    if not event.contains(attribute, "set", keep_previous_value):
        event.listen(attribute, "set", keep_previous_value, active_history=True)


def refuse_bulk_write_to_audited_table(state: ORMExecuteState) -> None:
    is_bulk_write = state.is_update or state.is_delete or state.is_insert
    written_table = getattr(state.statement, "table", None)
    if is_bulk_write and written_table in AUDITED_TABLES:
        raise UnauditedWriteError(
            f"bulk writes to {written_table.name} skip the audit trail; "
            "change the loaded rows instead"
        )


def start_audit_trail() -> None:
    listen_once(Session, "do_orm_execute", refuse_bulk_write_to_audited_table)
    for audited, field_names in AUDITED_FIELDS.items():
        for event_name, listener in AUDIT_LISTENERS.items():
            listen_once(audited, event_name, listener)
        for name in (*field_names, *FINGERPRINTED_FIELDS.get(audited, {}).values()):
            load_previous_value_on_change(getattr(audited, name))
