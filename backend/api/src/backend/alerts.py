import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from backend.auth import find_signed_in_user, require_session_token
from backend.events import EventView, signed_snapshot_url, view_with_snapshot_url
from backend.registry_fields import LARGEST_DATABASE_ID
from backend.schema import Event
from backend.snapshots import SnapshotStore, StoredSnapshots

POLL_INTERVAL_SECONDS = 1.0
ALERTS_PER_POLL = 100

router = APIRouter(prefix="/alerts")
logger = logging.getLogger(__name__)

LastEventId = Annotated[int | None, Header(ge=0, le=LARGEST_DATABASE_ID)]
SessionToken = Annotated[str, Depends(require_session_token)]


class SessionEndedError(Exception):
    pass


def engine_of(request: Request) -> Engine:
    return request.app.state.engine


def require_signed_in(database: Session, token: str) -> None:
    try:
        find_signed_in_user(database, token)
    except HTTPException as refused:
        raise SessionEndedError from refused


def newest_alert_id(database: Session) -> int:
    newest = database.scalar(select(func.max(Event.id)).where(Event.decision == "alert"))
    return newest or 0


def alerts_after(engine: Engine, token: str, last_seen_id: int) -> list[Event]:
    with Session(engine, expire_on_commit=False) as database:
        require_signed_in(database, token)
        return list(
            database.scalars(
                select(Event)
                .where(Event.decision == "alert", Event.id > last_seen_id)
                .order_by(Event.id)
                .limit(ALERTS_PER_POLL)
            )
        )


def starting_alert_id(
    request: Request, token: SessionToken, last_event_id: LastEventId = None
) -> int:
    with Session(engine_of(request)) as database:
        find_signed_in_user(database, token)
        newest_id = newest_alert_id(database)
        return newest_id if last_event_id is None else min(last_event_id, newest_id)


StartingAlertId = Annotated[int, Depends(starting_alert_id)]


def snapshot_url_or_none(alert: Event, snapshots: SnapshotStore) -> str | None:
    try:
        return signed_snapshot_url(snapshots, alert)
    except Exception:
        logger.exception("could not sign the snapshot URL of alert %s", alert.id)
        return None


def alert_view(alert: Event, snapshots: SnapshotStore) -> EventView:
    return view_with_snapshot_url(alert, snapshot_url_or_none(alert, snapshots))


@router.get("/stream", response_class=EventSourceResponse)
async def stream_alerts(
    request: Request,
    token: SessionToken,
    snapshots: StoredSnapshots,
    last_seen_id: StartingAlertId,
) -> AsyncIterator[ServerSentEvent]:
    engine = engine_of(request)
    yield ServerSentEvent(data=last_seen_id, event="ready", id=str(last_seen_id))
    while True:
        try:
            alerts = await asyncio.to_thread(alerts_after, engine, token, last_seen_id)
        except SessionEndedError:
            return
        for alert in alerts:
            yield ServerSentEvent(
                data=alert_view(alert, snapshots), event="alert", id=str(alert.id)
            )
            last_seen_id = alert.id
        if len(alerts) < ALERTS_PER_POLL:
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
