import threading
from collections.abc import Callable

from allowlist_api import FakeAllowlistApi, client_for

from backend.allowlist.snapshot import AllowlistSnapshot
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
