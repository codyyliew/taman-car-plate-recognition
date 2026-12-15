import logging
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Protocol

import httpx
from pydantic import ValidationError

from backend.allowlist.client import ApiAllowlistClient, MissingEntityTagError
from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore
from backend.plates.matching import PlateMatcher
from backend.plates.normalise import InvalidPlateError, normalise_plate

logger = logging.getLogger("plate-recognition.allowlist")

SYNC_FAILURES = (
    httpx.HTTPError,
    ValidationError,
    MissingEntityTagError,
)
SAVE_FAILURES = (sqlite3.Error, OSError)

Clock = Callable[[], datetime]


class StopSignal(Protocol):
    def wait(self, timeout: float) -> bool: ...


def utc_now() -> datetime:
    return datetime.now(UTC)


def is_valid_plate(plate: str) -> bool:
    try:
        normalise_plate(plate)
    except InvalidPlateError:
        return False
    return True


def without_invalid_plates(snapshot: AllowlistSnapshot) -> AllowlistSnapshot:
    valid_plates = tuple(plate for plate in snapshot.plates if is_valid_plate(plate))
    skipped_count = len(snapshot.plates) - len(valid_plates)
    if skipped_count:
        logger.error("skipped %d registered plates that are not valid plates", skipped_count)
    return replace(snapshot, plates=valid_plates)


def build_live_state(snapshot: AllowlistSnapshot) -> tuple[AllowlistSnapshot, PlateMatcher]:
    usable = without_invalid_plates(snapshot)
    return usable, PlateMatcher(usable.plates)


class LiveAllowlist:
    def __init__(self, snapshot: AllowlistSnapshot) -> None:
        self._current = build_live_state(snapshot)

    @property
    def snapshot(self) -> AllowlistSnapshot:
        return self._current[0]

    @property
    def matcher(self) -> PlateMatcher:
        return self._current[1]

    def replace(self, snapshot: AllowlistSnapshot) -> None:
        self._current = build_live_state(snapshot)


class AllowlistSyncer:
    def __init__(
        self,
        client: ApiAllowlistClient,
        store: SqliteAllowlistStore,
        live: LiveAllowlist,
        clock: Clock = utc_now,
    ) -> None:
        self._client = client
        self._store = store
        self._live = live
        self._clock = clock
        self.last_synced_at: datetime | None = None
        self._saved_entity_tag = live.snapshot.entity_tag

    def _apply_if_changed(self, fetched: AllowlistSnapshot) -> None:
        if fetched.entity_tag != self._live.snapshot.entity_tag:
            self._live.replace(fetched)

    def _save_if_unsaved(self) -> None:
        snapshot = self._live.snapshot
        if snapshot.entity_tag in (None, self._saved_entity_tag):
            return
        try:
            self._store.save(snapshot)
        except SAVE_FAILURES as error:
            logger.warning(
                "saving the allowlist failed (%s), retrying at the next sync", type(error).__name__
            )
            return
        self._saved_entity_tag = snapshot.entity_tag

    def sync_once(self) -> None:
        self._fetch_and_apply()
        self._save_if_unsaved()

    def _fetch_and_apply(self) -> None:
        try:
            self._apply_if_changed(self._client.fetch(self._live.snapshot))
        except SYNC_FAILURES as error:
            logger.warning(
                "allowlist sync failed (%s), deciding with the list last synced at %s",
                type(error).__name__,
                self.last_synced_at,
            )
            return
        self.last_synced_at = self._clock()
        logger.info(
            "allowlist synced at %s: %d registered plates",
            self.last_synced_at.isoformat(),
            len(self._live.snapshot.plates),
        )


def sync_without_crashing(syncer: AllowlistSyncer) -> None:
    try:
        syncer.sync_once()
    except Exception as error:
        logger.exception(
            "allowlist sync crashed (%s), retrying next interval", type(error).__name__
        )


def run_allowlist_sync(syncer: AllowlistSyncer, interval_seconds: float, stop: StopSignal) -> None:
    while True:
        sync_without_crashing(syncer)
        if stop.wait(interval_seconds):
            return
