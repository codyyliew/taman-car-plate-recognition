import base64
import logging
import sqlite3
from typing import Protocol

import httpx

from backend.events.outbound import OutboundEvent, PendingEvent
from backend.events.outbox import SqliteEventOutbox

EVENTS_PATH = "/device/events"
UPLOAD_RETRY_SECONDS = 10.0
UPLOAD_BATCH_SIZE = 100
UPLOAD_BATCH_MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024
UPLOAD_FAILURES = (httpx.HTTPError, sqlite3.Error, OSError)

logger = logging.getLogger("plate-recognition.events")


class StopSignal(Protocol):
    def is_set(self) -> bool: ...


class EventUploadBody(OutboundEvent):
    snapshot_jpeg: str | None


class EventRejectedError(RuntimeError):
    pass


def upload_body_for(pending: PendingEvent) -> EventUploadBody:
    snapshot = pending.snapshot_jpeg
    encoded = None if snapshot is None else base64.b64encode(snapshot).decode("ascii")
    return EventUploadBody(**pending.event.model_dump(), snapshot_jpeg=encoded)


def is_rejected_for_good(response: httpx.Response) -> bool:
    return response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


def log_upload_retry(error: Exception) -> None:
    logger.warning(
        "event upload failed (%s), retrying in %s seconds",
        type(error).__name__,
        UPLOAD_RETRY_SECONDS,
    )


class ApiEventClient:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def send(self, pending: PendingEvent) -> None:
        body = upload_body_for(pending).model_dump(mode="json")
        response = self._client.post(EVENTS_PATH, json=body)
        if is_rejected_for_good(response):
            raise EventRejectedError(
                f"the api refused event {pending.event.event_id} with {response.status_code}"
            )
        response.raise_for_status()


class EventUploader:
    def __init__(self, outbox: SqliteEventOutbox, client: ApiEventClient) -> None:
        self._outbox = outbox
        self._client = client

    def _send_or_drop_rejected(self, pending: PendingEvent) -> None:
        try:
            self._client.send(pending)
        except EventRejectedError as error:
            logger.error("%s, dropping it from the outbox", error)

    def _send_or_count_failure(self, pending: PendingEvent) -> None:
        try:
            self._send_or_drop_rejected(pending)
        except httpx.HTTPStatusError:
            self._outbox.record_failed_upload(pending.row_id)
            raise

    def upload_pending(self) -> None:
        while batch := self._outbox.oldest(UPLOAD_BATCH_SIZE, UPLOAD_BATCH_MAX_SNAPSHOT_BYTES):
            uploaded: list[int] = []
            try:
                for pending in batch:
                    self._send_or_count_failure(pending)
                    uploaded.append(pending.row_id)
            except UPLOAD_FAILURES as error:
                log_upload_retry(error)
                return
            finally:
                self._outbox.remove(uploaded)


def upload_without_crashing(uploader: EventUploader) -> None:
    try:
        uploader.upload_pending()
    except Exception as error:
        logger.exception("event upload crashed (%s), retrying later", type(error).__name__)


def run_event_upload(
    uploader: EventUploader,
    outbox: SqliteEventOutbox,
    stop: StopSignal,
    retry_seconds: float = UPLOAD_RETRY_SECONDS,
) -> None:
    while not stop.is_set():
        upload_without_crashing(uploader)
        outbox.wait_for_new_event(retry_seconds)
