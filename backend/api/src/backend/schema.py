import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

GATE_TYPES = ("resident", "visitor", "exit")
USER_ROLES = ("committee", "guard")
EVENT_DECISIONS = ("open", "alert", "log")
PLATE_MATCH_RULES = ("exact", "look_alike", "ambiguous", "no_match")
REVIEW_OUTCOMES = ("confirmed", "corrected")
AUDIT_ACTIONS = ("create", "update", "delete")
NORMALISED_PLATE_PATTERN = "^[A-Z0-9]+$"


def is_one_of(column: str, allowed: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in allowed)
    return f"{column} IN ({quoted})"


def is_normalised_plate(column: str) -> str:
    return f"{column} ~ '{NORMALISED_PLATE_PATTERN}'"


def timestamp_set_on_insert() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Household(Base):
    __tablename__ = "households"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    unit: Mapped[str] = mapped_column(String(100), unique=True)
    contact_name: Mapped[str | None] = mapped_column(String(200))
    contact_phone: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint(is_normalised_plate("plate_normalised"), name="plate_normalised"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    plate: Mapped[str] = mapped_column(String(20))
    plate_normalised: Mapped[str] = mapped_column(String(20), unique=True)
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class Gate(Base):
    __tablename__ = "gates"
    __table_args__ = (CheckConstraint(is_one_of("type", GATE_TYPES), name="type"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    type: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class GateDevice(Base):
    __tablename__ = "gate_devices"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    gate_id: Mapped[int] = mapped_column(ForeignKey("gates.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(128), unique=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(is_one_of("role", USER_ROLES), name="role"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    invite_token_hash: Mapped[str | None] = mapped_column(String(128), unique=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class UserSession(Base):
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(is_one_of("decision", EVENT_DECISIONS), name="decision"),
        CheckConstraint(is_one_of("match_rule", PLATE_MATCH_RULES), name="match_rule"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        CheckConstraint(is_normalised_plate("plate_normalised"), name="plate_normalised"),
        CheckConstraint(is_one_of("review_outcome", REVIEW_OUTCOMES), name="review_outcome"),
        CheckConstraint(is_normalised_plate("reviewed_plate"), name="reviewed_plate"),
        Index(None, "gate_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    device_event_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    gate_id: Mapped[int] = mapped_column(ForeignKey("gates.id"))
    gate_device_id: Mapped[int] = mapped_column(ForeignKey("gate_devices.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    decision: Mapped[str] = mapped_column(String(20), index=True)
    plate_read: Mapped[str | None] = mapped_column(String(20))
    plate_normalised: Mapped[str | None] = mapped_column(String(20), index=True)
    confidence: Mapped[float | None] = mapped_column(Float)
    match_rule: Mapped[str | None] = mapped_column(String(20))
    matched_vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"))
    snapshot_key: Mapped[str | None] = mapped_column(String(255))
    received_at: Mapped[datetime] = timestamp_set_on_insert()
    needs_review: Mapped[bool] = mapped_column(server_default="false")
    review_outcome: Mapped[str | None] = mapped_column(String(20))
    reviewed_plate: Mapped[str | None] = mapped_column(String(20))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EventNote(Base):
    __tablename__ = "event_notes"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = timestamp_set_on_insert()


class AuditLogEntry(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint(is_one_of("action", AUDIT_ACTIONS), name="action"),
        Index(None, "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(20))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(50))
    before: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    occurred_at: Mapped[datetime] = timestamp_set_on_insert()
