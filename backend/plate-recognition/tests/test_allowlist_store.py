import json
import os
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore, load_saved_or_empty


@pytest.fixture
def store(tmp_path) -> SqliteAllowlistStore:
    return SqliteAllowlistStore(tmp_path / "allowlist.sqlite3")


def test_a_store_that_never_synced_loads_an_empty_allowlist(store):
    assert store.load() == EMPTY_ALLOWLIST


def test_a_saved_allowlist_loads_back_after_a_restart(tmp_path, store):
    saved = AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234", "WXY1234"))
    store.save(saved)

    assert SqliteAllowlistStore(tmp_path / "allowlist.sqlite3").load() == saved


def test_saving_replaces_the_previous_allowlist(store):
    store.save(AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234", "WXY1234")))
    store.save(AllowlistSnapshot(entity_tag='"v2"', plates=("ABC1234",)))

    assert store.load() == AllowlistSnapshot(entity_tag='"v2"', plates=("ABC1234",))


def test_saving_an_empty_allowlist_keeps_it_empty_with_its_version(store):
    store.save(AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234",)))
    store.save(AllowlistSnapshot(entity_tag='"empty"', plates=()))

    assert store.load() == AllowlistSnapshot(entity_tag='"empty"', plates=())


def test_saving_a_list_that_did_not_come_from_the_api_is_refused(store):
    with pytest.raises(ValueError, match="entity tag"):
        store.save(EMPTY_ALLOWLIST)


def write_stored_plates(path, stored_plates: str) -> None:
    SqliteAllowlistStore(path).load()
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO allowlist VALUES (1, ?, ?)", ('"tampered"', stored_plates)
        )


@pytest.mark.parametrize(
    "stored_plates",
    [json.dumps("WXY1234"), json.dumps([1234]), json.dumps({"plates": []}), "{{"],
)
def test_stored_plates_that_are_not_a_list_of_strings_are_refused(tmp_path, stored_plates):
    path = tmp_path / "allowlist.sqlite3"
    write_stored_plates(path, stored_plates)

    with pytest.raises(ValidationError):
        SqliteAllowlistStore(path).load()


@pytest.fixture
def usual_umask() -> Iterator[None]:
    previous = os.umask(0o022)
    yield
    os.umask(previous)


def file_mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.usefixtures("usual_umask")
def test_a_saved_allowlist_is_readable_only_by_its_owner(tmp_path):
    path = tmp_path / "allowlist.sqlite3"

    SqliteAllowlistStore(path).save(AllowlistSnapshot(entity_tag='"v1"', plates=("WXY1234",)))

    assert file_mode(path) == 0o600


@pytest.mark.usefixtures("usual_umask")
def test_loading_a_new_allowlist_creates_it_owner_only(tmp_path):
    path = tmp_path / "allowlist.sqlite3"

    SqliteAllowlistStore(path).load()

    assert file_mode(path) == 0o600


@pytest.mark.usefixtures("usual_umask")
def test_an_existing_world_readable_allowlist_is_made_owner_only(tmp_path):
    path = tmp_path / "allowlist.sqlite3"
    SqliteAllowlistStore(path).save(AllowlistSnapshot(entity_tag='"v1"', plates=("WXY1234",)))
    path.chmod(0o644)

    assert SqliteAllowlistStore(path).load().plates == ("WXY1234",)
    assert file_mode(path) == 0o600


@pytest.mark.usefixtures("usual_umask")
def test_an_allowlist_owned_by_another_account_still_loads(tmp_path, monkeypatch):
    path = tmp_path / "allowlist.sqlite3"
    SqliteAllowlistStore(path).save(AllowlistSnapshot(entity_tag='"v1"', plates=("WXY1234",)))
    path.chmod(0o666)

    touch_as_owner = Path.touch

    def refuse_chmod(_path: Path, _mode: int) -> None:
        raise PermissionError("not the owner")

    def touch_as_another_account(path: Path, mode: int = 0o666, exist_ok: bool = True) -> None:
        if path.exists() and exist_ok:
            raise PermissionError("not the owner")
        touch_as_owner(path, mode, exist_ok)

    monkeypatch.setattr(Path, "chmod", refuse_chmod)
    monkeypatch.setattr(Path, "touch", touch_as_another_account)

    assert load_saved_or_empty(SqliteAllowlistStore(path)).plates == ("WXY1234",)
