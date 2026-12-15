import json
import os
import sqlite3
import stat
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore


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


def test_the_saved_allowlist_file_is_readable_only_by_its_owner(tmp_path):
    path = tmp_path / "allowlist.sqlite3"
    previous_umask = os.umask(0o022)
    try:
        SqliteAllowlistStore(path).save(AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234",)))
    finally:
        os.umask(previous_umask)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_an_existing_world_readable_allowlist_file_is_tightened_on_the_next_connect(tmp_path):
    path = tmp_path / "allowlist.sqlite3"
    path.touch(mode=0o644)
    path.chmod(0o644)

    SqliteAllowlistStore(path).load()

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_an_allowlist_file_that_cannot_be_tightened_still_loads(tmp_path, monkeypatch):
    path = tmp_path / "allowlist.sqlite3"
    saved = AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234",))
    SqliteAllowlistStore(path).save(saved)

    def refuse_permission_change(self, mode, **kwargs):
        raise PermissionError(1, "Operation not permitted", str(self))

    monkeypatch.setattr(Path, "chmod", refuse_permission_change)

    assert SqliteAllowlistStore(path).load() == saved
