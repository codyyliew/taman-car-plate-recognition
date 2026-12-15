import logging
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from allowlist_api import FakeAllowlistApi, client_for

from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore
from backend.config import get_settings
from backend.main import start_allowlist_sync

SAVED = AllowlistSnapshot(entity_tag='"saved"', plates=("WXY1234",))


def wait_until(is_done: Callable[[], bool], timeout_seconds: float = 5.0) -> bool:
    pause = threading.Event()
    for _ in range(int(timeout_seconds / 0.01)):
        if is_done():
            return True
        pause.wait(0.01)
    return is_done()


def test_startup_decides_with_the_saved_list_before_the_first_sync(service_environment, tmp_path):
    service_environment.setenv("ALLOWLIST_PATH", str(tmp_path / "allowlist.sqlite3"))
    SqliteAllowlistStore(tmp_path / "allowlist.sqlite3").save(SAVED)
    api = FakeAllowlistApi(["WXY1234"])
    api.is_reachable = False
    stop = threading.Event()

    live = start_allowlist_sync(get_settings(), client_for(api), stop)
    stop.set()

    assert live.snapshot == SAVED
    assert live.matcher.match("WXY1234").is_matched


def test_startup_syncs_in_the_background_and_persists(service_environment, tmp_path):
    service_environment.setenv("ALLOWLIST_PATH", str(tmp_path / "allowlist.sqlite3"))
    api = FakeAllowlistApi(["ABC1234"])
    stop = threading.Event()

    store = SqliteAllowlistStore(tmp_path / "allowlist.sqlite3")

    live = start_allowlist_sync(get_settings(), client_for(api), stop)
    is_persisted = wait_until(lambda: store.load().plates == ("ABC1234",))
    stop.set()

    assert is_persisted
    assert live.matcher.match("ABC1234").is_matched


def corrupt_file(path: Path) -> None:
    path.write_bytes(b"not a database" * 100)


def tampered_row(path: Path) -> None:
    SqliteAllowlistStore(path).load()
    with sqlite3.connect(path) as connection:
        connection.execute("INSERT OR REPLACE INTO allowlist VALUES (1, '\"t\"', '{{')")


def no_directory(path: Path) -> None:
    path.parent.rmdir()


@pytest.mark.parametrize("break_store", [corrupt_file, tampered_row, no_directory])
def test_an_unreadable_store_starts_empty_and_keeps_syncing(
    service_environment, tmp_path, caplog, break_store
):
    path = tmp_path / "data" / "allowlist.sqlite3"
    path.parent.mkdir()
    break_store(path)
    service_environment.setenv("ALLOWLIST_PATH", str(path))
    service_environment.setenv("ALLOWLIST_SYNC_INTERVAL_SECONDS", "0.01")
    api = FakeAllowlistApi(["ABC1234"])
    api.is_reachable = False
    stop = threading.Event()

    with caplog.at_level(logging.ERROR, logger="plate-recognition.allowlist"):
        live = start_allowlist_sync(get_settings(), client_for(api), stop)
    started_with = live.snapshot
    api.is_reachable = True
    is_synced = wait_until(lambda: live.matcher.match("ABC1234").is_matched)
    stop.set()

    assert started_with == EMPTY_ALLOWLIST
    assert any("starting with an empty list" in message for message in caplog.messages)
    assert is_synced
